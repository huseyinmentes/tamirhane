import pytest

from tamirhane.roles import ROLES, gate_feedback, repro_feedback, review_feedback, task_prompt
from tamirhane.tools import TOOLS

WRITE_TOOLS = {"write_file", "replace_in_file"}


def test_the_team_and_the_solo_agent_are_defined():
    assert set(ROLES) == {"planner", "test_author", "coder", "reviewer", "solo"}
    assert {r.id: r.writes for r in ROLES.values()} == {
        "planner": "none", "test_author": "tests", "coder": "source", "reviewer": "none", "solo": "all"}
    assert {r.id: r.submit for r in ROLES.values()} == {
        "planner": "submit_plan", "test_author": "submit_test", "coder": "submit_fix", "reviewer": "submit_review",
        "solo": "submit_fix"}


@pytest.mark.parametrize("role", list(ROLES.values()), ids=lambda r: r.id)
def test_each_role_has_consistent_tools(role):
    assert set(role.tools) <= set(TOOLS)
    assert role.submit in role.tools and TOOLS[role.submit].terminal
    assert [t for t in role.tools if TOOLS[t].terminal and t not in (role.submit, "give_up")] == []
    assert (WRITE_TOOLS <= set(role.tools)) == (role.writes != "none")
    assert role.submit in role.system_prompt and role.max_turns >= 10


def test_first_message_gives_each_role_what_it_needs_and_no_more():
    common = dict(statement="BUG: 5 PM is parsed as a duration", notes="NOTE: run pytest")
    planner = task_prompt("planner", **common)
    author = task_prompt("test_author", plan="PLAN: look at parse_time", **common)
    coder = task_prompt("coder", plan="PLAN: look at parse_time", repro_tests=["tests.test_x::test_pm"],
                        test_files=["tests/test_x.py"], **common)
    reviewer = task_prompt("reviewer", diff="DIFF: +fixed", gate_summary="GATE: all five checks passed",
                           plan="PLAN: look at parse_time", **common)
    for text in (planner, author, coder, reviewer, task_prompt("solo", **common)):
        assert "BUG: 5 PM is parsed as a duration" in text
    for text in (planner, author, coder, reviewer):  # how to run things in this repository is no secret
        assert "NOTE: run pytest" in text
    assert "PLAN: look at parse_time" in author and "PLAN: look at parse_time" in coder
    assert "tests.test_x::test_pm" in coder and "tests/test_x.py" in coder
    assert "DIFF: +fixed" in reviewer and "GATE: all five checks passed" in reviewer
    assert "PLAN:" not in reviewer  # the reviewer judges the change, not the team's intentions
    assert "DIFF" not in author and "DIFF" not in planner


def test_feedback_messages_carry_the_reason():
    assert "passes on the unfixed code" in repro_feedback("repro_passes_on_base", {})
    assert "did not apply" in repro_feedback("test_patch_does_not_apply", {})
    stuck = repro_feedback("run_timeout", {"log_tail": "tests/test_x.py ...."})
    assert "did not finish" in stuck and "timeout" in stuck and "tests/test_x.py ...." in stuck
    removed = repro_feedback("removed_tests", {"removed": ["tests.test_a::test_old"]})
    assert "tests.test_a::test_old" in removed and "Put them back" in removed
    report = {"verdict": "fail", "checks": [
        {"id": "hygiene", "status": "pass", "reason": "", "details": {}},
        {"id": "no_regressions", "status": "fail", "reason": "regressions",
         "details": {"regressions": ["tests.test_a::test_old"], "log_tail": "E assert 1 == 2"}}]}
    text = gate_feedback(report)
    assert "no_regressions" in text and "tests.test_a::test_old" in text and "E assert 1 == 2" in text
    crashed = gate_feedback({"verdict": "fail", "checks": [
        {"id": "passes_with_fix", "status": "error", "reason": "run_timeout", "details": {"log_tail": "collecting ..."}}]})
    assert "passes_with_fix" in crashed and "did not finish" in crashed and "collecting ..." in crashed
    assert "REASON: off by one" in review_feedback("REASON: off by one")
