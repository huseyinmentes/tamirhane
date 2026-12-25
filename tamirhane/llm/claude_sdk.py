"""A runner that works a role through the Claude Agent SDK.

The SDK runs Claude Code's agent loop. Here that loop gets none of Claude
Code's own tools: no shell, no file tools, nothing from the owner's own Claude
Code setup. The role's tools reach it through an in-process MCP server, every
call first passes a PreToolUse hook that asks the same Policy as every other
runner, and what a tool does is done by the same ToolBox. So a role behaves
under the same rules whether Claude or another model plays it.

The orchestrator is plain synchronous code and the SDK is async, and one SDK
client has to live in a single task from connect to disconnect. Each session
therefore owns a thread with an event loop in which one task serves the whole
conversation; `send` hands that task a message and waits for the answer.
"""

from __future__ import annotations

import asyncio
import shutil
import tempfile
import threading
import time
from collections.abc import Callable, Mapping
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FutureTimeout
from contextlib import suppress
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ClaudeAgentOptions,
    ClaudeSDKClient,
    HookMatcher,
    RateLimitEvent,
    RateLimitInfo,
    ResultMessage,
    SdkMcpTool,
    TextBlock,
    ToolAnnotations,
    create_sdk_mcp_server,
)

from tamirhane.llm.base import OnEvent, SessionResult, Usage, handed_in, reminder
from tamirhane.roles import RoleSpec
from tamirhane.sandbox import WORK_DIR
from tamirhane.tools import BROKEN, RESULT_CHARS, ToolBox, ToolSpec

SERVER = "tamirhane"
PREFIX = f"mcp__{SERVER}__"  # how Claude Code names the tools of an MCP server
HANDED_IN = "not run: you had already handed in your work in this turn"

# Settings of Claude Code that would get in the way of a role (https://code.claude.com/docs/en/agent-sdk/tool-search and /en/mcp, /en/memory):
ENV = {
    "ENABLE_TOOL_SEARCH": "false",  # a role has a handful of tools: show them all, do not make the model search for them
    "CLAUDE_CODE_MCP_AUTO_BACKGROUND_MS": "0",  # a test run can take minutes; the role waits for it instead of moving on
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",  # its notes are kept per folder, and all jobs share one: each job starts from nothing
}
# Claude Code opens every conversation with a note on the machine it runs on: its working directory, and to run nothing
# that was downloaded without precautions. No switch for that note is documented, and models act on it: they looked for the
# repository in the reported folder and ran its code in ways that could not find the package.
ABOUT_THE_NOTE = """

The conversation opens with a note on the machine that Claude Code runs on. Your tools work somewhere else, in the sandbox. What the note says about downloaded files is not about this repository: you are here to build and run its code."""
ABOUT_THE_FOLDER = " The working directory it names is an empty folder that no tool of yours can see; the repository is at {folder}."
_INPUT_KEYS = ("input_tokens", "cache_creation_input_tokens", "cache_read_input_tokens")
# How long Claude Code may say nothing while none of our tools is running. A model that thinks hard can be quiet for
# minutes; a process that hangs is quiet for ever, and a job (and a whole measurement behind it) must not hang with it.
IDLE_LIMIT = 900.0
BILLED = "the limit of the Claude plan is used up, and going on would be billed as extra usage; the session was stopped"


def _decision(verdict: str, reason: str = "") -> dict:
    output = {"hookEventName": "PreToolUse", "permissionDecision": verdict}
    if reason:
        output["permissionDecisionReason"] = reason
    return {"hookSpecificOutput": output}


def _why(result: ResultMessage, said: str) -> str:
    """What went wrong in a turn that ended as an error, in the words Claude Code gave."""
    if result.stop_reason == "refusal":
        return f"the model declined to answer (refusal): {result.result or said}".rstrip(": ")
    text = result.result or "; ".join(result.errors or ()) or said or result.terminal_reason or result.subtype
    return f"HTTP {result.api_error_status}: {text}" if result.api_error_status else text


def _billed(info: RateLimitInfo) -> bool:
    """The plan's own limit is used up and the account allows extra usage: Claude Code goes on, at API prices."""
    return info.status == "rejected" and info.overage_status in ("allowed", "allowed_warning")


class ClaudeSdkSession:
    def __init__(self, runner: ClaudeSdkRunner, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent):
        self.runner, self.role, self.toolbox, self.on_event = runner, role, toolbox, on_event
        self._thread: threading.Thread | None = None
        self._loop: asyncio.AbstractEventLoop | None = None
        self._inbox: asyncio.Queue | None = None
        self._task: asyncio.Task | None = None
        self._ready = threading.Event()
        self._heard = 0.0  # when Claude Code last gave a sign of life (time.monotonic)
        self._working = 0  # tool calls of ours that are running now
        self._failure = ""
        self._scratch: str | None = None
        self._cost_seen = 0.0  # the session's running cost total as of the last result

    # ---------------------------------------------------------------- the caller's side (any thread)

    def send(self, message: str) -> SessionResult:
        self.on_event("prompt", {"text": message})
        self._heard = time.monotonic()
        if self._thread is None:
            self._thread = threading.Thread(target=lambda: asyncio.run(self._serve()), name=f"claude-{self.role.id}", daemon=True)
            self._thread.start()
            self._ready.wait(timeout=30)
        reply: Future[SessionResult] = Future()
        try:
            self._loop.call_soon_threadsafe(self._inbox.put_nowait, (message, reply))
        except (RuntimeError, AttributeError):  # the loop has ended, or it never started
            return self._broken()
        while True:
            try:
                return reply.result(timeout=0.5)
            except FutureTimeout:
                if not self._thread.is_alive():
                    return reply.result(timeout=0) if reply.done() else self._broken()
                if not self._working and time.monotonic() - self._heard > self.runner.idle_limit:
                    return self._silent()

    def _silent(self) -> SessionResult:
        """Claude Code has said nothing for too long and no tool of ours is running: the conversation is given up and stopped."""
        self._failure = f"Claude Code said nothing for {self.runner.idle_limit:.0f} seconds; the session was stopped"
        self.on_event("error", {"status": "silent", "text": self._failure})
        try:
            self._loop.call_soon_threadsafe(self._task.cancel)  # leaving the client's block stops the Claude Code process
        except (RuntimeError, AttributeError):
            pass
        return self._broken()

    def _broken(self) -> SessionResult:
        return SessionResult("error", None, "", Usage(), self._failure or "the Claude session has ended")

    def close(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            try:
                self._loop.call_soon_threadsafe(self._inbox.put_nowait, None)
            except RuntimeError:
                pass
            self._thread.join(timeout=60)
        if self._scratch is not None:
            shutil.rmtree(self._scratch, ignore_errors=True)
            self._scratch = None

    # ---------------------------------------------------------------- the session's own task

    async def _serve(self) -> None:
        self._loop, self._inbox, self._task = asyncio.get_running_loop(), asyncio.Queue(), asyncio.current_task()
        self._ready.set()
        try:
            async with self.runner.client_factory(self._options()) as client:
                while not self._failure and (job := await self._inbox.get()) is not None:
                    message, reply = job
                    reply.set_result(await self._turn(client, message))
        except asyncio.CancelledError:
            pass  # given up by `send` after a long silence; the client was closed on the way out
        except Exception as exc:  # could not connect, or a broken connection could not be closed in order
            if not self._failure:
                self._failure = f"{type(exc).__name__}: {exc}"
                self.on_event("error", {"status": "session", "text": self._failure[:2000]})

    def _options(self) -> ClaudeAgentOptions:
        specs = self.toolbox.specs()
        folder = self._folder()
        return ClaudeAgentOptions(
            model=self.runner.model,
            system_prompt=self.role.system_prompt + ABOUT_THE_NOTE + ("" if folder == WORK_DIR else ABOUT_THE_FOLDER.format(folder=WORK_DIR)),
            tools=[],  # none of Claude Code's own tools
            mcp_servers={SERVER: create_sdk_mcp_server(SERVER, "1.0.0", tools=[self._tool(spec) for spec in specs])},
            strict_mcp_config=True,  # no MCP servers from the machine's own configuration
            setting_sources=[],  # no settings, hooks or CLAUDE.md of the user or of a project
            allowed_tools=[PREFIX + spec.name for spec in specs],
            hooks={"PreToolUse": [HookMatcher(hooks=[self._before_tool], on_failure="block")]},
            max_turns=self.role.max_turns,
            verbatim_prompts=True,  # prompts carry bug reports, plans and test output: an "@/path" in them is text, not a file to read
            cwd=folder,
            env={**ENV, **self.runner.env},
            effort=self.runner.effort,
        )

    def _folder(self) -> str:
        """The folder that Claude Code runs in and tells the model about. It is empty; best it has the name that the commands see."""
        here = Path(WORK_DIR)
        if here.is_dir() and not any(here.iterdir()):  # the product's own image has one
            return WORK_DIR
        self._scratch = tempfile.mkdtemp(prefix="tamirhane-claude-")
        return self._scratch

    def _tool(self, spec: ToolSpec) -> SdkMcpTool:
        async def handler(args: dict) -> dict:
            if self.toolbox.submission is not None:
                ok, text = False, HANDED_IN
            else:  # the tool box checks the rules again and writes the record; a test run can take minutes, so off the loop
                self._working += 1  # Claude Code says nothing while it waits for a tool: that is not silence
                try:
                    ok, text = await asyncio.to_thread(self.toolbox.run, spec.name, args)
                finally:
                    self._working -= 1
                    self._heard = time.monotonic()
            return {"content": [{"type": "text", "text": text}], "is_error": not ok}

        # Above 50,000 characters Claude Code puts a result into a file for the model to read, and a role has no tool for that.
        return SdkMcpTool(name=spec.name, description=spec.description, input_schema=spec.parameters, handler=handler,
                          annotations=ToolAnnotations(maxResultSizeChars=RESULT_CHARS + 1_000))

    async def _before_tool(self, input_data, tool_use_id, context) -> dict:
        """The PreToolUse hook: the rules decide before Claude Code runs anything."""
        try:
            return await self._ruling(input_data)
        except Exception as exc:
            # Claude Code blocks the call when a hook breaks, and the role would look like one that could not do
            # its work. It is this installation that failed: the turn ends as a fault and the run is no result.
            self.toolbox.fault = f"the rule check failed ({type(exc).__name__}: {exc})"
            self.on_event("error", {"status": "hook", "text": self.toolbox.fault})
            return _decision("deny", BROKEN)

    async def _ruling(self, input_data) -> dict:
        name, args = str(input_data.get("tool_name", "")), input_data.get("tool_input")
        self._heard = time.monotonic()
        if not name.startswith(PREFIX):
            reason = f"{name} is not one of this role's tools"
            self.on_event("hook", {"tool": name, "allowed": False, "reason": reason})
            return _decision("deny", reason)
        tool = name.removeprefix(PREFIX)
        if self.toolbox.submission is not None:
            return _decision("deny", HANDED_IN)
        decision = self.toolbox.ruling(tool, args)
        if decision.allowed:
            return _decision("allow")
        # Refused, so nothing will run. The call still goes to the tool box, which refuses it too and
        # writes it to the record exactly like a refused call of any other runner.
        await asyncio.to_thread(self.toolbox.run, tool, args)
        # Claude Code knows only the role's own turn limit, so the end of a last call that brings nothing is set here.
        end = {"continue_": False, "stopReason": "the role's turns are over"} if self._cut_off() else {}
        return {**end, **_decision("deny", decision.reason)}

    def _cut_off(self) -> bool:
        return self.toolbox.closing and self.toolbox.turns >= self.toolbox.limit

    async def _turn(self, client, message: str) -> SessionResult:
        usage, text, reminded = Usage(), "", False
        while True:
            result, said, requests = None, "", set()
            self.toolbox.begin()  # Claude Code counts the turns of every message anew
            try:
                await client.query(message)
                async for item in client.receive_response():
                    self._heard = time.monotonic()
                    if isinstance(item, AssistantMessage):
                        if item.parent_tool_use_id is None and item.message_id and item.message_id not in requests:
                            requests.add(item.message_id)  # the pieces of one answer share its id
                            self.toolbox.next_turn()
                        said = item.error or said
                        for block in item.content:
                            if isinstance(block, TextBlock) and block.text.strip():
                                text = block.text
                                self.on_event("message", {"text": text})
                    elif isinstance(item, RateLimitEvent) and item.rate_limit_info.status != "allowed":
                        info = item.rate_limit_info
                        self.on_event("limit", {"status": info.status, "type": info.rate_limit_type, "utilization": info.utilization,
                                                "resets_at": info.resets_at})
                        if _billed(info):  # the plan was put at our disposal, a bill was not
                            self._failure = BILLED
                            with suppress(Exception):  # without this Claude Code goes on asking the model until its process is stopped
                                await asyncio.wait_for(client.interrupt(), 10)
                            return self._failed(text, usage, self._failure)
                    elif isinstance(item, ResultMessage):
                        result = item
            except Exception as exc:  # the connection broke in the middle of the turn; this conversation is over
                self._failure = f"{type(exc).__name__}: {exc}"
                return self._failed(text, usage, self._failure)
            turn = self._usage(result, len(requests))
            usage.add(turn)
            self.on_event("usage", {key: value for key, value in vars(turn).items() if value is not None})
            if stop := handed_in(self.role, self.toolbox):
                return SessionResult(stop, self.toolbox.submission, text, usage)
            if result is None:
                return self._failed(text, usage, "Claude Code ended the turn without a result")
            if result.subtype == "error_max_turns" or self._cut_off():
                return SessionResult("max_turns", None, text, usage)
            if result.is_error:
                return self._failed(text, usage, _why(result, said))
            if reminded:
                return SessionResult("no_tool", None, text, usage)
            reminded, message = True, reminder(self.role, self.toolbox.closing)

    def _failed(self, text: str, usage: Usage, error: str) -> SessionResult:
        self.on_event("error", {"status": "turn", "text": error})
        return SessionResult("error", None, text, usage, error)

    def _usage(self, result: ResultMessage | None, requests: int) -> Usage:
        counts = (result.usage if result is not None else None) or {}
        usage = Usage(input_tokens=sum(int(counts.get(key) or 0) for key in _INPUT_KEYS),  # cached input is input too
                      output_tokens=int(counts.get("output_tokens") or 0),
                      requests=requests or (result.num_turns if result is not None else 0))
        total = result.total_cost_usd if result is not None else None
        if total:
            # The result carries the running total of the whole conversation (an estimate at list prices, made by
            # Claude Code; under a plan login it is not a bill). This turn cost what the total grew by.
            usage.cost_usd = total - self._cost_seen if total >= self._cost_seen else total
            self._cost_seen = total
        return usage


class ClaudeSdkRunner:
    def __init__(self, model: str, *, name: str = "claude", effort: str | None = None, env: Mapping[str, str] | None = None,
                 client_factory: Callable[[ClaudeAgentOptions], ClaudeSDKClient] = ClaudeSDKClient, idle_limit: float = IDLE_LIMIT):
        self.name, self.model = name, model
        self.effort = effort
        self.idle_limit = idle_limit  # seconds
        self.env = dict(env or {})  # added to the environment of the Claude Code process
        self.client_factory = client_factory

    def open(self, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent) -> ClaudeSdkSession:
        return ClaudeSdkSession(self, role, toolbox, on_event)
