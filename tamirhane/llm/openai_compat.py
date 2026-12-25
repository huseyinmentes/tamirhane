"""Runner for any endpoint that speaks the OpenAI chat/completions protocol with tools.

That covers Gemini's compatibility endpoint, local servers such as Ollama and
most gateways, which is what keeps Tamirhane from being tied to one model.
The loop is plain: send the conversation, run the tool calls the model asks
for through the ToolBox, send the results, until the role hands in.
"""

from __future__ import annotations

import json
import re
import threading
import time
from collections.abc import Callable

import httpx

from tamirhane.llm.base import OnEvent, SessionResult, Usage, handed_in, reminder
from tamirhane.roles import RoleSpec
from tamirhane.tools import ToolBox

_RETRY_HINT = re.compile(r"retry in ([0-9]+(?:\.[0-9]+)?)\s*s", re.IGNORECASE)
_BODY_CHARS = 500  # most of an error body kept in messages and events


def _text(content: object) -> str:
    """The words of an assistant message, whether the endpoint sends a string or a list of parts."""
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(part.get("text", "") for part in content if isinstance(part, dict))
    return ""


class OpenAICompatRunner:
    def __init__(self, *, base_url: str, model: str, api_key: str = "", name: str = "openai", transport: httpx.BaseTransport | None = None,
                 sleep: Callable[[float], None] = time.sleep, clock: Callable[[], float] = time.monotonic, max_retries: int = 6,
                 max_wait_s: float = 120.0, request_timeout_s: float = 180.0, min_interval_s: float = 0.0,
                 extra_body: dict | None = None, price_per_mtok: tuple[float, float] | None = None):
        self.name, self.model = name, model
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.sleep, self.clock = sleep, clock
        self.max_retries, self.max_wait_s, self.min_interval_s = max_retries, max_wait_s, min_interval_s
        self.extra_body = dict(extra_body or {})
        self.price_per_mtok = price_per_mtok
        headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}
        self.client = httpx.Client(transport=transport, timeout=request_timeout_s, headers=headers)
        self._pace_lock = threading.Lock()
        self._last_request: float | None = None

    def open(self, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent) -> OpenAICompatSession:
        return OpenAICompatSession(self, role, toolbox, on_event)

    # ------------------------------------------------------------ one request, with patience

    def _pace(self) -> None:
        """Keeps requests of all sessions min_interval_s apart: rate limits count per key, not per conversation."""
        with self._pace_lock:
            if self._last_request is not None and (wait := self.min_interval_s - (self.clock() - self._last_request)) > 0:
                self.sleep(wait)
            self._last_request = self.clock()

    def complete(self, body: dict, on_event: OnEvent) -> tuple[dict | None, str]:
        """The assistant message and usage of one completion, or (None, why) when the endpoint cannot be used."""
        backoff, failures = 2.0, 0
        while True:
            self._pace()
            status, text, hint = 0, "", None
            try:
                response = self.client.post(self.url, json=body)
            except httpx.TransportError as exc:  # no connection, reset, timeout
                text = f"{type(exc).__name__}: {exc}"
            else:
                status, text = response.status_code, response.text
                if status == 200:
                    data = _completion(response)
                    if data is not None:
                        return data, ""
                    text = "the answer is not a chat completion: " + text
                elif status == 429 and "PerDay" in text:
                    on_event("error", {"status": status, "text": text[:_BODY_CHARS]})
                    return None, f"the daily quota of this endpoint is used up (429): {text[:_BODY_CHARS]}"
                elif status not in (408, 409, 429) and status < 500:
                    on_event("error", {"status": status, "text": text[:_BODY_CHARS]})
                    return None, f"the endpoint refused the request ({status}): {text[:_BODY_CHARS]}"
                else:
                    hint = _retry_hint(response)
            if failures >= self.max_retries:
                on_event("error", {"status": status, "text": text[:_BODY_CHARS]})
                return None, f"the endpoint kept failing ({status}): {text[:_BODY_CHARS]}"
            failures += 1
            if hint is None:
                hint, backoff = backoff, backoff * 2
            wait = min(hint, self.max_wait_s)
            on_event("retry", {"status": status, "wait_s": wait, "text": text[:200]})
            self.sleep(wait)

    def usage_of(self, data: dict) -> Usage:
        counts = data.get("usage") or {}
        usage = Usage(input_tokens=int(counts.get("prompt_tokens") or 0), output_tokens=int(counts.get("completion_tokens") or 0), requests=1)
        if self.price_per_mtok is not None:
            usage.cost_usd = (usage.input_tokens * self.price_per_mtok[0] + usage.output_tokens * self.price_per_mtok[1]) / 1_000_000
        return usage


def _completion(response: httpx.Response) -> dict | None:
    try:
        data = response.json()
        return data if isinstance(data["choices"][0]["message"], dict) else None
    except (ValueError, KeyError, IndexError, TypeError):
        return None


def _retry_hint(response: httpx.Response) -> float | None:
    """How long the server asks us to wait, from the Retry-After header or the words of the error."""
    try:
        return float(response.headers["retry-after"])
    except (KeyError, ValueError):
        found = _RETRY_HINT.search(response.text)
        return float(found.group(1)) if found else None


class OpenAICompatSession:
    def __init__(self, runner: OpenAICompatRunner, role: RoleSpec, toolbox: ToolBox, on_event: OnEvent):
        self.runner, self.role, self.toolbox, self.on_event = runner, role, toolbox, on_event
        self.messages: list[dict] = [{"role": "system", "content": role.system_prompt}]
        self.tools = [{"type": "function", "function": {"name": spec.name, "description": spec.description, "parameters": spec.parameters}}
                      for spec in toolbox.specs()]

    def send(self, message: str) -> SessionResult:
        self.on_event("prompt", {"text": message})
        self.toolbox.begin()
        self.messages.append({"role": "user", "content": message})
        usage, text, reminded = Usage(), "", False
        for _ in range(self.toolbox.limit):
            body = {"model": self.runner.model, "messages": self.messages, "tools": self.tools, "tool_choice": "auto", **self.runner.extra_body}
            data, error = self.runner.complete(body, self.on_event)
            if data is None:
                return SessionResult("error", None, text, usage, error)
            turn = self.runner.usage_of(data)
            usage.add(turn)
            self.on_event("usage", {k: v for k, v in vars(turn).items() if v is not None})
            self.toolbox.next_turn()
            answer = data["choices"][0]["message"]
            self.messages.append(answer)  # exactly as it came: some endpoints sign their tool calls and check the signature
            if said := _text(answer.get("content")):
                text = said
                self.on_event("message", {"text": said})
            calls = answer.get("tool_calls") or []
            if not calls:
                if reminded:
                    return SessionResult("no_tool", None, text, usage)
                reminded = True
                self.messages.append({"role": "user", "content": reminder(self.role, self.toolbox.closing)})
                continue
            for call in calls:
                self.messages.append({"role": "tool", "tool_call_id": call.get("id", ""), "content": self._run(call)})
            if stop := handed_in(self.role, self.toolbox):
                return SessionResult(stop, self.toolbox.submission, text, usage)
        return SessionResult("max_turns", None, text, usage)

    def _run(self, call: dict) -> str:
        if self.toolbox.submission is not None:
            return "not run: you had already handed in your work in this turn"
        function = call.get("function") or {}
        name, raw = str(function.get("name", "")), function.get("arguments")
        try:
            args = raw if isinstance(raw, dict) else json.loads(raw or "{}")
        except (TypeError, ValueError) as exc:
            text = f"error: the arguments of {name} are not valid JSON ({exc}). Send one JSON object."
            self.on_event("tool_result", {"tool": name, "ok": False, "text": text})
            return text
        return self.toolbox.call(name, args)

    def close(self) -> None:
        pass
