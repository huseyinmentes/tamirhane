from dataclasses import replace

import pytest

from tamirhane.roles import (ROLES, dispute_answer, dispute_prompt, gate_feedback, last_call, look_again_answer, look_again_prompt, repro_feedback,
                             review_feedback, second_look, task_prompt)
from tamirhane.tools import TOOLS

WRITE_TOOLS = {"write_file", "replace_in_file", "delete_file"}


def test_the_team_and_the_solo_agent_are_defined():
    assert set(ROLES) == {"planner", "test_author", "coder", "reviewer", "solo", "second"}
    assert {r.id: r.writes for r in ROLES.values()} == {
        "planner": "none", "test_author": "tests", "coder": "source", "reviewer": "none", "solo": "all", "second": "all"}
    assert {r.id: r.submit for r in ROLES.values()} == {
        "planner": "submit_plan", "test_author": "submit_test", "coder": "submit_fix", "reviewer": "submit_review",
        "solo": "submit_fix", "second": "submit_fix"}
    assert replace(ROLES["second"], id="solo") == ROLES["solo"]  # it is measured as a job of its own: same words, same tools


@pytest.mark.parametrize("role", list(ROLES.values()), ids=lambda r: r.id)
def test_each_role_has_consistent_tools(role):
    assert set(role.tools) <= set(TOOLS)
    assert role.submit in role.tools and TOOLS[role.submit].terminal
    assert [t for t in role.tools if TOOLS[t].terminal and t not in (role.submit, "give_up")] == (["dispute_test"] if role.id == "coder" else [])
    assert (WRITE_TOOLS <= set(role.tools)) == (role.writes != "none")
    assert role.writes == "none" or all(tool in role.system_prompt for tool in WRITE_TOOLS)
    assert role.submit in role.system_prompt and role.max_turns >= 10
    assert f"at most {role.max_turns} turns" in role.system_prompt  # a limit nobody was told about only ever comes as a surprise


@pytest.mark.parametrize("role", list(ROLES.values()), ids=lambda r: r.id)
def test_each_role_knows_where_its_commands_run_and_what_is_kept(role):
    assert "/work" in role.system_prompt and "/tmp" in role.system_prompt
    assert "/tmp" in TOOLS["run_command"].description
    if role.writes != "none":
        assert "named in keep" in role.system_prompt  # the one way a command can leave a file behind
    else:
        assert "keep" not in role.system_prompt.partition("How you work:")[2]  # it may not write, so there is nothing to keep


def test_the_test_author_has_stored_output_written_by_the_code_itself():
    said = ROLES["test_author"].system_prompt
    assert "stored expected output" in said and "do not type it" in said and "correct the lines" in said


@pytest.mark.parametrize("role", list(ROLES.values()), ids=lambda r: r.id)
def test_a_role_whose_turns_are_over_is_asked_to_end_its_part(role):
    said = last_call(role)
    assert role.submit in said and "give_up" in said and "used up" in said
    assert ("dispute_test" in said) == (role.id == "coder")
    assert "what is missing" in said and "a person reads" in said  # a stuck job is only worth something with its reasons
    assert "gate" not in said  # an agent that works without one must not hear of it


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
    assert "own example" not in reviewer
    assert "SEEN: before, after" in task_prompt("reviewer", example="SEEN: before, after", **common) and "own example" in task_prompt("reviewer", example="x", **common)
    assert "DIFF" not in author and "DIFF" not in planner


def test_agent_on_its_own_can_be_asked_for_a_test_too():
    plain, asked = (task_prompt("solo", statement="BUG: 5 PM", notes="NOTE: run pytest", ask_for_test=ask) for ask in (False, True))
    assert "regression test" in asked and "fail on the code as it is now" in asked and "pass with your fix" in asked
    assert "regression test" not in plain and "gate" not in asked  # what it hands in first is what asking alone is worth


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


def test_coder_is_told_in_words_when_the_change_is_not_a_readable_source_change():
    def told(reason, **details):
        return gate_feedback({"verdict": "fail", "checks": [{"id": "hygiene", "status": "fail", "reason": reason, "details": details}]})

    outside = told("fix_touches_non_source", paths=["conftest.py"])
    assert "not source files" in outside and "conftest.py" in outside
    assert "readable" in told("fix_is_binary", paths=["loguru/_x.py"]) and "loguru/_x.py" in told("fix_is_binary", paths=["loguru/_x.py"])


def test_agent_that_wrote_both_is_told_in_words_what_is_wrong_with_its_test():
    def told(check, reason, **details):
        return gate_feedback({"verdict": "fail", "checks": [{"id": check, "status": "fail", "reason": reason, "details": details}]}, alone=True)

    assert "without a test" in told("hygiene", "empty_test_patch")
    blind = told("fails_before", "repro_passes_on_base")
    assert "passes on the unfixed code" in blind and "Take your fix out" in blind and "submit_fix" in blind
    removed = told("no_regressions", "removed_tests", removed=["tests.test_a::test_old"])
    assert "Put them back" in removed and "tests.test_a::test_old" in removed
    assert "still fail" in told("passes_with_fix", "repro_still_fails", still_failing=["tests.test_x::test_pm"])  # the rest as for the coder
    assert "only the source and its tests" in told("hygiene", "fix_touches_non_source", paths=["conftest.py"])


def test_agent_that_changed_no_source_hears_that_right_code_needs_no_fix():
    def told(reason, **options):
        return gate_feedback({"verdict": "fail", "checks": [{"id": "hygiene", "status": "fail", "reason": reason, "details": {}}]}, **options)

    for answer in (told("empty_test_patch", alone=True, fixed=False), told("empty_fix", alone=True, fixed=False)):  # nothing at all; a test and no fix
        assert "already does what the report asks for" in answer and "call give_up" in answer
        assert "fails on the code as it is" in answer and "call submit_fix" in answer  # the other way out: the bug is there after all
        assert "Fix it" not in answer  # nothing in it asks for a change as a matter of course
    assert "give_up" not in told("empty_test_patch", alone=True, fixed=True)  # it has changed the source: what is missing is the test
    assert "give_up" not in told("empty_fix")  # the coder: its teammate's tests have shown that the bug is there


def test_a_test_that_passes_on_the_unfixed_code_may_mean_that_the_bug_is_not_there():
    blind = {"verdict": "fail", "checks": [{"id": "fails_before", "status": "fail", "reason": "repro_passes_on_base", "details": {}}]}
    for told, submit in ((repro_feedback("repro_passes_on_base", {}), "submit_test"), (gate_feedback(blind, alone=True), "submit_fix")):
        leave, = (line for line in told.splitlines() if "call give_up" in line)
        assert "already does what the report asks for" in leave and "another bug" in leave
        stay, = (line for line in told.splitlines() if f"call {submit}" in line)
        assert "fail" in stay  # the other way out: the bug is there and the test misses it
        assert not told.rstrip().splitlines()[-1].startswith("Fix ")  # nothing asks for a failing test as a matter of course


def test_whoever_is_asked_for_a_failing_test_hears_at_once_that_the_bug_may_be_gone():
    asked, plain = (task_prompt("solo", statement="BUG: 5 PM", ask_for_test=ask) for ask in (True, False))
    for told in (ROLES["test_author"].system_prompt, asked):
        assert any("already does what the report asks for" in line and "call give_up" in line for line in told.splitlines())
    assert any("already does what the report asks for" in line and "say that first" in line for line in ROLES["planner"].system_prompt.splitlines())
    assert "already does" not in plain + ROLES["solo"].system_prompt  # the arm without a gate stays as it was measured


def test_answers_that_were_right_all_along_are_no_reason_to_hand_a_change_over():
    answers = "parse('5 PM')\nbefore: 17\nafter:  the same"
    for told in (second_look(answers),  # the agent that works alone, and the test author of the team
                 look_again_prompt(statement="BUG", answers=answers, test_files=["tests/test_time.py"], repro_tests=["tests.test_time::test_pm"])):
        stay, = (line for line in told.splitlines() if "change nothing" in line)
        assert "every answer is what the report asks for" in stay and "were not before" in stay
        leave, = (line for line in told.splitlines() if "call give_up and say so" in line)
        assert "already" in leave


def test_only_the_coder_can_object_to_a_test_and_is_told_how():
    assert [role.id for role in ROLES.values() if "dispute_test" in role.tools] == ["coder"]
    assert "dispute_test" in ROLES["coder"].system_prompt and "give_up" in ROLES["coder"].system_prompt
    assert "dispute_test" not in ROLES["solo"].system_prompt


def test_test_author_is_asked_to_judge_an_objection_against_the_report():
    asked = dispute_prompt(statement="BUG: 5 PM is parsed as a duration", objection="OBJECTION: 17 is right, the test expects 5",
                           test_files=["tests/test_time.py"], repro_tests=["tests.test_time::test_pm"], notes="NOTE: run pytest")
    for part in ("BUG: 5 PM", "OBJECTION: 17 is right", "tests/test_time.py", "tests.test_time::test_pm", "NOTE: run pytest", "submit_test"):
        assert part in asked
    changed = dispute_answer("changed", "ANSWER: fixed the expectation", repro_tests=["tests.test_time::test_pm"], test_files=["tests/test_time.py"])
    assert "changed the tests" in changed and "ANSWER: fixed the expectation" in changed and "tests.test_time::test_pm" in changed
    assert "submit_fix" in changed
    kept = dispute_answer("kept", "ANSWER: the report says 5", repro_tests=["tests.test_time::test_pm"], test_files=["tests/test_time.py"])
    assert "kept the tests" in kept and "ANSWER: the report says 5" in kept and "give_up" in kept


def test_test_author_is_asked_to_hold_the_examples_answers_against_the_report():
    asked = look_again_prompt(statement="BUG: 5 PM is parsed as a duration", answers="parse('5 PM')\nbefore: 5\nafter:  the same",
                              test_files=["tests/test_time.py"], repro_tests=["tests.test_time::test_pm"], notes="NOTE: run pytest")
    for part in ("BUG: 5 PM", "parse('5 PM')\nbefore: 5", "tests/test_time.py", "tests.test_time::test_pm", "NOTE: run pytest", "submit_test", "give_up"):
        assert part in asked
    assert "will not see the fix" in asked and "The coder" not in asked  # nobody on the team objected
    told = look_again_answer("parse('5 PM')\nbefore: 5\nafter:  the same", "ANSWER: added the case", repro_tests=["tests.test_time::test_pm"],
                             test_files=["tests/test_time.py"])
    for part in ("changed the tests", "parse('5 PM')\nbefore: 5", "ANSWER: added the case", "tests.test_time::test_pm", "tests/test_time.py", "submit_fix"):
        assert part in told
