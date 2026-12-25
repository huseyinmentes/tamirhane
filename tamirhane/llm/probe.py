"""A one-minute check that a model can do what every role needs: call a tool, read the result, hand in.

The check cannot be passed by guessing: the code the model must hand in exists
only in the result of the tool call.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field

from tamirhane.llm.base import Usage
from tamirhane.roles import RoleSpec
from tamirhane.tools import ToolSpec

PROBE_WORD = "tamirhane"

_TEXT = {"type": "string"}
_SPECS = [
    ToolSpec("lookup_code", "Look up the code that belongs to a word.",
             {"type": "object", "properties": {"word": {**_TEXT, "description": "The word to look up."}}, "required": ["word"]}),
    ToolSpec("submit_answer", "Hand in the code you found. This ends the check.",
             {"type": "object", "properties": {"answer": {**_TEXT, "description": "The code."}}, "required": ["answer"]}, terminal=True),
    ToolSpec("give_up", "Say that you cannot do this and stop.",
             {"type": "object", "properties": {"reason": {**_TEXT, "description": "What stopped you."}}, "required": ["reason"]}, terminal=True),
]
PROBE_ROLE = RoleSpec(
    id="probe", title="probe", tools=tuple(spec.name for spec in _SPECS), writes="none", submit="submit_answer", max_turns=6,
    system_prompt="You are checking a tool connection. Use the tools you are given; never guess a code. "
                  "When you have the code, call submit_answer.")


@dataclass
class ProbeResult:
    ok: bool
    stop: str
    answer: str
    seconds: float
    usage: Usage
    error: str = ""
    events: list[tuple[str, dict]] = field(default_factory=list)


class _ProbeBox:
    """The part of a ToolBox that a session uses, with two harmless tools."""

    def __init__(self, code: str, log):
        self.code, self.log = code, log
        self.submission: dict | None = None
        self.fault: str | None = None

    def specs(self) -> list[ToolSpec]:
        return list(_SPECS)

    def call(self, name: str, args: object) -> str:
        self.log("tool_call", {"tool": name, "args": args})
        args = args if isinstance(args, dict) else {}
        if name == "lookup_code":
            text = f"The code for {args.get('word', '')!r} is {self.code}."
        elif name in ("submit_answer", "give_up"):
            self.submission = {"tool": name, "args": args}
            text = "received"
        else:
            text = f"error: unknown tool {name!r}"
        self.log("tool_result", {"tool": name, "ok": not text.startswith("error"), "text": text})
        return text


def probe(runner, *, code: str | None = None) -> ProbeResult:
    code = code or secrets.token_hex(4).upper()
    events: list[tuple[str, dict]] = []

    def log(kind: str, data: dict) -> None:
        events.append((kind, data))

    box = _ProbeBox(code, log)
    started = time.monotonic()
    session = runner.open(PROBE_ROLE, box, log)
    try:
        result = session.send(f'Call lookup_code with the word "{PROBE_WORD}". Then call submit_answer with the code it returns.')
    finally:
        session.close()
    answer = str((result.submission or {}).get("args", {}).get("answer", "")) if result.stop == "submitted" else ""
    ok = result.stop == "submitted" and code in answer
    if ok:
        error = ""
    elif result.stop == "error":
        error = result.error
    elif result.stop == "submitted":
        error = f"the code did not come back: the tool returned {code}, the model handed in {answer!r}"
    else:
        error = f"the model stopped without handing in ({result.stop})" + (f": {result.text[:300]}" if result.text else "")
    return ProbeResult(ok, result.stop, answer, round(time.monotonic() - started, 2), result.usage, error, events)
