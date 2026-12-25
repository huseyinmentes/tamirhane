"""The Claude Agent SDK runner, tested without Claude.

FakeClaude stands in for ClaudeSDKClient and the Claude Code process behind it.
It plays scripted turns against the options the session really built, in the
order the documentation gives: a tool call first goes to the PreToolUse hooks,
and only if none of them denies it does it reach the in-process MCP server,
which is called here through a real MCP client. What Claude Code itself does
with these options can only be seen in a live run.
"""

import asyncio
import dataclasses
import threading
import time
from pathlib import Path

import pytest

sdk = pytest.importorskip("claude_agent_sdk")
mcp = pytest.importorskip("mcp")

from tamirhane.llm import claude_sdk  # noqa: E402
from tamirhane.llm.base import reminder  # noqa: E402
from tamirhane.llm.claude_sdk import PREFIX, SERVER, ClaudeSdkRunner  # noqa: E402
from tamirhane.llm.probe import probe  # noqa: E402
from tamirhane.roles import ROLES  # noqa: E402
from tamirhane.tools import LAST_CALL_TURNS, RESULT_CHARS  # noqa: E402
from tests.test_tools import box  # noqa: E402

FIXED = "greeting=hello\nfarewell=bye\ncount=3\n"


def result(subtype="success", *, cost=None, usage=None, is_error=False, text=None, **more):
    return sdk.ResultMessage(subtype=subtype, duration_ms=5, duration_api_ms=4, is_error=is_error, num_turns=1, session_id="s1",
                             total_cost_usd=cost, usage=usage, result=text, **more)


class FakeClaude:
    """One scripted conversation. A turn is a list of steps:

    {"say": text}                       the model says something
    {"tool": name, "args": {...}}       the model calls one of the role's tools
    {"raw_tool": name, "args": {...}}   the model calls a tool by its full name (for tools that are not ours)
    a ResultMessage                     how the turn ends (default: success)
    """

    def __init__(self, options, turns):
        self.options, self.turns = options, list(turns)
        self.prompts: list[str] = []
        self.tool_results: list[tuple[str, bool, str]] = []  # what the model would read: tool, is_error, text
        self.reached: list[str] = []  # the calls that got past the hooks to the MCP server
        self.entered = self.exited = 0
        self.stopped = False  # a hook said that the turn does not go on
        self.interrupted = False
        self.thread = None
        self._ids = 0

    async def __aenter__(self):
        self.entered += 1
        self.thread = threading.current_thread()
        self.task = asyncio.current_task()
        self.tools = mcp.Client(self.options.mcp_servers[SERVER]["instance"])
        await self.tools.__aenter__()
        return self

    async def __aexit__(self, *exc):
        assert asyncio.current_task() is self.task, "the client must be closed by the task that opened it"
        try:
            await self.tools.__aexit__(*exc)
        finally:  # also when the task was cancelled: the block was left, which is what stops Claude Code
            self.exited += 1

    async def query(self, prompt):
        assert asyncio.current_task() is self.task
        self.prompts.append(prompt)

    async def interrupt(self):
        assert not self.exited
        self.interrupted = True

    def _id(self, prefix):
        self._ids += 1
        return f"{prefix}_{self._ids}"

    async def _permitted(self, name, args, call_id):
        for matcher in self.options.hooks.get("PreToolUse", []):
            for hook in matcher.hooks:
                try:
                    said = await hook({"hook_event_name": "PreToolUse", "tool_name": name, "tool_input": args, "tool_use_id": call_id,
                                       "session_id": "s1", "cwd": str(self.options.cwd)}, call_id, {"signal": None})
                except Exception as exc:
                    if matcher.on_failure == "block":
                        return False, f"hook failed: {exc}"
                    continue
                self.stopped = self.stopped or said.get("continue_") is False
                output = said.get("hookSpecificOutput", {})
                if output.get("permissionDecision") == "deny":
                    return False, output.get("permissionDecisionReason", "")
        return True, ""

    async def receive_response(self):
        steps = self.turns.pop(0)
        ending = result()
        self.stopped = False
        for step in steps:
            if self.stopped:  # Claude Code 2.1 ends the turn as a success then, without asking the model again
                break
            if isinstance(step, sdk.ResultMessage):
                ending = step
            elif "say" in step:
                yield sdk.AssistantMessage(content=[sdk.TextBlock(text=step["say"])], model="fake", message_id=self._id("msg"))
            else:
                name = step["raw_tool"] if "raw_tool" in step else PREFIX + step["tool"]
                call_id, args = self._id("toolu"), step.get("args", {})
                yield sdk.AssistantMessage(content=[sdk.ToolUseBlock(id=call_id, name=name, input=args)], model="fake",
                                           message_id=step.get("message_id") or self._id("msg"))
                allowed, reason = await self._permitted(name, args, call_id)
                if not allowed:
                    is_error, text = True, reason
                elif not name.startswith(PREFIX):
                    is_error, text = False, "ran a tool of Claude Code"  # must never happen
                else:
                    self.reached.append(name.removeprefix(PREFIX))
                    done = await self.tools.call_tool(name.removeprefix(PREFIX), args)
                    is_error, text = bool(done.is_error), "".join(block.text for block in done.content)
                self.tool_results.append((name, is_error, text))
                yield sdk.UserMessage(content=[sdk.ToolResultBlock(tool_use_id=call_id, content=text, is_error=is_error)])
        yield ending


class Kit:
    def __init__(self, ws):
        self.ws = ws
        self.log: list[tuple[str, dict]] = []
        self.clients: list[FakeClaude] = []

    def file(self, rel) -> Path:
        return self.ws.tree.path / rel

    def session(self, *turns, role_id="coder", role_changes=None, fail=None, **options):
        self.role = dataclasses.replace(ROLES[role_id], **(role_changes or {}))
        self.toolbox = box(self.ws, self.log, role_id, **(role_changes or {}))

        def factory(agent_options):
            if fail is not None:
                raise fail
            self.clients.append(FakeClaude(agent_options, turns))
            return self.clients[-1]

        self.runner = ClaudeSdkRunner(model="claude-test", name="claude-test", client_factory=factory, **options)
        self.opened = self.runner.open(self.role, self.toolbox, lambda kind, data: self.log.append((kind, data)))
        return self.opened

    @property
    def claude(self) -> FakeClaude:
        return self.clients[-1]

    def kinds(self):
        return [kind for kind, _ in self.log]

    def events(self, kind):
        return [data for k, data in self.log if k == kind]


@pytest.fixture
def kit(ws):
    made = Kit(ws)
    yield made
    if getattr(made, "opened", None) is not None:
        made.opened.close()


FIX = [{"tool": "read_file", "args": {"path": "app/settings.txt"}},
       {"say": "A typo in the greeting."},
       {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=helo", "new": "greeting=hello"}},
       {"tool": "submit_fix", "args": {"summary": "fixed the greeting"}}]


def test_claude_gets_the_roles_tools_and_nothing_of_its_own(kit):
    kit.session(FIX).send("Fix the bug.")
    options = kit.claude.options
    assert options.tools == []  # none of Claude Code's own tools: no Bash, no Read, no Write
    assert options.strict_mcp_config is True and options.setting_sources == []  # nothing from the owner's own Claude Code setup
    assert options.allowed_tools == [PREFIX + name for name in ROLES["coder"].tools]
    assert options.system_prompt.startswith(ROLES["coder"].system_prompt) and options.model == "claude-test"
    assert options.max_turns == ROLES["coder"].max_turns
    assert options.verbatim_prompts is True  # an "@/path" inside a bug report, a plan or test output is text, never a file to read
    assert options.env["ENABLE_TOOL_SEARCH"] == "false"  # eight tools: load them, do not make the model search for them
    assert options.env["CLAUDE_CODE_DISABLE_AUTO_MEMORY"] == "1"  # no role reads what another one noted in an earlier job
    assert options.env["CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS"] == "0"  # a test run takes minutes; the role waits for it
    [matcher] = options.hooks["PreToolUse"]
    assert matcher.matcher is None and matcher.on_failure == "block"  # every tool call, and a broken hook blocks
    scratch = Path(options.cwd)
    assert scratch.is_dir() and not list(scratch.iterdir()) and kit.ws.tree.path not in (scratch, *scratch.parents)

    async def offered():
        async with mcp.Client(options.mcp_servers[SERVER]["instance"]) as client:
            return (await client.list_tools()).tools

    tools = asyncio.run(offered())
    assert [tool.name for tool in tools] == list(ROLES["coder"].tools)
    by_name = {spec.name: spec for spec in kit.toolbox.specs()}
    for tool in tools:
        assert tool.input_schema == by_name[tool.name].parameters and tool.description == by_name[tool.name].description
        assert tool.meta["anthropic/maxResultSizeChars"] > RESULT_CHARS  # else a long file would be put aside where no tool can read it


def test_claude_is_not_misled_about_the_folder_it_works_in(kit, tmp_path, monkeypatch):
    """Claude Code tells the model its own working directory. Models believe it and look for the repository there."""
    work = tmp_path / "work"
    monkeypatch.setattr(claude_sdk, "WORK_DIR", str(work))
    kit.session([FIX[3]]).send("Fix the bug.")  # there is no such folder on this machine: the role is told what the reported one is
    said = kit.claude.options.system_prompt.removeprefix(ROLES["coder"].system_prompt)
    assert "empty folder" in said and str(work) in said
    kit.opened.close()

    work.mkdir()
    kit.session([FIX[3]]).send("Fix the bug.")  # the reported folder has the name that the commands see: nothing to put right
    assert kit.claude.options.cwd == str(work) and "empty folder" not in kit.claude.options.system_prompt
    kit.opened.close()
    assert work.is_dir()  # other sessions use it too

    (work / "CLAUDE.md").write_text("someone's own notes")
    kit.session([FIX[3]]).send("Fix the bug.")
    assert kit.claude.options.cwd != str(work)  # Claude Code gets an empty folder, whatever its name


def test_tool_calls_go_through_the_tool_box_and_the_role_hands_in(kit):
    done = kit.session(FIX).send("Fix the bug.")
    assert (done.stop, done.error) == ("submitted", "")
    assert done.submission == {"tool": "submit_fix", "args": {"summary": "fixed the greeting"}}
    assert done.text == "A typo in the greeting."
    assert kit.file("app/settings.txt").read_text() == FIXED
    assert kit.kinds() == ["prompt", "tool_call", "hook", "tool_result", "message", "tool_call", "hook", "tool_result",
                           "tool_call", "hook", "tool_result", "usage"]
    assert kit.log[0] == ("prompt", {"text": "Fix the bug."}) and kit.claude.prompts == ["Fix the bug."]
    assert [is_error for _, is_error, _ in kit.claude.tool_results] == [False, False, False]
    assert "greeting=helo" in kit.claude.tool_results[0][2]


def test_rule_stops_the_call_in_the_hook_before_any_tool_runs(kit):
    forbidden = {"tool": "write_file", "args": {"path": "checks/test_main.txt", "content": "nothing to see"}}
    before = kit.file("checks/test_main.txt").read_text()
    done = kit.session([forbidden, {"tool": "give_up", "args": {"reason": "the test is wrong"}}]).send("Fix the bug.")
    assert done.stop == "gave_up"
    assert kit.file("checks/test_main.txt").read_text() == before
    name, is_error, text = kit.claude.tool_results[0]
    assert is_error and "read-only for the coder" in text  # the model is told why
    assert kit.claude.reached == ["give_up"]  # stopped by the hook: the refused call never got as far as the tool
    hooks = kit.events("hook")
    assert [(h["tool"], h["allowed"]) for h in hooks] == [("write_file", False), ("give_up", True)]  # recorded once, like any refused call
    assert kit.events("tool_result")[0]["ok"] is False and kit.events("tool_result")[0]["text"].startswith("denied:")


def test_rule_check_that_breaks_is_a_fault_of_the_installation_not_a_refusal(kit):
    # A crash in our own hook blocks every call the role makes. Left at that, the job would end as a model that
    # could not do the work and a measurement would count it; it is the installation that failed.
    session = kit.session(FIX)

    def broken(tool, args):
        raise KeyError("recipe")

    kit.toolbox.policy.check = broken
    result = session.send("Fix the bug.")
    assert (result.stop, result.submission) == ("fault", None)
    assert kit.toolbox.fault == "the rule check failed (KeyError: 'recipe')"
    assert kit.claude.reached == [] and kit.file("app/settings.txt").read_text() != FIXED
    assert all(is_error and "fault of this installation" in text for _, is_error, text in kit.claude.tool_results)
    assert {"status": "hook", "text": "the rule check failed (KeyError: 'recipe')"} in kit.events("error")


def test_tools_of_claude_code_itself_are_refused(kit):
    done = kit.session([{"raw_tool": "Bash", "args": {"command": "rm -rf tests"}}, {"raw_tool": "mcp__other__read", "args": {}},
                        {"tool": "give_up", "args": {"reason": "no shell"}}]).send("Fix the bug.")
    assert done.stop == "gave_up"
    assert [(name, is_error) for name, is_error, _ in kit.claude.tool_results[:2]] == [("Bash", True), ("mcp__other__read", True)]
    refused = [h for h in kit.events("hook") if not h["allowed"]]
    assert [h["tool"] for h in refused] == ["Bash", "mcp__other__read"] and "not one of this role's tools" in refused[0]["reason"]


def test_nothing_runs_after_the_role_has_handed_in(kit):
    late = {"tool": "write_file", "args": {"path": "app/extra.txt", "content": "late"}}
    done = kit.session([FIX[2], FIX[3], late]).send("Fix the bug.")
    assert done.stop == "submitted" and not kit.file("app/extra.txt").exists()
    assert kit.claude.tool_results[-1][1] is True and "already handed in" in kit.claude.tool_results[-1][2]
    assert kit.claude.reached == ["replace_in_file", "submit_fix"]
    assert [h["tool"] for h in kit.events("hook")] == ["replace_in_file", "submit_fix"]  # the late call never reached the tool box


def test_hand_in_guard_also_holds_inside_the_tool_when_no_hook_ran(kit):
    session = kit.session([FIX[3]])
    session.send("Fix the bug.")

    async def call_directly():
        async with mcp.Client(kit.claude.options.mcp_servers[SERVER]["instance"]) as client:
            return await client.call_tool("write_file", {"path": "app/extra.txt", "content": "late"})

    done = asyncio.run(call_directly())
    assert done.is_error and "already handed in" in done.content[0].text and not kit.file("app/extra.txt").exists()


def test_tokens_are_per_turn_and_cost_is_what_the_running_total_grew_by(kit):
    first = [{"say": "Looking."}, {"tool": "read_file", "args": {"path": "app/settings.txt"}, "message_id": "msg_a"},
             {"tool": "list_files", "args": {}, "message_id": "msg_a"},  # two calls of one answer: one request
             {"tool": "give_up", "args": {"reason": "later"}},
             result(cost=0.10, usage={"input_tokens": 100, "cache_creation_input_tokens": 50, "cache_read_input_tokens": 900, "output_tokens": 40})]
    second = [FIX[2], FIX[3], result(cost=0.25, usage={"input_tokens": 10, "cache_read_input_tokens": 1200, "output_tokens": 30})]
    session = kit.session(first, second)
    one, two = session.send("Fix the bug."), session.send("Try again.")
    assert (one.usage.input_tokens, one.usage.output_tokens, one.usage.requests) == (1050, 40, 3)
    assert one.usage.cost_usd == pytest.approx(0.10)
    assert (two.usage.input_tokens, two.usage.output_tokens, two.usage.requests) == (1210, 30, 2)
    assert two.usage.cost_usd == pytest.approx(0.15)  # the result carries the session's running total, not the turn's cost
    assert [u["input_tokens"] for u in kit.events("usage")] == [1050, 1210]


def test_cost_is_left_unknown_when_the_result_carries_none(kit):
    done = kit.session([FIX[3], result(cost=0.0, usage={"input_tokens": 5, "output_tokens": 1})]).send("Fix the bug.")
    assert done.usage.cost_usd is None and done.usage.input_tokens == 5


def test_second_message_goes_on_in_the_same_conversation(kit):
    session = kit.session([FIX[3]], [FIX[3]])
    session.send("Fix the bug.")
    again = session.send("The gate said no.")
    assert again.stop == "submitted" and len(kit.clients) == 1
    assert kit.claude.prompts == ["Fix the bug.", "The gate said no."] and kit.claude.entered == 1


def test_role_that_only_talks_is_reminded_once(kit):
    talk = [{"say": "I think it is fine."}]
    assert kit.session(talk, [FIX[3]]).send("Fix the bug.").stop == "submitted"
    assert kit.claude.prompts == ["Fix the bug.", reminder(ROLES["coder"])]
    kit.opened.close()

    done = kit.session(talk, talk).send("Fix the bug.")
    assert (done.stop, done.text) == ("no_tool", "I think it is fine.")
    assert kit.claude.prompts == ["Fix the bug.", reminder(ROLES["coder"])] and done.usage.requests == 2


def test_the_model_hears_that_its_turns_are_running_out(kit):
    def look(lines, **more):
        return {"tool": "read_file", "args": {"path": "app/settings.txt", "lines": lines}, **more}

    # Two calls in one answer are one turn: Claude Code reports them as pieces of the same message.
    turn = [look(1, message_id="one"), look(2, message_id="one"), look(3), look(4), look(5), result("error_max_turns", is_error=True)]
    session = kit.session(turn, turn, role_changes={"max_turns": 4})
    for _ in range(2):  # every message starts the count again
        assert session.send("Fix.").stop == "max_turns"
    said = [text for _, _, text in kit.claude.tool_results]
    for first, same_answer, second, third, _ in (said[:5], said[5:]):
        assert "turn" not in first + same_answer and "2 turns left" in second and "last turn" in third


def test_a_last_call_goes_on_in_the_same_conversation(kit):
    look = {"tool": "read_file", "args": {"path": "app/settings.txt", "lines": 1}}
    session = kit.session([FIX[2], result("error_max_turns", is_error=True)], [look, FIX[3]])
    assert session.send("Fix.").stop == "max_turns"
    kit.toolbox.closing = True
    done = session.send("Hand in now.")
    assert (done.stop, done.submission["args"], done.usage.requests) == ("submitted", {"summary": "fixed the greeting"}, 2)
    assert kit.claude.prompts == ["Fix.", "Hand in now."] and kit.claude.reached == ["replace_in_file", "submit_fix"]
    _, is_error, said = kit.claude.tool_results[1]
    assert is_error and "used up" in said
    assert [data["allowed"] for data in kit.events("hook")] == [True, False, True]  # the refused look is on the record


def test_a_last_call_without_a_hand_in_is_cut_short(kit):
    looks = [{"tool": "read_file", "args": {"path": "app/settings.txt", "lines": n}} for n in range(1, 9)]
    session = kit.session(looks)  # Claude Code itself would let it go on: its own limit is the role's
    kit.toolbox.closing = True
    done = session.send("Hand in now.")
    assert (done.stop, done.usage.requests, len(kit.claude.prompts)) == ("max_turns", LAST_CALL_TURNS, 1)
    assert len(kit.events("hook")) == LAST_CALL_TURNS and kit.claude.reached == []


def test_a_last_call_answered_in_words_is_reminded_of_what_still_works(kit):
    session = kit.session([{"say": "I am nearly there."}], [{"say": "Really."}])
    kit.toolbox.closing = True
    assert session.send("Hand in now.").stop == "no_tool"
    assert kit.claude.prompts[1:] == [reminder(ROLES["coder"], closing=True)] and "Keep working" not in kit.claude.prompts[1]


def test_turn_limit_is_reported_as_such(kit):
    done = kit.session([FIX[0], result("error_max_turns", is_error=True, errors=["Reached maximum number of turns (60)"])]).send("Fix.")
    assert done.stop == "max_turns" and done.submission is None


@pytest.mark.parametrize("ending, words", [
    (result(is_error=True, text="API Error: Overloaded", api_error_status=529, terminal_reason="api_error"), ("529", "Overloaded")),
    (result("error_during_execution", is_error=True, errors=["the process crashed"]), ("the process crashed",)),
    (result(is_error=True, text="", stop_reason="refusal"), ("refusal",)),
    (result(is_error=True, text="Claude usage limit reached. Your limit will reset at 5pm."), ("usage limit reached",)),
])
def test_turn_that_ends_in_an_error_says_which(kit, ending, words):
    done = kit.session([{"say": "Starting."}, ending]).send("Fix the bug.")
    assert done.stop == "error" and done.submission is None
    for word in words:
        assert word in done.error
    assert kit.events("error")[-1]["text"] == done.error
    assert len(kit.claude.prompts) == 1  # an error is not answered with a reminder


def test_work_handed_in_counts_even_if_the_turn_then_ends_badly(kit):
    done = kit.session([FIX[3], result("error_max_turns", is_error=True)]).send("Fix the bug.")
    assert done.stop == "submitted"


def test_session_that_cannot_start_is_an_error_result_not_an_exception(kit):
    session = kit.session(fail=sdk.CLINotFoundError("Claude Code not found"))
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "Claude Code not found" in done.error
    assert session.send("Again.").stop == "error"  # and it stays that way
    session.close()


def test_connection_lost_in_the_middle_of_a_turn_is_an_error_result(kit):
    class Dropping(FakeClaude):
        async def receive_response(self):
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text="Starting.")], model="fake", message_id="msg_1")
            raise sdk.CLIConnectionError("the process went away")

    session = kit.session()
    kit.runner.client_factory = lambda options: Dropping(options, [])
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "the process went away" in done.error and done.text == "Starting."


def test_claude_code_that_goes_silent_ends_the_turn_as_an_error_and_is_stopped(kit):
    class Silent(FakeClaude):
        async def receive_response(self):
            yield sdk.AssistantMessage(content=[sdk.TextBlock(text="Starting.")], model="fake", message_id="msg_1")
            await asyncio.Event().wait()  # and then nothing more, ever

    session, made = kit.session(idle_limit=0.4), []
    kit.runner.client_factory = lambda options: made.append(Silent(options, [])) or made[-1]
    started = time.monotonic()
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "said nothing" in done.error
    assert time.monotonic() - started < 10  # the job does not hang with it
    assert kit.events("error")[-1] == {"status": "silent", "text": done.error}
    assert session.send("Again.").stop == "error"  # the conversation is over
    session.close()
    assert made[0].exited == 1  # and Claude Code was stopped, not left running


def test_tool_call_that_takes_longer_than_the_limit_is_not_silence(kit):
    session = kit.session(FIX, idle_limit=0.4)
    run = kit.toolbox.run

    def slow(name, args):
        if name == "read_file":
            time.sleep(1.2)  # a test run takes minutes; Claude Code says nothing meanwhile
        return run(name, args)

    kit.toolbox.run = slow
    assert session.send("Fix the bug.").stop == "submitted"


def test_plan_limit_warnings_are_written_to_the_record(kit):
    class Limited(FakeClaude):
        async def receive_response(self):
            info = sdk.RateLimitInfo(status="allowed_warning", resets_at=1798200000, rate_limit_type="five_hour", utilization=0.91,
                                     overage_status=None, overage_resets_at=None, overage_disabled_reason=None, raw={})
            yield sdk.RateLimitEvent(rate_limit_info=info, uuid="u1", session_id="s1")
            async for message in super().receive_response():
                yield message

    session = kit.session()
    kit.runner.client_factory = lambda options: Limited(options, [[FIX[3]]])
    assert session.send("Fix the bug.").stop == "submitted"
    assert kit.events("limit") == [{"status": "allowed_warning", "type": "five_hour", "utilization": 0.91, "resets_at": 1798200000}]


def past_the_plan(overage_status):
    """A Claude Code whose first answer says that the plan's own limit is used up."""
    class PastThePlan(FakeClaude):
        async def receive_response(self):
            info = sdk.RateLimitInfo(status="rejected", resets_at=1798200000, rate_limit_type="five_hour", overage_status=overage_status)
            yield sdk.RateLimitEvent(rate_limit_info=info, uuid="u1", session_id="s1")
            async for message in super().receive_response():
                yield message
    return PastThePlan


@pytest.mark.parametrize("overage_status", ["allowed", "allowed_warning"])
def test_session_ends_where_the_plan_ends_and_a_bill_would_begin(kit, overage_status):
    # An account may allow extra usage. Claude Code then goes on at API prices without a word; nobody said yes to that.
    session, made = kit.session(), []
    kit.runner.client_factory = lambda options: made.append(past_the_plan(overage_status)(options, [[FIX[3]]])) or made[-1]
    done = session.send("Fix the bug.")
    assert done.stop == "error" and "extra usage" in done.error
    assert made[0].reached == []
    assert made[0].interrupted  # leaving the client is not enough: Claude Code then goes on asking the model until it is stopped
    assert kit.events("limit")[-1]["status"] == "rejected"
    assert session.send("Again.").stop == "error"  # the conversation is over
    session.close()
    assert made[0].exited == 1  # and Claude Code was stopped


@pytest.mark.parametrize("overage_status", ["rejected", None])
def test_used_up_plan_without_extra_usage_is_left_to_claude_code(kit, overage_status):
    session = kit.session()  # Claude Code refuses to go on by itself; what it answers then is a failed turn like any other
    kit.runner.client_factory = lambda options: past_the_plan(overage_status)(options, [[FIX[3]]])
    assert session.send("Fix the bug.").stop == "submitted"


def test_close_ends_the_conversation_and_cleans_up(kit):
    session = kit.session([FIX[3]])
    session.send("Fix the bug.")
    claude, scratch = kit.claude, Path(kit.claude.options.cwd)
    assert claude.thread is not threading.current_thread() and claude.thread.is_alive()
    session.close()
    assert claude.exited == 1 and not claude.thread.is_alive() and not scratch.exists()
    session.close()  # twice is fine


def test_session_that_was_never_used_closes_quietly(kit):
    kit.session([FIX[3]]).close()
    assert kit.clients == []  # Claude was never started


def test_effort_and_extra_environment_are_passed_on(kit):
    kit.session([FIX[3]], effort="high", env={"ANTHROPIC_BASE_URL": "http://gateway.test"}).send("Fix the bug.")
    options = kit.claude.options
    assert options.effort == "high" and options.env["ANTHROPIC_BASE_URL"] == "http://gateway.test"
    assert options.env["ENABLE_TOOL_SEARCH"] == "false"


def test_role_changes_do_not_leak_between_sessions(kit):
    planner = kit.session([{"tool": "submit_plan", "args": {"plan": "look at app/settings.txt"}}], role_id="planner")
    assert planner.send("Plan.").stop == "submitted"
    assert kit.claude.options.allowed_tools == [PREFIX + name for name in ROLES["planner"].tools]
    assert dataclasses.is_dataclass(kit.claude.options)


def test_model_check_runs_through_this_runner_with_its_own_small_tool_box():
    # The check brings its own tool box. This runner asks a tool box for a rule decision before every call and runs
    # the call through it, a role's box and the check's alike: on a live Claude model the check found a box that had neither.
    clients = []

    def factory(options):
        clients.append(FakeClaude(options, [
            [{"tool": "lookup_code", "args": {"word": "tamirhane"}}, {"tool": "submit_answer", "args": {"answer": "K7Q2"}}],
            [{"tool": "lookup_code", "args": {"word": "kanit"}}, {"tool": "submit_answer", "args": {"answer": "M3X9"}}],
        ]))
        return clients[-1]

    checked = probe(ClaudeSdkRunner(model="claude-test", name="claude-test", client_factory=factory), codes=("K7Q2", "M3X9"))

    assert clients[0].tool_results[0] == (PREFIX + "lookup_code", False, "The code for 'tamirhane' is K7Q2.")
    assert clients[0].reached == ["lookup_code", "submit_answer"] * 2
    assert (checked.ok, checked.stop, checked.answer, checked.error) == (True, "submitted", "M3X9", "")
