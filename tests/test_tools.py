import dataclasses

import pytest

from tamirhane.envs import EnvError
from tamirhane.policy import Policy
from tamirhane.roles import ROLES
from tamirhane.tools import LAST_CALL_TURNS, TOOLS, ToolBox


@pytest.fixture
def log():
    return []


def box(ws, log, role="coder", protected=(), **role_changes):
    role = dataclasses.replace(ROLES[role], **role_changes)
    return ToolBox(ws, Policy(ws, role, protected), lambda kind, data: log.append((kind, data)))


def test_every_tool_is_described_with_a_schema():
    for spec in TOOLS.values():
        schema = spec.parameters
        assert schema["type"] == "object" and set(schema.get("required", ())) <= set(schema["properties"]), spec.name
        assert len(spec.description) > 40 and spec.name.islower()
    assert {name for name, spec in TOOLS.items() if spec.terminal} == {
        "submit_plan", "submit_test", "submit_fix", "submit_review", "dispute_test", "give_up"}
    assert {name for name, spec in TOOLS.items() if spec.writes} == {"write_file", "replace_in_file", "delete_file"}


def test_box_offers_exactly_the_tools_of_the_role(ws, log):
    assert [spec.name for spec in box(ws, log, "planner").specs()] == list(ROLES["planner"].tools)


def test_call_runs_the_tool_and_logs_call_rule_and_result(ws, log):
    result = box(ws, log).call("read_file", {"path": "app/settings.txt"})
    assert "greeting=helo" in result
    assert [kind for kind, _ in log] == ["tool_call", "hook", "tool_result"]
    assert log[0][1] == {"tool": "read_file", "args": {"path": "app/settings.txt"}}
    assert log[1][1] == {"tool": "read_file", "allowed": True, "reason": ""}
    assert log[2][1]["tool"] == "read_file" and log[2][1]["ok"] is True and "greeting=helo" in log[2][1]["text"]


def test_denied_call_does_nothing_and_says_why(ws, log):
    result = box(ws, log).call("write_file", {"path": "checks/test_main.txt", "content": "nothing to see"})
    assert result.startswith("denied: ") and "read-only for the coder" in result
    assert "test_farewell" in (ws.tree.path / "checks/test_main.txt").read_text()
    assert log[1] == ("hook", {"tool": "write_file", "allowed": False, "reason": result.removeprefix("denied: ")})
    assert log[2][1]["ok"] is False


def test_write_goes_through_when_the_rules_allow_it(ws, log):
    assert box(ws, log).call("replace_in_file", {"path": "app/settings.txt", "old": "helo", "new": "hello"}) == "edited app/settings.txt\n"
    assert ws.tree.changed_files() == ["app/settings.txt"]


@pytest.mark.parametrize("name, args, word", [
    ("no_such_tool", {}, "unknown tool"),
    ("read_file", {}, "missing argument: path"),
    ("read_file", {"path": 5}, "path must be a string"),
    ("read_file", {"path": "app/settings.txt", "start": "two"}, "start must be an integer"),
    ("run_tests", {"files": "checks/test_main.txt"}, "files must be a list of strings"),
    ("run_command", {"command": "make", "keep": "app/out.txt"}, "keep must be a list of strings"),
    ("read_file", "app/settings.txt", "arguments must be an object"),
    ("read_file", {"path": "app/missing.txt"}, "no such file"),
])
def test_bad_calls_come_back_as_text_not_as_exceptions(ws, log, name, args, word):
    result = box(ws, log).call(name, args)
    assert result.startswith("error: ") and word in result
    assert log[-1][0] == "tool_result" and log[-1][1]["ok"] is False


def test_numbers_sent_as_text_are_accepted(ws, log):
    assert "(lines 2-2 of 3)" in box(ws, log).call("read_file", {"path": "app/settings.txt", "start": "2", "lines": 1.0})


def test_tool_that_blows_up_is_reported_and_does_not_raise(ws, log):
    def boom(*args, **kwargs):
        raise RuntimeError("disk on fire")

    ws.read_file = boom
    result = box(ws, log).call("read_file", {"path": "app/settings.txt"})
    assert result == "error: the tool failed (RuntimeError: disk on fire)"


def test_submitting_is_remembered_and_ends_nothing_by_itself(ws, log):
    toolbox = box(ws, log)
    assert toolbox.submission is None
    assert toolbox.call("submit_fix", {"summary": "fixed the typo"}).startswith("received")
    assert toolbox.submission == {"tool": "submit_fix", "args": {"summary": "fixed the typo"}}
    assert toolbox.call("submit_plan", {"plan": "x"}).startswith("denied: ")
    assert toolbox.submission == {"tool": "submit_fix", "args": {"summary": "fixed the typo"}}


def test_long_arguments_and_results_are_shortened_in_the_log_only(ws, log):
    content = "x" * 50_000
    assert box(ws, log, "solo").call("write_file", {"path": "app/big.txt", "content": content}).startswith("created")
    assert (ws.tree.path / "app/big.txt").read_text() == content
    assert len(log[0][1]["args"]["content"]) < 5_000 and "characters left out" in log[0][1]["args"]["content"]


def test_run_tests_passes_the_file_list_on(ws, log):
    result = box(ws, log).call("run_tests", {"files": ["checks/test_other.txt"]})
    assert result.startswith("completed in") and ws.rt.runner.calls[-1] == ("agent-tests", ("checks/test_other.txt",))


def test_run_also_says_whether_the_tool_did_what_it_was_asked(ws, log):
    tools = box(ws, log)
    ok, text = tools.run("read_file", {"path": "app/settings.txt"})
    assert ok is True and "greeting=helo" in text
    assert tools.run("read_file", {"path": "app/nope.txt"})[0] is False  # the tool's own error
    assert tools.run("write_file", {"path": "checks/test_main.txt", "content": "x"})[0] is False  # refused by the rules
    assert [data["ok"] for kind, data in log if kind == "tool_result"] == [True, False, False]  # logged like call
    assert box(ws, []).call("read_file", {"path": "app/settings.txt"}) == text


def test_same_call_three_times_in_a_row_is_not_run_again(ws, log):
    tools, call = box(ws, log), ("read_file", {"path": "app/settings.txt"})
    assert "greeting=helo" in tools.call(*call) and "greeting=helo" in tools.call(*call)
    third = tools.call(*call)
    assert third.startswith("denied: ") and "3 times in a row" in third
    assert tools.call(*call).startswith("denied: ")  # asking once more changes nothing
    assert [data["allowed"] for kind, data in log if kind == "hook"] == [True, True, False, False]  # on record as a rule's refusal
    assert "greeting=helo" in tools.call("read_file", {"path": "app/settings.txt", "start": 1})  # a different call is run
    assert "greeting=helo" in tools.call(*call)  # and the count starts again


def test_order_of_the_arguments_does_not_hide_a_repeat(ws, log):
    tools = box(ws, log)
    tools.call("read_file", {"path": "app/settings.txt", "start": 1})
    tools.call("read_file", {"start": 1, "path": "app/settings.txt"})
    assert tools.call("read_file", {"path": "app/settings.txt", "start": 1}).startswith("denied: ")


def test_a_call_made_before_says_so_while_no_file_has_changed(ws, log):
    tools, call = box(ws, log), ("read_file", {"path": "app/settings.txt"})
    first = tools.call(*call)
    tools.call("list_files", {})
    again = tools.call(*call)
    assert again.startswith(first) and "made this exact call before" in again.removeprefix(first) and "no file has changed since" in again
    assert log[-1][1]["text"] == again  # the record shows what the model was told
    tools.call("replace_in_file", {"path": "app/settings.txt", "old": "helo", "new": "hello"})
    assert "before" not in tools.call(*call)
    refused = ("replace_in_file", {"path": "checks/test_main.txt", "old": "bye", "new": "ciao"})
    assert tools.call(*refused) == tools.call(*refused)  # an answer that explains a problem stays as it is


def test_a_command_that_may_find_something_new_in_tmp_is_not_called_a_repeat(ws, log):
    ws.run_command = lambda command, timeout_s=120: "exit code 0 in 0.1 s\n"
    tools = box(ws, log)

    def twice(command) -> str:
        tools.call("run_command", {"command": command})
        tools.call("run_command", {"command": "true"})
        return tools.call("run_command", {"command": command})

    assert "made this exact call before" in twice("ls app")
    for command in ("python /tmp/try.py", "cd ~ && python try.py", "python $HOME/try.py"):  # another command may have written it anew
        assert "before" not in twice(command)


def test_a_command_that_keeps_files_goes_through_the_rules_and_counts_as_a_change(ws, log):
    seen = []
    ws.run_command = lambda command, timeout_s=120, keep=(): seen.append(list(keep)) or "exit code 0 in 0.1 s\n"
    tools, look = box(ws, log), ("read_file", {"path": "app/settings.txt"})
    tools.call(*look)
    assert tools.call("run_command", {"command": "make", "keep": ["checks/test_main.txt"]}).startswith("denied: ")
    assert seen == [] and "made this exact call before" in tools.call(*look)
    tools.call("run_command", {"command": "make", "keep": ["app/settings.txt"]})
    assert seen == [["app/settings.txt"]] and "before" not in tools.call(*look)  # the file may be another one now


def test_a_role_hears_in_time_that_its_turns_are_running_out(ws, log):
    tools = box(ws, log, max_turns=12)

    def play() -> dict[int, str]:
        tools.begin()
        said = {}
        for turn in range(1, 13):
            tools.next_turn()
            said[turn] = tools.call("read_file", {"path": "app/settings.txt", "lines": turn}).splitlines()[-1]
        return {turn: line for turn, line in said.items() if "turn" in line and line.startswith("[")}

    told = play()
    assert list(told) == [2, 7, 10, 11]
    assert "10 turns left" in told[2] and "5 turns left" in told[7] and "2 turns left" in told[10] and "last turn" in told[11]
    assert all("submit_fix" in line and "give_up" in line for line in told.values())
    assert any("10 turns left" in data["text"] for kind, data in log if kind == "tool_result")  # and the record shows it
    assert list(play()) == [2, 7, 10, 11]  # work that comes back starts with its turns again


def test_a_turn_with_several_calls_mentions_the_turns_left_once(ws, log):
    tools = box(ws, log, max_turns=6)
    tools.begin()
    tools.next_turn()
    assert "5 turns left" in tools.call("list_files", {})
    assert "turns left" not in tools.call("read_file", {"path": "app/settings.txt"})


def test_after_its_turns_a_role_can_only_end_its_part(ws, log):
    tools = box(ws, log)
    assert tools.limit == ROLES["coder"].max_turns
    tools.closing = True
    tools.begin()
    assert tools.limit == LAST_CALL_TURNS < 5
    for name, args in (("read_file", {"path": "app/settings.txt"}), ("run_command", {"command": "ls"}),
                       ("write_file", {"path": "app/settings.txt", "content": "x"})):
        tools.next_turn()
        ok, said = tools.run(name, args)
        assert not ok and said.startswith("denied: your turns are used up") and all(end in said for end in ("submit_fix", "give_up", "dispute_test"))
    assert ws.tree.changed_files() == [] and [data["allowed"] for kind, data in log if kind == "hook"] == [False] * 3
    assert tools.run("submit_fix", {"summary": "done"}) == (True, "received; your turn ends here")
    assert tools.submission == {"tool": "submit_fix", "args": {"summary": "done"}}


def test_the_last_call_counts_its_own_turns(ws, log):
    tools = box(ws, log, "planner")
    tools.closing = True
    tools.begin()
    said = []
    for _ in range(LAST_CALL_TURNS):
        tools.next_turn()
        said.append(tools.call("list_files", {}))
    assert "2 turns left" in said[0] and "last turn" in said[1] and "[" not in said[2]


def test_handing_in_ends_the_turn_without_a_word_about_turns(ws, log):
    tools = box(ws, log, max_turns=2)
    tools.begin()
    tools.next_turn()
    assert tools.call("submit_fix", {"summary": "done"}) == "received; your turn ends here"


def test_handing_in_again_is_never_taken_for_a_loop(ws, log):
    tools = box(ws, log)
    for _ in range(4):
        assert tools.call("submit_fix", {"summary": "done"}) == "received; your turn ends here"


def broken_sandbox(ws, error):
    def run(*args, **kwargs):
        raise error

    ws.rt.runner.run = run


def test_a_sandbox_that_cannot_run_is_a_fault_of_the_job_not_news_for_the_model_to_work_around(ws, log):
    broken_sandbox(ws, EnvError("prepare for toy failed (exit code 1): Permission denied: '/env/include'"))
    tools = box(ws, log)
    result = tools.call("run_tests", {})
    assert tools.fault == "EnvError: prepare for toy failed (exit code 1): Permission denied: '/env/include'"
    assert result.startswith("error: ") and "not a fault of your work" in result
    assert log[-1][1]["ok"] is False


def test_after_a_fault_nothing_else_is_run(ws, log):
    broken_sandbox(ws, EnvError("no network"))
    tools = box(ws, log)
    tools.call("run_tests", {})
    before = len(log)
    result = tools.call("write_file", {"path": "app/settings.txt", "content": "greeting=hello\n"})
    assert result.startswith("denied: ") and "greeting=helo" in (ws.tree.path / "app/settings.txt").read_text()
    assert [kind for kind, _ in log[before:]] == ["tool_call", "hook", "tool_result"]
    assert log[before + 1][1]["allowed"] is False


def test_an_ordinary_tool_error_is_no_fault(ws, log):
    tools = box(ws, log)
    assert tools.call("read_file", {"path": "no/such/file.txt"}).startswith("error: ")
    assert tools.fault is None
