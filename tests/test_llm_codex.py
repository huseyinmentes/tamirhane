"""The Codex runner, tested without Codex and without a ChatGPT account.

fake_codex.py stands in for the `codex app-server` process: it is started as a real process, speaks the same
protocol and plays scripted answers. tests/integration/test_codex_real.py does the same with the real program.
"""

import dataclasses
import json
import os
import sys
import time
from pathlib import Path

import pytest

from tamirhane.llm.base import HANDED_IN, reminder
from tamirhane.llm.codex import BILLED, CodexRunner
from tamirhane.llm.probe import probe
from tamirhane.roles import ROLES
from tamirhane.tools import LAST_CALL_TURNS
from tests.test_tools import box

FAKE = Path(__file__).parent / "fake_codex.py"
FIXED = "greeting=hello\nfarewell=bye\ncount=3\n"
LOOK = {"calls": [["read_file", {"path": "app/settings.txt"}]]}
FIX = {"say": "A typo in the greeting.", "calls": [["replace_in_file", {"path": "app/settings.txt", "old": "greeting=helo", "new": "greeting=hello"}]]}
HAND_IN = {"calls": [["submit_fix", {"summary": "fixed the greeting"}]]}
BYE = {"say": "Done."}  # what the model says once its hand-in was received
WORK = [LOOK, FIX, HAND_IN, BYE]


def window(percent, credits=False):
    return {"primary": {"usedPercent": percent, "windowDurationMins": 300, "resetsAt": 1798200000},
            "secondary": {"usedPercent": 12, "windowDurationMins": 10080, "resetsAt": 1798800000},
            "credits": {"hasCredits": credits, "unlimited": False, "balance": "4"}, "planType": "plus"}


class Kit:
    def __init__(self, ws, tmp_path):
        self.ws, self.home, self.script = ws, tmp_path / "codex-home", tmp_path / "script.json"
        self.log: list[tuple[str, dict]] = []
        self.opened = None

    def session(self, *turns, role_id="coder", role_changes=None, env=None, effort=None, idle_limit=20.0, **script):
        self.role = dataclasses.replace(ROLES[role_id], **(role_changes or {}))
        self.toolbox = box(self.ws, self.log, role_id, **(role_changes or {}))
        self.script.write_text(json.dumps({"turns": turns, **script}))
        Path(f"{self.script}.log").unlink(missing_ok=True)
        self.runner = CodexRunner(model="gpt-test", name="gpt", effort=effort, program=[sys.executable, "-I", str(FAKE), str(self.script)],
                                  home=self.home, env=env, idle_limit=idle_limit)
        self.opened = self.runner.open(self.role, self.toolbox, lambda kind, data: self.log.append((kind, data)))
        return self.opened

    def file_text(self) -> str:
        return (self.ws.tree.path / "app/settings.txt").read_text()

    @property
    def told(self) -> list[dict]:
        """What Codex was started with, then everything it was told."""
        path = Path(f"{self.script}.log")
        return [json.loads(line) for line in path.read_text().splitlines()] if path.exists() else []

    def asked(self, method):
        return [message["params"] for message in self.told if message.get("method") == method]

    @property
    def tool_answers(self) -> list[tuple[bool, str]]:
        return [(m["result"]["success"], m["result"]["contentItems"][0]["text"]) for m in self.told if "contentItems" in m.get("result", {})]

    @property
    def prompts(self):
        return [params["input"][0]["text"] for params in self.asked("turn/start")]

    def kinds(self):
        return [kind for kind, _ in self.log]

    def events(self, kind):
        return [data for k, data in self.log if k == kind]


@pytest.fixture
def kit(ws, tmp_path):
    made = Kit(ws, tmp_path)
    yield made
    if made.opened is not None:
        made.opened.close()


def test_codex_gets_the_roles_tools_and_nothing_of_its_own(kit):
    kit.session(WORK).send("Fix the bug.")
    assert kit.told[0]["started"] == ["app-server", "--forced-login-method", "chatgpt"]  # an API key would be billed: it is never used
    [hello], [thread], [turn] = kit.asked("initialize"), kit.asked("thread/start"), kit.asked("turn/start")
    assert hello["clientInfo"]["name"] == "tamirhane" and hello["capabilities"] == {"experimentalApi": True}
    # A conversation that sees our tools and nothing else. Codex grants it only when none of its own settings are asked for.
    assert thread == {"model": "gpt-test", "baseInstructions": ROLES["coder"].system_prompt, "developerInstructions": "", "ephemeral": True,
                      "environments": [], "isolatedDynamicTools": True, "dynamicTools": thread["dynamicTools"]}
    offered = {spec.name: spec for spec in kit.toolbox.specs()}
    assert [tool["name"] for tool in thread["dynamicTools"]] == list(ROLES["coder"].tools) == list(offered)
    for tool in thread["dynamicTools"]:
        assert tool == {"type": "function", "name": tool["name"], "description": offered[tool["name"]].description,
                        "inputSchema": offered[tool["name"]].parameters}
    assert turn == {"threadId": "thread-1", "input": [{"type": "text", "text": "Fix the bug."}]}  # the model's own effort


def test_codex_that_does_not_promise_isolation_is_not_worked_with(kit):
    # Another version of Codex may not know the word. It would answer with an ordinary conversation, shell included.
    session = kit.session(WORK, isolated=None)
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "only the role's own tools" in done.error
    assert kit.prompts == [] and kit.file_text() != FIXED
    assert session.send("Again.").stop == "error" and kit.prompts == []  # and it stays that way


def test_no_key_reaches_the_codex_process(kit, tmp_path):
    secrets = {name: "secret" for name in ("OPENAI_API_KEY", "CODEX_API_KEY", "CODEX_ACCESS_TOKEN", "ANTHROPIC_API_KEY", "CLAUDE_CODE_OAUTH_TOKEN",
                                           "GEMINI_API_KEY", "ANYTHING_ELSE")}
    kit.session(WORK, env={**secrets, "PATH": os.environ["PATH"], "HTTPS_PROXY": "http://proxy:1", "SSL_CERT_FILE": "/ca.crt"}).send("Fix the bug.")
    started = kit.told[0]
    assert "secret" not in started["env"].values()
    assert (started["env"]["HTTPS_PROXY"], started["env"]["SSL_CERT_FILE"]) == ("http://proxy:1", "/ca.crt")  # it has to get out through them
    assert started["env"]["CODEX_HOME"] == started["env"]["HOME"] == str(kit.home)  # its own sign-in and settings, not those of the owner's Codex
    assert started["found"] == [] and kit.ws.tree.path not in (Path(started["cwd"]), *Path(started["cwd"]).parents)


def test_settings_of_codex_are_written_before_it_starts(kit):
    kit.home.mkdir()
    (kit.home / "config.toml").write_text('web_search = "live"\n')
    kit.session(WORK).send("Fix the bug.")
    written = (kit.home / "config.toml").read_text()
    for line in ('web_search = "disabled"', 'forced_login_method = "chatgpt"', 'cli_auth_credentials_store = "file"', "check_for_update_on_startup = false"):
        assert line in written
    assert "tool_output_token_limit = 60000" in written  # by itself Codex cuts what a tool says at about 48,000 characters


def test_effort_is_passed_on_when_it_is_set(kit):
    kit.session(WORK, effort="high").send("Fix the bug.")
    assert kit.asked("turn/start")[0]["effort"] == "high"


def test_tool_calls_go_through_the_tool_box_and_the_role_hands_in(kit):
    done = kit.session(WORK).send("Fix the bug.")
    assert (done.stop, done.error) == ("submitted", "")
    assert done.submission == {"tool": "submit_fix", "args": {"summary": "fixed the greeting"}}
    assert kit.file_text() == FIXED
    assert kit.kinds() == ["prompt", "tool_call", "hook", "tool_result", "usage", "message", "tool_call", "hook", "tool_result", "usage",
                           "tool_call", "hook", "tool_result", "usage", "message", "usage"]
    assert kit.log[0] == ("prompt", {"text": "Fix the bug."})
    assert [ok for ok, _ in kit.tool_answers] == [True, True, True] and "greeting=helo" in kit.tool_answers[0][1]


def test_rule_stops_the_call_and_the_model_is_told_why(kit):
    before = (kit.ws.tree.path / "checks/test_main.txt").read_text()
    forbidden = {"calls": [["write_file", {"path": "checks/test_main.txt", "content": "nothing to see"}]]}
    done = kit.session([forbidden, {"calls": [["give_up", {"reason": "the test is wrong"}]]}]).send("Fix the bug.")
    assert done.stop == "gave_up" and (kit.ws.tree.path / "checks/test_main.txt").read_text() == before
    ok, said = kit.tool_answers[0]
    assert not ok and "read-only for the coder" in said
    assert [(h["tool"], h["allowed"]) for h in kit.events("hook")] == [("write_file", False), ("give_up", True)]


def test_nothing_runs_after_the_role_has_handed_in(kit):
    late = {"calls": [["write_file", {"path": "app/extra.txt", "content": "late"}]]}
    done = kit.session([FIX, HAND_IN, late, BYE]).send("Fix the bug.")
    assert done.stop == "submitted" and not (kit.ws.tree.path / "app/extra.txt").exists()
    assert kit.tool_answers[-1] == (False, HANDED_IN)
    assert [h["tool"] for h in kit.events("hook")] == ["replace_in_file", "submit_fix"]  # the late call never reached the tool box


def test_role_that_goes_on_and_on_after_its_hand_in_is_stopped(kit):
    done = kit.session([HAND_IN, *[LOOK] * 9]).send("Fix the bug.")
    assert done.stop == "submitted"
    assert len(kit.tool_answers) < 6 and len(kit.asked("turn/interrupt")) == 1


def test_tokens_are_what_the_running_total_grew_by(kit):
    first = [{**LOOK, "usage": [100, 20]}, {**HAND_IN, "usage": [300, 5], "usage_reports": 3}, {**BYE, "usage": [350, 2]}]  # one report comes three times
    session = kit.session(first, [{**HAND_IN, "usage": [500, 7]}, {**BYE, "usage": [600, 1]}])
    one, two = session.send("Fix the bug."), session.send("Try again.")
    assert (one.usage.input_tokens, one.usage.output_tokens, one.usage.requests) == (750, 27, 3)
    assert (two.usage.input_tokens, two.usage.output_tokens, two.usage.requests) == (1100, 8, 2)
    assert one.usage.cost_usd is None  # a plan: there is no price to a request
    assert [(u["input_tokens"], u["requests"]) for u in kit.events("usage")] == [(100, 1), (300, 1), (350, 1), (500, 1), (600, 1)]


def test_second_message_goes_on_in_the_same_conversation(kit):
    session = kit.session([HAND_IN, BYE], [HAND_IN, BYE])
    session.send("Fix the bug.")
    assert session.send("The gate said no.").stop == "submitted"
    assert kit.prompts == ["Fix the bug.", "The gate said no."] and len(kit.asked("thread/start")) == 1
    assert len([m for m in kit.told if "started" in m]) == 1


def test_role_that_only_talks_is_reminded_once(kit):
    talk = [{"say": "I think it is fine."}]
    assert kit.session(talk, [HAND_IN, BYE]).send("Fix the bug.").stop == "submitted"
    assert kit.prompts == ["Fix the bug.", reminder(ROLES["coder"])]
    kit.opened.close()

    done = kit.session(talk, talk).send("Fix the bug.")
    assert (done.stop, done.text, done.usage.requests) == ("no_tool", "I think it is fine.", 2)
    assert kit.prompts == ["Fix the bug.", reminder(ROLES["coder"])]


def looks(*lines):
    return [{"calls": [["read_file", {"path": "app/settings.txt", "lines": n}]]} for n in lines]


def test_the_model_hears_that_its_turns_run_out_and_is_stopped_at_the_last(kit):
    session = kit.session(looks(1, 2, 3, 4, 5, 6), looks(1, 2, 3, 4, 5, 6), role_changes={"max_turns": 4})
    for _ in range(2):  # every message starts the count again
        assert session.send("Fix.").stop == "max_turns"
    said = [text for _, text in kit.tool_answers]
    assert len(said) == 8  # Codex has no turn limit of its own: the conversation is stopped here, after the fourth answer
    for first, second, third, _ in (said[:4], said[4:]):
        assert "turn" not in first and "2 turns left" in second and "last turn" in third


def test_the_conversation_is_stopped_before_the_last_answer_goes_out(kit):
    # The other way round Codex would already have asked the model again.
    kit.session(looks(1, 2, 3), role_changes={"max_turns": 1}).send("Fix.")
    order = ["interrupt" if m.get("method") == "turn/interrupt" else "answer" for m in kit.told
             if m.get("method") == "turn/interrupt" or "contentItems" in m.get("result", {})]
    assert order == ["interrupt", "answer"]
    assert kit.asked("turn/interrupt") == [{"threadId": "thread-1", "turnId": "turn-1"}]


def test_calls_in_one_answer_are_one_turn(kit):
    both = {"calls": [call for look in looks(1, 2) for call in look["calls"]]}
    done = kit.session([both, HAND_IN, BYE], role_changes={"max_turns": 2}).send("Fix.")
    assert done.stop == "submitted"


def test_calls_that_codex_refuses_itself_are_turns_too(kit):
    # An unknown tool or broken JSON never reaches us: Codex tells the model and asks again. Only the tokens show it.
    garbled = {"garbled": True, "wait": 0.5}
    done = kit.session([garbled] * 9, role_changes={"max_turns": 3}).send("Fix.")
    assert (done.stop, done.usage.requests) == ("max_turns", 3)


def test_a_last_call_goes_on_in_the_same_conversation(kit):
    session = kit.session([FIX, LOOK], [LOOK, HAND_IN, BYE], role_changes={"max_turns": 2})
    assert session.send("Fix.").stop == "max_turns"
    kit.toolbox.closing = True
    done = session.send("Hand in now.")
    assert (done.stop, done.submission["args"]) == ("submitted", {"summary": "fixed the greeting"})
    assert "used up" in kit.tool_answers[2][1] and kit.prompts == ["Fix.", "Hand in now."]


def test_a_last_call_without_a_hand_in_is_cut_short(kit):
    session = kit.session(looks(*range(1, 9)))
    kit.toolbox.closing = True
    assert session.send("Hand in now.").stop == "max_turns"
    assert len(kit.tool_answers) == LAST_CALL_TURNS and all("used up" in said for _, said in kit.tool_answers)


@pytest.mark.parametrize("failure, words", [
    ({"message": "You've hit your usage limit. Try again at 11:24 PM.", "codexErrorInfo": "usageLimitExceeded"}, ("usageLimitExceeded", "Try again at")),
    ({"message": "boom", "codexErrorInfo": {"responseTooManyFailedAttempts": {"httpStatusCode": 503}}}, ("responseTooManyFailedAttempts", "503", "boom")),
    ({"message": "Reconnecting", "codexErrorInfo": None, "additionalDetails": "no route to host"}, ("Reconnecting", "no route to host")),
])
def test_turn_that_fails_says_why(kit, failure, words):
    done = kit.session([{"say": "Starting."}, {"fail": failure}]).send("Fix the bug.")
    assert (done.stop, done.submission, done.text) == ("error", None, "Starting.")
    for word in words:
        assert word in done.error
    assert kit.events("error")[-1]["text"] == done.error and len(kit.prompts) == 1  # an error is not answered with a reminder


def test_failed_turn_does_not_end_the_conversation(kit):
    session = kit.session([{"fail": {"message": "boom"}}], [HAND_IN, BYE])
    assert session.send("Fix the bug.").stop == "error" and session.send("Again.").stop == "submitted"


def test_work_handed_in_counts_even_if_the_turn_then_ends_badly(kit):
    assert kit.session([HAND_IN, {"fail": {"message": "boom"}}]).send("Fix the bug.").stop == "submitted"


@pytest.mark.parametrize("method", ["initialize", "thread/start", "turn/start"])
def test_codex_that_refuses_to_start_is_an_error_result_not_an_exception(kit, method):
    session = kit.session(WORK, refuses={method: "not today"})
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "not today" in done.error
    assert session.send("Again.").stop == "error"


def test_codex_that_cannot_be_run_is_an_error_result(kit):
    session = kit.session(WORK)
    kit.runner.program = ["/no/such/codex"]
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "/no/such/codex" in done.error


def test_codex_that_dies_is_an_error_result_with_its_last_words(kit):
    session = kit.session([{"say": "Starting."}, {"dies": "the disk is full"}])
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "the disk is full" in done.error and "\x1b" not in done.error and done.text == "Starting."
    assert session.send("Again.").stop == "error"


def test_codex_that_goes_silent_is_stopped(kit):
    session = kit.session([{"say": "Starting."}, {"retries": 1, "wait": 60}], idle_limit=0.5)
    started = time.monotonic()
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "said nothing" in done.error and time.monotonic() - started < 10
    assert kit.events("error")[-1] == {"status": "silent", "text": done.error}
    assert session.send("Again.").stop == "error"


def test_retries_are_recorded_and_are_no_sign_of_life(kit):
    done = kit.session([{"retries": 40, "wait": 0.1}, HAND_IN, BYE], idle_limit=0.8).send("Fix the bug.")
    assert done.stop == "error" and "said nothing" in done.error  # it would have gone on trying for four seconds
    assert "no connection" in kit.events("retry")[0]["text"]
    kit.opened.close()
    assert kit.session([{"retries": 3, "wait": 0.1}, HAND_IN, BYE], idle_limit=5.0).send("Fix the bug.").stop == "submitted"


def test_tool_call_that_takes_longer_than_the_limit_is_not_silence(kit):
    session = kit.session(WORK, idle_limit=0.6)
    run = kit.toolbox.run

    def slow(name, args):
        if name == "read_file":
            time.sleep(1.2)
        return run(name, args)

    kit.toolbox.run = slow
    assert session.send("Fix the bug.").stop == "submitted"


def test_codex_that_does_something_of_its_own_is_stopped(kit):
    # It has no tools of its own in such a conversation. Should one ever run, it would run outside the sandbox.
    session = kit.session([{"own": "commandExecution"}, HAND_IN, BYE])
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "commandExecution" in done.error and kit.tool_answers == []
    assert session.send("Again.").stop == "error"


def test_requests_that_are_no_tool_call_are_refused(kit):
    assert kit.session([{"asks": "item/commandExecution/requestApproval"}, HAND_IN, BYE]).send("Fix the bug.").stop == "submitted"
    [refusal] = [m for m in kit.told if "error" in m]
    assert refusal["error"]["code"] == -32601 and "result" not in refusal


# ---------------------------------------------------------------- the plan's limit


def test_session_ends_where_the_plan_ends_and_credits_would_begin(kit):
    # With credits on the account Codex goes on past the plan's limit without a word. Nobody said yes to spending those.
    session = kit.session([{**LOOK, "limits": window(99, credits=True), "wait": 3}, FIX, HAND_IN, BYE], [HAND_IN, BYE])
    done = session.send("Fix the bug.")
    assert (done.stop, done.error) == ("error", BILLED)
    assert len(kit.asked("turn/interrupt")) == 1 and len(kit.tool_answers) == 1
    assert kit.events("limit") == [{"status": "rejected", "type": "five_hour", "utilization": 0.99, "resets_at": 1798200000}]
    assert session.send("Again.").error == BILLED and kit.prompts == ["Fix the bug."]  # the conversation is over


def test_work_handed_in_with_the_plans_last_request_counts(kit):
    session = kit.session([FIX, {**HAND_IN, "limits": window(100, credits=True), "wait": 3}, BYE], [HAND_IN, BYE])
    assert session.send("Fix the bug.").stop == "submitted"
    assert session.send("The gate said no.").error == BILLED


def test_session_does_not_begin_when_the_plan_is_already_used_up(kit):
    done = kit.session(WORK, limits_now=window(100, credits=True)).send("Fix the bug.")
    assert (done.stop, done.error) == ("error", BILLED) and kit.prompts == []  # not one request on the owner's credits


@pytest.mark.parametrize("percent, credits", [(100, False), (60, True)])
def test_plan_that_cannot_or_need_not_be_exceeded_is_left_to_codex(kit, percent, credits):
    limits = window(percent, credits)  # without credits Codex refuses to go on by itself: a failed turn like any other
    done = kit.session([{**HAND_IN, "limits": limits}, BYE], limits_now=limits).send("Fix the bug.")
    assert done.stop == "submitted"


def test_a_plan_that_is_nearly_used_up_is_written_to_the_record_once(kit):
    near = {"limits": window(93), "wait": 0}
    kit.session([{**LOOK, **near}, {**FIX, **near}, {**HAND_IN, "limits": window(94)}, BYE]).send("Fix the bug.")
    assert [(e["status"], e["utilization"]) for e in kit.events("limit")] == [("allowed_warning", 0.93), ("allowed_warning", 0.94)]


# ---------------------------------------------------------------- the end


def test_close_ends_the_process_and_cleans_up(kit):
    session = kit.session([HAND_IN, BYE])
    session.send("Fix the bug.")
    process, folder = session._process, Path(kit.told[0]["cwd"])
    assert process.poll() is None and folder.exists()
    session.close()
    assert process.returncode == 0 and not folder.exists()
    assert (kit.home / "config.toml").exists()  # the sign-in lives there: it stays
    session.close()  # twice is fine


def test_session_that_was_never_used_closes_quietly(kit):
    kit.session(WORK).close()
    assert kit.told == []  # Codex was never started


def test_probe_works_with_codex(tmp_path):
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"turns": [[{"calls": [["lookup_code", {"word": word}]]}, {"calls": [["submit_answer", {"answer": code}]]}, BYE]
                                            for word, code in (("tamirhane", "K7Q2"), ("kanit", "M3X9"))]}))
    result = probe(CodexRunner(model="gpt-test", program=[sys.executable, "-I", str(FAKE), str(script)], home=tmp_path / "home"), codes=("K7Q2", "M3X9"))
    assert (result.ok, result.answer, result.error, result.usage.requests) == (True, "M3X9", "", 6)


def test_probe_of_a_model_that_never_hands_in_comes_to_an_end(tmp_path):
    script = tmp_path / "script.json"
    script.write_text(json.dumps({"turns": [[{"calls": [["lookup_code", {"word": "tamirhane"}]]}] * 30]}))
    result = probe(CodexRunner(model="gpt-test", program=[sys.executable, "-I", str(FAKE), str(script)], home=tmp_path / "home"))
    assert (result.ok, result.stop, result.usage.requests) == (False, "max_turns", 4)
