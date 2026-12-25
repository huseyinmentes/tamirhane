"""The tools an agent can call, the same for every model runner.

A tool is a name, a description and a JSON schema (what the model sees) plus a
method of Workspace (what happens). ToolBox.call is the only way in: it checks
the arguments, asks the rules (policy.py), runs the tool and records all three
steps. It always answers with text and never raises, because its caller is a
model that should read the problem and try something else.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from dataclasses import dataclass

from tamirhane.envs import EnvError
from tamirhane.policy import Decision
from tamirhane.sandbox import SandboxError
from tamirhane.workspace import Workspace, WorkspaceError, clip

LOGGED_CHARS = 4_000  # most text kept per argument or result in the event log
RESULT_CHARS = 80_000  # most text one tool call returns to the model
REPEATS = 3  # the same call this many times in a row is not run again: a model that loops burns its turns for nothing
TURNS_LEFT = (10, 5, 2, 1)  # a role hears that its turns run out when this many are left; without it many a role never hands in
LAST_CALL_TURNS = 3  # once its turns are over a role is asked to end its part, and has this many answers for that


@dataclass(frozen=True)
class ToolSpec:
    name: str
    description: str
    parameters: dict  # JSON schema of the arguments
    writes: bool = False  # changes files in the workspace
    terminal: bool = False  # hands in the role's work


def _schema(properties: dict, required: tuple[str, ...] = ()) -> dict:
    return {"type": "object", "properties": properties, "required": list(required)}


_PATH = {"type": "string", "description": "Path relative to the repository root, for example src/module/file.py"}

_SPECS = (
    ToolSpec("list_files", "List files and directories under a directory of the repository, as an indented tree.", _schema({
        "path": {"type": "string", "description": "Directory to list, relative to the repository root. Default: the root."},
        "depth": {"type": "integer", "description": "How many levels to show. Default 2."},
    })),
    ToolSpec("read_file", "Read a text file of the repository with line numbers. Long files come in pieces: use start and lines.", _schema({
        "path": _PATH,
        "start": {"type": "integer", "description": "First line to return, counted from 1. Default 1."},
        "lines": {"type": "integer", "description": "How many lines to return. Default 400."},
    }, ("path",))),
    ToolSpec("search", "Search the repository's text files with a regular expression, line by line. Returns path:line: text.", _schema({
        "pattern": {"type": "string", "description": "Python regular expression, matched against each line."},
        "path": {"type": "string", "description": "File or directory to search in. Default: the whole repository."},
    }, ("pattern",))),
    ToolSpec("write_file", "Create a file or replace its whole content. For a small change to an existing file prefer replace_in_file.", _schema({
        "path": _PATH,
        "content": {"type": "string", "description": "The complete new content of the file."},
    }, ("path", "content")), writes=True),
    ToolSpec("replace_in_file", "Replace one piece of text in a file. The old text must occur exactly once, so include enough surrounding lines.", _schema({
        "path": _PATH,
        "old": {"type": "string", "description": "Exact text to replace, including indentation and line breaks."},
        "new": {"type": "string", "description": "Text to put in its place."},
    }, ("path", "old", "new")), writes=True),
    ToolSpec("delete_file", "Delete a file that was added in this job, such as a scratch file or a test you no longer want. "
             "Files that belong to the repository cannot be deleted.", _schema({"path": _PATH}, ("path",)), writes=True),
    ToolSpec("run_tests", "Run the repository's tests in the sandbox on the current files and get the failures with their messages. "
             "Give test files to run only those, or nothing to run the whole suite.", _schema({
                 "files": {"type": "array", "items": {"type": "string"}, "description": "Test files to run, relative to the repository root. Leave out to run everything."},
             })),
    ToolSpec("run_command", "Run a shell command in the sandbox (no network) at the repository root, on a copy of the current files. "
             "Use it to try the code out. What the command changes in the repository is not kept, except for the files that you name in keep; "
             "otherwise files change only with write_file, replace_in_file and delete_file. What it leaves in /tmp is there for your next command.", _schema({
                 "command": {"type": "string", "description": "Shell command line, run with sh -c."},
                 "timeout_s": {"type": "integer", "description": "Seconds before the command is stopped. Default 120, at most 300."},
                 "keep": {"type": "array", "items": {"type": "string"}, "description": "Files that this command writes and that are to stay in the "
                          "repository, relative to its root. Use it for content that a program has to write exactly, such as stored expected output "
                          "or special characters. They must be files you may write, and they stay only if the command ends with exit code 0."},
             }, ("command",))),
    ToolSpec("submit_plan", "Hand in your plan. This ends your part of the job.", _schema({
        "plan": {"type": "string", "description": "The plan for your teammates, in plain text."},
    }, ("plan",)), terminal=True),
    ToolSpec("submit_test", "Hand in the test you wrote. This ends your turn; a gate then checks that the test fails on the unfixed code.", _schema({
        "explanation": {"type": "string", "description": "What the test checks and how it failed when you ran it."},
    }, ("explanation",)), terminal=True),
    ToolSpec("submit_fix", "Say that the bug is fixed and hand in your change. This ends your turn; the change is then checked.", _schema({
        "summary": {"type": "string", "description": "What was wrong and what you changed."},
    }, ("summary",)), terminal=True),
    ToolSpec("submit_review", "Give your verdict on the change. This ends the review.", _schema({
        "verdict": {"type": "string", "enum": ["approve", "request_changes"], "description": "approve, or request_changes."},
        "reasons": {"type": "string", "description": "Why. For request_changes: concrete problems the author can check, such as an input and the wrong result it gives."},
    }, ("verdict", "reasons")), terminal=True),
    ToolSpec("dispute_test", "Object to a test that was written for this bug. Say which test expects something wrong and what the bug report "
             "or the documented behaviour says instead. The test author, who does not see your change, looks again and you are told "
             "the outcome. This ends your turn. You have one objection per job.", _schema({
                 "reason": {"type": "string", "description": "The test, what it expects, and why that is wrong."},
             }, ("reason",)), terminal=True),
    ToolSpec("give_up", "Say that you cannot do this job and stop. An honest give_up is better than handing in work you do not believe in.", _schema({
        "reason": {"type": "string", "description": "What stopped you."},
    }, ("reason",)), terminal=True),
)
TOOLS: dict[str, ToolSpec] = {spec.name: spec for spec in _SPECS}


def _check_arguments(spec: ToolSpec, args: object) -> dict:
    """The arguments with lenient number handling, or WorkspaceError saying what is wrong with them."""
    if not isinstance(args, dict):
        raise WorkspaceError("arguments must be an object")
    properties = spec.parameters["properties"]
    for name in spec.parameters["required"]:
        if name not in args or args[name] is None:
            raise WorkspaceError(f"missing argument: {name}")
    cleaned = {}
    for name, value in args.items():
        if name not in properties or value is None:
            continue  # models add stray arguments; ignoring them is kinder than failing
        kind = properties[name]["type"]
        if kind == "string" and not isinstance(value, str):
            raise WorkspaceError(f"{name} must be a string")
        if kind == "integer":
            try:
                if isinstance(value, bool) or float(value) != int(float(value)):
                    raise ValueError
                value = int(float(value))
            except (TypeError, ValueError):
                raise WorkspaceError(f"{name} must be an integer") from None
        if kind == "array" and not (isinstance(value, list) and all(isinstance(item, str) for item in value)):
            raise WorkspaceError(f"{name} must be a list of strings")
        if "enum" in properties[name] and value not in properties[name]["enum"]:
            raise WorkspaceError(f"{name} must be one of: {', '.join(properties[name]['enum'])}")
        cleaned[name] = value
    return cleaned


_USES_TMP = re.compile(r"/tmp\b|~|\bHOME\b|\bmktemp\b")  # /tmp is the home folder of the sandbox


def _key(name: str, args: object) -> str:
    return name + json.dumps(args, sort_keys=True, default=str)


def _for_log(value: object) -> object:
    if isinstance(value, str):
        return clip(value, LOGGED_CHARS)
    if isinstance(value, dict):
        return {str(k): _for_log(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_for_log(v) for v in value[:50]]
    return value


BROKEN = ("the sandbox could not do its work. That is a fault of this installation and not a fault of your work, "
          "and you cannot repair it from here. Nothing more is run in this job; end your turn.")


class ToolBox:
    """One role's tools on one workspace."""

    def __init__(self, workspace: Workspace, policy, log: Callable[[str, dict], None]):
        self.workspace = workspace
        self.policy = policy
        self.log = log
        self.submission: dict | None = None  # the terminal tool the role called, with its arguments
        self.fault: str | None = None  # set when the sandbox itself failed under a call: the job stops, the run is no result
        self.closing = False  # the role's turns are over and it is asked once more: only the tools that end its part still run
        self.turns = 0  # answers of the model since the role's last message
        self._told = 0  # the turn in which the role last heard how many are left
        self._last_call: tuple[str, int] = ("", 0)  # the latest call and how many times in a row it has come
        self._answered: set[str] = set()  # calls that were answered since a file last changed

    def specs(self) -> list[ToolSpec]:
        return [TOOLS[name] for name in self.policy.role.tools]

    @property
    def limit(self) -> int:
        """How many turns the role has for the message it is working on."""
        return LAST_CALL_TURNS if self.closing else self.policy.role.max_turns

    def ruling(self, name: str, args: object) -> Decision:
        """What the rules say to a call."""
        if self.closing and name in self.policy.role.tools and not TOOLS[name].terminal:
            ends = [tool for tool in self.policy.role.tools if TOOLS[tool].terminal]
            return Decision(False, f"your turns are used up; the only tools that still work are {', '.join(ends)}")
        return self.policy.check(name, args if isinstance(args, dict) else {})

    def begin(self) -> None:
        """The role gets a message: nothing is handed in yet and its turns start again."""
        self.submission = None
        self.turns = self._told = 0

    def next_turn(self) -> None:
        """The model answered. The calls in one answer are one turn."""
        self.turns += 1

    def call(self, name: str, args: object) -> str:
        return self.run(name, args)[1]

    def run(self, name: str, args: object) -> tuple[bool, str]:
        """`call`, and whether the tool did what it was asked (False: refused by the rules, or the tool's own error)."""
        self.log("tool_call", {"tool": name, "args": _for_log(args)})
        ok, text = self._call(name, args)
        text = clip(text, RESULT_CHARS)
        if self.submission is None:
            text += self._seen_before(name, args, ok) + self._turns_left()
        self.log("tool_result", {"tool": name, "ok": ok, "text": clip(text, LOGGED_CHARS)})
        return ok, text

    def _seen_before(self, name: str, args: object, ok: bool) -> str:
        """A remark on an answer the role already had: weak models go round in circles without noticing."""
        if not ok:
            return ""
        if TOOLS[name].writes or name == "run_command" and args.get("keep"):
            self._answered.clear()
            return ""
        if name == "run_command" and _USES_TMP.search(str(args.get("command"))):
            return ""  # another command may have left something new there
        key = _key(name, args)
        if key not in self._answered:
            self._answered.add(key)
            return ""
        return ("[You made this exact call before and no file has changed since, so it tells you nothing new. "
                "Take the next step: change a file, try something else, or hand in your work.]\n")

    def _turns_left(self) -> str:
        left = self.limit - self.turns
        if not self.turns or left not in TURNS_LEFT or self._told == self.turns:
            return ""
        self._told = self.turns
        submit = self.policy.role.submit
        if left == 1:
            return f"[Your next answer is your last turn. Call {submit} if your work is done, or give_up and say what stopped you.]\n"
        return (f"[You have {left} turns left. When your work is done call {submit}; "
                "if you cannot finish it, call give_up and say what stopped you.]\n")

    def _in_a_loop(self, name: str, args: object) -> str | None:
        """Why this call is not run, when the same call keeps coming and nothing happened in between."""
        key = _key(name, args)
        self._last_call = (key, self._last_call[1] + 1 if key == self._last_call[0] else 1)
        if self._last_call[1] < REPEATS:
            return None
        return (f"you have made this exact call {self._last_call[1]} times in a row and nothing changed in between, so the answer would "
                "be the same as before. Do something different: read or change the code, run another command, or hand in your work.")

    def _call(self, name: str, args: object) -> tuple[bool, str]:
        spec = TOOLS.get(name)
        if spec is None:
            return False, f"error: unknown tool {name!r}; the tools are: {', '.join(self.policy.role.tools)}"
        decision = self.ruling(name, args)
        if decision.allowed and not spec.terminal and (stuck := self._in_a_loop(name, args)):
            decision = Decision(False, stuck)
        if decision.allowed and not spec.terminal and self.fault:
            decision = Decision(False, BROKEN)
        self.log("hook", {"tool": name, "allowed": decision.allowed, "reason": decision.reason})
        if not decision.allowed:
            return False, f"denied: {decision.reason}"
        try:
            cleaned = _check_arguments(spec, args)
            if spec.terminal:
                self.submission = {"tool": name, "args": cleaned}
                return True, "received; your turn ends here"
            return True, getattr(self.workspace, name)(**cleaned)
        except WorkspaceError as exc:
            return False, f"error: {exc}"
        except (SandboxError, EnvError) as exc:  # Docker or the prepared environment failed: no model can work around that
            self.fault = f"{type(exc).__name__}: {exc}"
            return False, f"error: {BROKEN}"
        except Exception as exc:  # a tool must never take the job down with it
            return False, f"error: the tool failed ({type(exc).__name__}: {exc})"
