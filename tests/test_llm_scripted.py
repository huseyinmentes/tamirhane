import dataclasses

import pytest

from tamirhane.llm.base import SessionResult, Usage
from tamirhane.llm.scripted import ScriptedRunner
from tamirhane.roles import ROLES
from tests.test_tools import box


@pytest.fixture
def log():
    return []


def open_session(ws, log, role_id, steps, **role_changes):
    role = dataclasses.replace(ROLES[role_id], **role_changes)
    runner = ScriptedRunner({role_id: steps})
    toolbox = box(ws, log, role_id, **role_changes)
    return runner.open(role, toolbox, lambda kind, data: log.append((kind, data))), toolbox


def test_usage_adds_up():
    total = Usage()
    total.add(Usage(input_tokens=10, output_tokens=2, requests=1))
    total.add(Usage(input_tokens=5, output_tokens=1, cost_usd=0.25, requests=1))
    total.add(Usage(cost_usd=0.5))
    assert total == Usage(input_tokens=15, output_tokens=3, cost_usd=0.75, requests=2)
    assert Usage().cost_usd is None  # no price known is not the same as free


def test_script_plays_through_the_toolbox_until_the_role_hands_in(ws, log):
    session, toolbox = open_session(ws, log, "test_author", [
        {"say": "I will add a test for the greeting."},
        {"tool": "write_file", "args": {"path": "checks/test_new.txt", "content": "test_new greeting hello\n"}},
        {"tool": "submit_test", "args": {"explanation": "fails with helo"}},
        {"tool": "read_file", "args": {"path": "app/settings.txt"}},  # belongs to a later turn
    ])
    result = session.send("Catch the bug.")
    assert isinstance(result, SessionResult)
    assert (result.stop, result.error) == ("submitted", "")
    assert result.submission == {"tool": "submit_test", "args": {"explanation": "fails with helo"}}
    assert result.text == "I will add a test for the greeting."
    assert (ws.root / "checks/test_new.txt").read_text() == "test_new greeting hello\n"
    kinds = [kind for kind, _ in log]
    assert kinds == ["prompt", "message", "tool_call", "hook", "tool_result", "tool_call", "hook", "tool_result"]
    assert log[0][1] == {"text": "Catch the bug."} and log[1][1] == {"text": "I will add a test for the greeting."}


def test_rules_apply_to_a_scripted_role_too(ws, log):
    session, _ = open_session(ws, log, "test_author", [
        {"tool": "write_file", "args": {"path": "app/settings.txt", "content": "greeting=hello\n"}},  # not a test file
        {"tool": "submit_fix", "args": {"summary": "done"}},  # not this role's tool
        {"tool": "give_up", "args": {"reason": "I may not fix it"}},
    ])
    result = session.send("Catch the bug.")
    assert (result.stop, result.submission) == ("gave_up", {"tool": "give_up", "args": {"reason": "I may not fix it"}})
    assert "greeting=helo" in (ws.root / "app/settings.txt").read_text()
    assert [data["allowed"] for kind, data in log if kind == "hook"] == [False, False, True]


def test_next_send_continues_the_script_with_a_clean_slate(ws, log):
    session, toolbox = open_session(ws, log, "coder", [
        {"tool": "submit_fix", "args": {"summary": "first try"}},
        {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "helo", "new": "hello"}},
        {"tool": "submit_fix", "args": {"summary": "second try"}},
    ])
    assert session.send("Fix it.").submission["args"] == {"summary": "first try"}
    second = session.send("The gate rejected your change.")
    assert (second.stop, second.submission["args"]) == ("submitted", {"summary": "second try"})
    assert [data["text"] for kind, data in log if kind == "prompt"] == ["Fix it.", "The gate rejected your change."]
    third = session.send("Once more.")
    assert (third.stop, third.submission) == ("no_tool", None)  # the script has nothing left to say
    assert toolbox.submission is None
    session.close()


def test_script_can_end_a_turn_the_way_a_model_fails(ws, log):
    session, _ = open_session(ws, log, "planner", [{"stop": "error", "error": "endpoint said 500"}, {"say": "Just talking."}])
    first = session.send("Plan it.")
    assert (first.stop, first.error, first.submission) == ("error", "endpoint said 500", None)
    second = session.send("Plan it.")
    assert (second.stop, second.text) == ("no_tool", "Just talking.")


def test_turn_limit_of_the_role_stops_the_script(ws, log):
    steps = [{"tool": "list_files", "args": {}}] * 5 + [{"tool": "submit_plan", "args": {"plan": "p"}}]
    session, _ = open_session(ws, log, "planner", steps, max_turns=3)
    result = session.send("Plan it.")
    assert (result.stop, result.submission) == ("max_turns", None)
    assert [kind for kind, _ in log].count("tool_call") == 3
    assert result.usage.requests == 3


def test_scripted_role_hears_about_its_turns_like_any_other(ws, log):
    steps = [{"tool": "read_file", "args": {"path": "app/settings.txt", "lines": n}} for n in (1, 2, 3, 4)]
    session, _ = open_session(ws, log, "coder", steps, max_turns=4)
    session.send("Fix it.")
    first, second, third, _ = [data["text"] for kind, data in log if kind == "tool_result"]
    assert "turn" not in first and "2 turns left" in second and "last turn" in third


def test_role_without_a_script_says_nothing(ws, log):
    runner = ScriptedRunner({})
    session = runner.open(ROLES["planner"], box(ws, log, "planner"), lambda kind, data: None)
    assert session.send("Plan it.").stop == "no_tool"
    assert (runner.name, runner.model) == ("scripted", "script")


def test_objecting_to_a_test_ends_the_turn_as_its_own_kind_of_stop(ws, log):
    session, toolbox = open_session(ws, log, "coder", [{"tool": "dispute_test", "args": {"reason": "the test expects hallo"}},
                                                       {"tool": "give_up", "args": {"reason": "no way"}}])
    first = session.send("Fix it.")
    assert (first.stop, first.submission) == ("disputed", {"tool": "dispute_test", "args": {"reason": "the test expects hallo"}})
    assert session.send("The tests stand.").stop == "gave_up"
