"""A one-minute check that a model can do what every role needs: call a tool, read the result, hand in.

The check cannot be passed by guessing: the code the model must hand in exists
only in the result of the tool call. It is asked twice in one conversation,
because that is how the coder works: the gate sends its work back and it goes
on where it was. A runner that counts the turns of the whole conversation
against the allowance of one message, or cannot take a second message at all,
fails here in a minute instead of ending real jobs as stuck.
"""

from __future__ import annotations

import secrets
import time
from dataclasses import dataclass, field

from tamirhane.llm.base import Usage
from tamirhane.policy import Decision
from tamirhane.roles import RoleSpec
from tamirhane.tools import ToolSpec

PROBE_WORDS = ("tamirhane", "kanit")  # one word for each message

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
    # One message needs three turns at most (look up, hand in, a closing word): four is enough for one and too few for two.
    id="probe", title="probe", tools=tuple(spec.name for spec in _SPECS), writes="none", submit="submit_answer", max_turns=4,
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
    """Everything of a ToolBox that a runner's session uses, with two harmless tools."""

    closing, turns, limit = False, 0, PROBE_ROLE.max_turns  # there is no last call here

    def __init__(self, codes: dict[str, str], log):
        self.codes, self.log = codes, log  # word -> its code
        self.submission: dict | None = None
        self.fault: str | None = None

    def specs(self) -> list[ToolSpec]:
        return list(_SPECS)

    def ruling(self, name: str, args: object) -> Decision:
        """The check's tools change nothing, so nothing is refused. A runner still asks before every call."""
        return Decision(True)

    def begin(self) -> None:
        self.submission = None

    def next_turn(self) -> None:
        pass

    def call(self, name: str, args: object) -> str:
        return self.run(name, args)[1]

    def run(self, name: str, args: object) -> tuple[bool, str]:
        self.log("tool_call", {"tool": name, "args": args})
        args = args if isinstance(args, dict) else {}
        if name == "lookup_code":
            word = str(args.get("word", ""))
            text = f"The code for {word!r} is {self.codes[word]}." if word in self.codes else f"error: there is no code for {word!r}"
        elif name in ("submit_answer", "give_up"):
            self.submission = {"tool": name, "args": args}
            text = "received"
        else:
            text = f"error: unknown tool {name!r}"
        ok = not text.startswith("error")
        self.log("tool_result", {"tool": name, "ok": ok, "text": text})
        return ok, text


def probe(runner, *, codes: tuple[str, str] | None = None) -> ProbeResult:
    codes = codes or (secrets.token_hex(4).upper(), secrets.token_hex(4).upper())
    events: list[tuple[str, dict]] = []

    def log(kind: str, data: dict) -> None:
        events.append((kind, data))

    box = _ProbeBox(dict(zip(PROBE_WORDS, codes, strict=True)), log)
    started, usage = time.monotonic(), Usage()
    session = runner.open(PROBE_ROLE, box, log)
    try:
        for number, (word, code) in enumerate(zip(PROBE_WORDS, codes, strict=True), 1):
            ask = f'Call lookup_code with the word "{word}". Then call submit_answer with the code it returns.'
            result = session.send(ask if number == 1 else f"Once more, in this same conversation. {ask}")
            usage.add(result.usage)
            answer = str((result.submission or {}).get("args", {}).get("answer", "")) if result.stop == "submitted" else ""
            if result.stop == "submitted" and code in answer:
                error = ""
            elif result.stop == "error":
                error = result.error
            elif result.stop == "submitted":
                error = f"the code did not come back: the tool returned {code}, the model handed in {answer!r}"
            else:
                error = f"the model stopped without handing in ({result.stop})" + (f": {result.text[:300]}" if result.text else "")
            if error:
                if number > 1:
                    error = f"the first message worked, the second message of the same conversation did not: {error}"
                break
    finally:
        session.close()
    return ProbeResult(not error, result.stop, answer, round(time.monotonic() - started, 2), usage, error, events)
