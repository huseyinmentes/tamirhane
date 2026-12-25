"""What every model runner offers: a session per role that works until the role hands in.

A runner opens one Session for one role on one ToolBox. `send` gives the role a
message and lets the model work with the tools until it calls a terminal tool
(its submit tool or give_up) or stops for another reason. Later `send` calls go
on in the same conversation, which is how a role gets its work back.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Protocol

from tamirhane.roles import RoleSpec
from tamirhane.tools import ToolBox

STOPS = ("submitted", "gave_up", "disputed", "max_turns", "no_tool", "error", "fault")
HANDED_IN = "not run: you had already handed in your work in this turn"  # the answer to a call that comes after the hand-in
# How long a program that runs the model for us may say nothing while none of our tools is running. A model that thinks hard
# can be quiet for minutes; a process that hangs is quiet for ever, and a job (and a whole measurement behind it) must not
# hang with it.
IDLE_LIMIT = 900.0

OnEvent = Callable[[str, dict], None]


@dataclass
class Usage:
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = None  # None: the runner does not know a price
    requests: int = 0

    def add(self, other: Usage) -> None:
        self.input_tokens += other.input_tokens
        self.output_tokens += other.output_tokens
        self.requests += other.requests
        if other.cost_usd is not None:
            self.cost_usd = (self.cost_usd or 0.0) + other.cost_usd


@dataclass
class SessionResult:
    stop: str  # one of STOPS
    submission: dict | None  # {"tool": name, "args": {...}} of the terminal tool the role called
    text: str  # the last thing the model said in words
    usage: Usage = field(default_factory=Usage)  # of this `send` only
    error: str = ""


class Session(Protocol):
    def send(self, message: str) -> SessionResult: ...

    def close(self) -> None: ...


class Runner(Protocol):
    name: str
    model: str

    def open(self, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent) -> Session: ...


def handed_in(role: RoleSpec, toolbox: ToolBox) -> str | None:
    """Why the role's turn is over, once it is: "submitted", "disputed" or "gave_up" after a terminal tool,
    "fault" when the sandbox failed under one of its calls. None while the role may go on."""
    if toolbox.fault:
        return "fault"
    if toolbox.submission is None:
        return None
    tool = toolbox.submission["tool"]
    return "submitted" if tool == role.submit else "disputed" if tool == "dispute_test" else "gave_up"


def reminder(role: RoleSpec, closing: bool = False) -> str:
    if closing:  # its turns are over: there is nothing left to work with
        return f"You answered without calling a tool. Call {role.submit} or give_up now; nothing else counts any more."
    return (f"You answered without calling a tool. Keep working with the tools. When your part is done call {role.submit}; "
            "if you cannot do it, call give_up and say why.")
