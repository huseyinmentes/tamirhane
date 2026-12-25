"""A runner without a model: each role plays its steps from a script.

Used by the tests of the orchestrator and by the demo job, where what matters
is the path of a job through the rules and the gate, not what a model thinks.
Every step goes through the same ToolBox as a model's tool call would.

A step is one of:
    {"say": "text"}                           the role says something
    {"tool": "name", "args": {...}}           the role calls a tool (one turn)
    {"stop": "error", "error": "why"}         the turn ends the way a failing model ends it
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from tamirhane.llm.base import OnEvent, SessionResult, Usage, handed_in
from tamirhane.roles import RoleSpec
from tamirhane.tools import ToolBox


class ScriptedSession:
    def __init__(self, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent, steps: list[dict]):
        self.role, self.toolbox, self.on_event, self.steps = role, toolbox, on_event, steps

    def send(self, message: str) -> SessionResult:
        self.on_event("prompt", {"text": message})
        self.toolbox.begin()
        usage, text = Usage(), ""
        while self.steps:
            step = self.steps[0]
            if "tool" in step and usage.requests >= self.role.max_turns:
                return SessionResult("max_turns", None, text, usage)
            self.steps.pop(0)
            if "say" in step:
                text = step["say"]
                self.on_event("message", {"text": text})
            elif "stop" in step:
                return SessionResult(step["stop"], None, text, usage, step.get("error", ""))
            else:
                usage.requests += 1
                self.toolbox.next_turn()
                self.toolbox.call(step["tool"], step.get("args", {}))
                if stop := handed_in(self.role, self.toolbox):
                    return SessionResult(stop, self.toolbox.submission, text, usage)
        return SessionResult("no_tool", None, text, usage)

    def close(self) -> None:
        pass


class ScriptedRunner:
    def __init__(self, script: Mapping[str, Sequence[dict]], *, name: str = "scripted", model: str = "script"):
        self.name, self.model = name, model
        # role id -> the steps of that role, shared by all its sessions in the order they are opened
        self.script = {role_id: list(steps) for role_id, steps in script.items()}

    def open(self, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent) -> ScriptedSession:
        return ScriptedSession(role, toolbox, on_event, self.script.setdefault(role.id, []))
