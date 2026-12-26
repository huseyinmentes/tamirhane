"""A runner that works a role through Codex, signed in with a ChatGPT account.

Codex is OpenAI's coding agent. Here it gets none of its own tools: no shell, no
file tools, no settings of the owner. Each session starts one `codex app-server`
process, which speaks JSON over its standard input and output
(https://learn.chatgpt.com/docs/app-server.md), and asks it for a conversation in
which the model sees the role's text and the role's tools and nothing else. A
Codex that does not confirm this is not worked with. Every tool call comes back
here as a request and is answered by the same ToolBox as with any other runner,
so a role behaves under the same rules whether GPT, Claude or Gemini plays it.

Two things that Codex leaves open are settled here. It has no limit of turns, so
the conversation is stopped when the role's turns are over. And where the plan's
limit ends it goes on with the credits on the account; that is stopped too.
"""

from __future__ import annotations

import itertools
import json
import os
import queue
import re
import shutil
import subprocess
import tempfile
import threading
import time
from collections import deque
from collections.abc import Mapping, Sequence
from contextlib import suppress
from pathlib import Path

from tamirhane.llm.base import HANDED_IN, IDLE_LIMIT, OnEvent, SessionResult, Usage, handed_in, reminder
from tamirhane.roles import RoleSpec
from tamirhane.tools import ToolBox

# What Codex may know of the environment it is started in: how to get out to the network, and nothing that is a key.
PASSED = ("PATH", "LANG", "LC_ALL", "TZ", "TMPDIR", "HTTPS_PROXY", "HTTP_PROXY", "ALL_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "all_proxy",
          "no_proxy", "SSL_CERT_FILE", "SSL_CERT_DIR", "CODEX_CA_CERTIFICATE")
CONFIG = """\
# Written by Tamirhane before Codex starts; changes made here are lost.
forced_login_method = "chatgpt"
cli_auth_credentials_store = "file"
check_for_update_on_startup = false
web_search = "disabled"
# By itself Codex cuts the answer of a tool at about 48,000 characters. The tools here have their own limit (tools.py, RESULT_CHARS).
tool_output_token_limit = 60000

[analytics]
enabled = false

[feedback]
enabled = false

[history]
persistence = "none"

[features]
apps = false
plugins = false
memories = false
"""
QUIET = ("userMessage", "agentMessage", "reasoning", "plan", "contextCompaction", "dynamicToolCall")  # all that may happen in such a conversation
SPOKEN = ("agentMessage", "reasoning", "dynamicToolCall")  # the pieces of an answer of the model
LATE_CALLS = 3  # calls after the hand-in that are answered before the conversation is stopped
STOPPING = 60.0  # seconds in which Codex has to end a turn it was told to end
NEARLY = 90  # percent of a plan window from which on the record says how much is used
FULL = 99  # percent at which the plan counts as used up when credits come next: the news of a request arrives with the next one under way
BILLED = "the limit of the ChatGPT plan is used up, and going on would spend the credits on the account; the session was stopped"
WINDOWS = {300: "five_hour", 10080: "seven_day"}  # the lengths of a plan's windows in minutes, in the words the Claude runner uses
_COLOUR = re.compile(r"\x1b\[[0-9;]*m")


class _Over(Exception):
    """The conversation cannot go on. The text says why, `status` what kind of end it was."""

    def __init__(self, text: str, status: str = "session"):
        super().__init__(text)
        self.status = status


class _Refused(_Over):
    """Codex answered a request with an error."""


def _why(error: dict | None) -> str:
    """What went wrong in a turn that failed, in the words Codex gave."""
    error = error or {}
    kind, text = error.get("codexErrorInfo"), str(error.get("message") or "Codex gave no reason")
    if isinstance(kind, dict):  # {"name": {"httpStatusCode": 503}}
        [(name, more)] = list(kind.items())[:1] or [("", None)]
        code = (more or {}).get("httpStatusCode")
        kind = f"{name} (HTTP {code})" if code else name
    if error.get("additionalDetails"):
        text = f"{text}: {error['additionalDetails']}"
    return f"{kind}: {text}" if kind and kind != "other" else text


class CodexSession:
    def __init__(self, runner: CodexRunner, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent):
        self.runner, self.role, self.toolbox, self.on_event = runner, role, toolbox, on_event
        self._process: subprocess.Popen | None = None
        self._inbox: queue.Queue[dict | None] = queue.Queue()  # what Codex says; None: it has ended
        self._last_words: deque[str] = deque(maxlen=5)  # the end of its error output
        self._scratch: Path | None = None
        self._numbers = itertools.count(1)
        self._failure = ""  # why the conversation is over, once it is
        self._heard = 0.0  # when Codex last gave a sign of life (time.monotonic)
        self._thread = self._turn_id = ""
        self._interrupted = False
        self._turns, self._counted = 0, False  # answers to the present message, and whether the one under way is among them
        self._tokens = (0, 0)  # input and output of the whole conversation as of the last report
        self._limit_told: dict | None = None
        self._text = ""

    # ---------------------------------------------------------------- one message to the role

    def send(self, message: str) -> SessionResult:
        self.on_event("prompt", {"text": message})
        usage, reminded = Usage(), False
        self._text, self._turns = "", 0
        if self._failure:
            return self._failed(usage, self._failure)
        self.toolbox.begin()
        try:
            if self._process is None:
                self._start()
            while True:
                end = self._turn(message, usage)
                if stop := handed_in(self.role, self.toolbox):
                    return SessionResult(stop, self.toolbox.submission, self._text, usage)
                if self._failure:
                    return self._failed(usage, self._failure)
                if self._turns >= self.toolbox.limit:
                    return SessionResult("max_turns", None, self._text, usage)
                if end.get("status") != "completed":
                    return self._failed(usage, _why(end.get("error")))
                if reminded:
                    return SessionResult("no_tool", None, self._text, usage)
                reminded, message = True, reminder(self.role, self.toolbox.closing)
        except _Over as over:
            self._failure = str(over)
            self._kill()
            if stop := handed_in(self.role, self.toolbox):  # the work was in before it went wrong
                return SessionResult(stop, self.toolbox.submission, self._text, usage)
            return self._failed(usage, self._failure, over.status)

    def _failed(self, usage: Usage, error: str, status: str = "turn") -> SessionResult:
        self.on_event("error", {"status": status, "text": error[:2000]})
        return SessionResult("error", None, self._text, usage, error)

    def _turn(self, message: str, usage: Usage) -> dict:
        """Puts a message to the model and serves it until Codex reports the end of the turn; that report is returned."""
        effort = {"effort": self.runner.effort} if self.runner.effort else {}
        asked = self._post("turn/start", {"threadId": self._thread, "input": [{"type": "text", "text": message}], **effort})
        self._interrupted = self._counted = False
        late = 0
        while True:
            note = self._next()
            method, params = note.get("method"), note.get("params") or {}
            if method == "item/tool/call":
                late += self.toolbox.submission is not None
                self._serve(note["id"], params, late)
            elif method and "id" in note:  # an approval or a question that only Codex's own tools would need
                self._send({"id": note["id"], "error": {"code": -32601, "message": f"{method} is not available here"}})
            elif method == "turn/started":
                self._turn_id = params["turn"]["id"]
            elif method == "item/started":
                self._begun(str(params["item"].get("type")))
            elif method == "item/completed" and params["item"].get("type") == "agentMessage":
                if (said := str(params["item"].get("text") or "")).strip():
                    self._text = said
                    self.on_event("message", {"text": said})
            elif method == "thread/tokenUsage/updated":
                self._count(params["tokenUsage"]["total"], usage)
            elif method == "account/rateLimits/updated":
                self._watch(params["rateLimits"])
                if self._failure:
                    self._interrupt()
            elif method == "error" and params.get("willRetry"):
                self.on_event("retry", {"status": 0, "wait_s": 0, "text": _why(params.get("error"))[:200]})
            elif method == "turn/completed":
                return params["turn"]
            elif note.get("id") == asked and "error" in note:
                raise _Refused(f"Codex refused turn/start: {note['error'].get('message')}")

    def _serve(self, number: int, call: dict, late: int) -> None:
        """Runs a tool call and answers it. A conversation that ends here is stopped before the answer, or Codex would ask the model again."""
        self._new_answer()
        if late:
            ok, text = False, HANDED_IN
        else:
            ok, text = self.toolbox.run(str(call.get("tool", "")), call.get("arguments"))
            self._heard = time.monotonic()  # Codex says nothing while it waits for a tool: that is not silence
        if late >= LATE_CALLS or self.toolbox.fault or self._out_of_turns():
            self._interrupt()
        self._send({"id": number, "result": {"contentItems": [{"type": "inputText", "text": text}], "success": ok}})

    def _begun(self, kind: str) -> None:
        if kind not in QUIET:
            raise _Over(f"Codex began something of its own ({kind}). Only the role's own tools may run, so the session was stopped")
        if kind in SPOKEN:
            self._new_answer()

    def _new_answer(self) -> None:
        """The calls in one answer of the model are one turn."""
        if not self._counted:
            self._counted = True
            self._turns += 1
            self.toolbox.next_turn()

    def _out_of_turns(self) -> bool:
        return self._turns >= self.toolbox.limit and handed_in(self.role, self.toolbox) is None

    def _count(self, total: dict, usage: Usage) -> None:
        """A report of the conversation's tokens closes an answer: what it grew by is what that request took."""
        now = (int(total.get("inputTokens") or 0), int(total.get("outputTokens") or 0))  # cached input is input too
        if now == self._tokens:
            return  # the last report once more
        before = self._tokens if now >= self._tokens else (0, 0)
        self._tokens = now
        request = Usage(input_tokens=now[0] - before[0], output_tokens=now[1] - before[1], requests=1)
        usage.add(request)
        self.on_event("usage", {key: value for key, value in vars(request).items() if value is not None})
        self._new_answer()  # a call that Codex refused by itself (an unknown tool, broken JSON) is seen only here
        self._counted = False
        if self._out_of_turns():
            self._interrupt()

    def _watch(self, limits: dict) -> None:
        """Keeps an eye on the plan's windows: the record says when one is nearly used up, and nothing goes on into credits."""
        window = max((w for key in ("primary", "secondary") if (w := limits.get(key))), key=lambda w: w.get("usedPercent") or 0, default=None)
        if window is None:
            return
        percent, credits = window.get("usedPercent") or 0, limits.get("credits") or {}
        billed = percent >= FULL and bool(credits.get("hasCredits") or credits.get("unlimited"))
        if billed:
            self._failure = BILLED
        if percent >= NEARLY:
            minutes = window.get("windowDurationMins")
            told = {"status": "rejected" if billed or percent >= 100 else "allowed_warning", "type": WINDOWS.get(minutes, f"{minutes} min"),
                    "utilization": percent / 100, "resets_at": window.get("resetsAt")}
            if told != self._limit_told:
                self._limit_told = told
                self.on_event("limit", told)

    def _interrupt(self) -> None:
        if not self._interrupted:
            self._interrupted = True
            self._post("turn/interrupt", {"threadId": self._thread, "turnId": self._turn_id})

    # ---------------------------------------------------------------- the process

    def _start(self) -> None:
        self._scratch = Path(tempfile.mkdtemp(prefix="tamirhane-codex-"))
        folder, state = self._scratch / "work", self._scratch / "state"
        folder.mkdir()  # empty: there is nothing here for Codex to find
        state.mkdir()
        prepare_home(self.runner.home)
        try:
            self._process = subprocess.Popen([*self.runner.program, "app-server", "--forced-login-method", "chatgpt"], cwd=folder,
                                             env=environment(self.runner.env, self.runner.home, state), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        except OSError as exc:
            raise _Over(f"cannot run Codex ({self.runner.program[0]}): {exc.strerror or exc}") from None
        for name, target, stream in (("hears", self._listen, self._process.stdout), ("overhears", self._overhear, self._process.stderr)):
            threading.Thread(target=target, args=(stream,), name=f"codex-{self.role.id}-{name}", daemon=True).start()
        self._heard = time.monotonic()
        self._ask("initialize", {"clientInfo": {"name": "tamirhane", "title": "Tamirhane", "version": "0.1.0"}, "capabilities": {"experimentalApi": True}})
        self._send({"method": "initialized"})
        tools = [{"type": "function", "name": spec.name, "description": spec.description, "inputSchema": spec.parameters} for spec in self.toolbox.specs()]
        begun = self._ask("thread/start", {"model": self.runner.model, "baseInstructions": self.role.system_prompt, "developerInstructions": "",
                                           "dynamicTools": tools, "isolatedDynamicTools": True, "environments": [], "ephemeral": True})
        if begun.get("isolatedDynamicTools") is not True:
            raise _Over("this Codex does not offer a conversation with only the role's own tools, so nothing was put to the model")
        self._thread = begun["thread"]["id"]
        try:
            self._watch(self._ask("account/rateLimits/read", {})["rateLimits"])
        except _Refused:
            pass  # no account to speak of: the first turn will say what is wrong
        if self._failure:
            raise _Over(self._failure)

    def _listen(self, stream) -> None:
        for line in stream:
            with suppress(ValueError):
                if isinstance(note := json.loads(line), dict):
                    self._inbox.put(note)
        self._inbox.put(None)

    def _overhear(self, stream) -> None:
        for line in stream:
            text = _COLOUR.sub("", line.decode("utf-8", "replace")).strip()
            if text and "bubblewrap" not in text:  # it misses the sandbox of its own shell, which is not used here
                self._last_words.append(text[:500])

    def _next(self) -> dict:
        patience = min(STOPPING, self.runner.idle_limit) if self._interrupted else self.runner.idle_limit
        try:
            note = self._inbox.get(timeout=max(0.0, self._heard + patience - time.monotonic()))
        except queue.Empty:
            raise _Over(f"Codex said nothing for {patience:.0f} seconds; the session was stopped", "silent") from None
        if note is None:
            raise _Over(self._died())
        if not (note.get("method") == "error" and (note.get("params") or {}).get("willRetry")):  # it can go on trying for ever
            self._heard = time.monotonic()
        return note

    def _died(self) -> str:
        with suppress(subprocess.TimeoutExpired):
            self._process.wait(timeout=5)
        time.sleep(0.05)  # its last words are read by another thread
        return f"Codex ended unexpectedly (exit code {self._process.returncode}): {' / '.join(self._last_words) or 'it said nothing'}"

    def _send(self, message: dict) -> None:
        try:
            self._process.stdin.write(json.dumps(message, ensure_ascii=False).encode("utf-8", "replace") + b"\n")
            self._process.stdin.flush()
        except (OSError, ValueError):  # ValueError: the pipe was closed
            raise _Over(self._died()) from None

    def _post(self, method: str, params: dict) -> int:
        number = next(self._numbers)
        self._send({"id": number, "method": method, "params": params})
        return number

    def _ask(self, method: str, params: dict) -> dict:
        """A request made before the first turn, and its answer. Nothing else that matters is said at that time."""
        number = self._post(method, params)
        while True:
            note = self._next()
            if note.get("id") == number and "method" not in note:
                if "error" in note:
                    raise _Refused(f"Codex refused {method}: {note['error'].get('message')}")
                return note.get("result") or {}

    def _kill(self) -> None:
        if self._process is not None and self._process.poll() is None:
            self._process.kill()

    def close(self) -> None:
        if self._process is not None:
            with suppress(OSError):
                self._process.stdin.close()  # Codex ends when its input does
            try:
                self._process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self._process.kill()
                self._process.wait()
        if self._scratch is not None:
            shutil.rmtree(self._scratch, ignore_errors=True)
            self._scratch = None


def prepare_home(home: Path) -> None:
    """The folder that holds Tamirhane's own sign-in to Codex, with the settings above. Nobody else on the machine may read it."""
    home.mkdir(parents=True, exist_ok=True)
    home.chmod(0o700)
    path = home / "config.toml"
    if not path.exists() or path.read_text(encoding="utf-8") != CONFIG:
        fresh = home / f".config-{os.getpid()}-{threading.get_ident()}"  # sessions start side by side: none may read half a file
        fresh.write_text(CONFIG, encoding="utf-8")
        fresh.replace(path)


def environment(env: Mapping[str, str], home: Path, state: Path) -> dict[str, str]:
    """What a Codex process gets of `env`: its own home, a folder for its state, the way to the network, and no key."""
    passed = {name: env[name] for name in PASSED if env.get(name)}
    return {**passed, "HOME": str(home), "CODEX_HOME": str(home), "CODEX_SQLITE_HOME": str(state)}


class CodexRunner:
    def __init__(self, model: str, *, program: Sequence[str], home: Path, name: str = "codex", effort: str | None = None,
                 env: Mapping[str, str] | None = None, idle_limit: float = IDLE_LIMIT):
        self.name, self.model, self.effort = name, model, effort
        self.program = list(program)  # the command that starts Codex
        self.home = Path(home)  # its CODEX_HOME: sign-in and settings
        self.env = os.environ if env is None else env
        self.idle_limit = idle_limit  # seconds

    def open(self, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent) -> CodexSession:
        return CodexSession(self, role, toolbox, on_event)
