import dataclasses
import json

import httpx
import pytest

from tamirhane.llm.openai_compat import OpenAICompatRunner
from tamirhane.roles import ROLES
from tamirhane.tools import LAST_CALL_TURNS
from tests.test_tools import box


def call(call_id, name, args, **extra):
    arguments = args if isinstance(args, str) else json.dumps(args)
    return {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}, **extra}


def reply(content=None, tool_calls=None, usage=(100, 10), finish="stop"):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = tool_calls
    body = {"choices": [{"index": 0, "message": message, "finish_reason": "tool_calls" if tool_calls else finish}]}
    if usage:
        body["usage"] = {"prompt_tokens": usage[0], "completion_tokens": usage[1], "total_tokens": sum(usage)}
    return httpx.Response(200, json=body)


class Endpoint:
    """A scripted chat/completions endpoint that remembers what it was asked."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests: list[httpx.Request] = []
        self.bodies: list[dict] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        self.bodies.append(json.loads(request.content))
        answer = self.answers.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer


class Kit:
    def __init__(self, ws):
        self.ws = ws
        self.log: list[tuple[str, dict]] = []
        self.sleeps: list[float] = []
        self.now = 1000.0

    def session(self, endpoint, role_id="planner", role_changes=None, **options):
        role = dataclasses.replace(ROLES[role_id], **(role_changes or {}))
        self.toolbox = box(self.ws, self.log, role_id, **(role_changes or {}))
        self.runner = OpenAICompatRunner(base_url="https://example.test/v1/", model="test-model", api_key="KEY",
                                         transport=httpx.MockTransport(endpoint), sleep=self.sleep, clock=lambda: self.now, **options)
        return self.runner.open(role, self.toolbox, lambda kind, data: self.log.append((kind, data)))

    def sleep(self, seconds):
        self.sleeps.append(seconds)
        self.now += seconds

    def events(self, kind):
        return [data for k, data in self.log if k == kind]


@pytest.fixture
def kit(ws):
    return Kit(ws)


def test_tool_call_goes_to_the_toolbox_and_its_result_back_to_the_model(kit):
    signed = call("c1", "read_file", {"path": "app/settings.txt"}, extra_content={"google": {"thought_signature": "SIG"}})
    endpoint = Endpoint(reply("Let me look.", [signed]), reply(None, [call("c2", "submit_plan", {"plan": "fix the greeting"})]))
    result = kit.session(endpoint).send("Plan the fix.")

    assert (result.stop, result.error) == ("submitted", "")
    assert result.submission == {"tool": "submit_plan", "args": {"plan": "fix the greeting"}}
    assert result.text == "Let me look."
    assert (result.usage.input_tokens, result.usage.output_tokens, result.usage.requests, result.usage.cost_usd) == (200, 20, 2, None)

    first, second = endpoint.bodies
    assert str(endpoint.requests[0].url) == "https://example.test/v1/chat/completions"
    assert endpoint.requests[0].headers["authorization"] == "Bearer KEY"
    assert first["model"] == "test-model"
    assert first["messages"] == [{"role": "system", "content": ROLES["planner"].system_prompt}, {"role": "user", "content": "Plan the fix."}]
    assert [t["function"]["name"] for t in first["tools"]] == list(ROLES["planner"].tools)
    assert first["tools"][0] == {"type": "function", "function": {
        "name": "list_files", "description": kit.toolbox.specs()[0].description, "parameters": kit.toolbox.specs()[0].parameters}}
    # The assistant message goes back exactly as it came (Gemini needs its thought signature), then the tool result.
    assert second["messages"][2] == {"role": "assistant", "content": "Let me look.", "tool_calls": [signed]}
    assert second["messages"][3]["role"] == "tool" and second["messages"][3]["tool_call_id"] == "c1"
    assert "greeting=helo" in second["messages"][3]["content"]
    assert [kind for kind, _ in kit.log] == ["prompt", "usage", "message", "tool_call", "hook", "tool_result",
                                             "usage", "tool_call", "hook", "tool_result"]
    assert kit.events("usage")[0] == {"input_tokens": 100, "output_tokens": 10, "requests": 1}


def test_answer_without_a_tool_gets_one_reminder(kit):
    endpoint = Endpoint(reply("I think the bug is in settings."), reply("As I said."))
    result = kit.session(endpoint).send("Plan the fix.")
    assert (result.stop, result.text, result.submission) == ("no_tool", "As I said.", None)
    assert len(endpoint.bodies) == 2
    reminder = endpoint.bodies[1]["messages"][-1]
    assert reminder["role"] == "user" and "submit_plan" in reminder["content"] and "give_up" in reminder["content"]


def test_reminder_is_enough_when_the_model_then_uses_a_tool(kit):
    endpoint = Endpoint(reply("Thinking."), reply(None, [call("c1", "give_up", {"reason": "cannot find it"})]))
    result = kit.session(endpoint).send("Plan the fix.")
    assert (result.stop, result.submission["args"]) == ("gave_up", {"reason": "cannot find it"})


def test_turn_limit_ends_the_turn(kit):
    endpoint = Endpoint(*[reply(None, [call(f"c{i}", "list_files", {})]) for i in range(5)])
    result = kit.session(endpoint, role_changes={"max_turns": 3}).send("Plan the fix.")
    assert (result.stop, result.usage.requests, len(endpoint.bodies)) == ("max_turns", 3, 3)


def look(n):
    return reply(None, [call(f"c{n}", "read_file", {"path": "app/settings.txt", "lines": n})])


def test_a_last_call_goes_on_in_the_same_conversation(kit):
    endpoint = Endpoint(look(1), look(2), look(3), reply(None, [call("c4", "submit_plan", {"plan": "as far as I got"})]))
    session = kit.session(endpoint, role_changes={"max_turns": 2})
    assert session.send("Plan the fix.").stop == "max_turns"
    kit.toolbox.closing = True
    done = session.send("Hand in now.")
    assert (done.stop, done.submission["args"], done.usage.requests) == ("submitted", {"plan": "as far as I got"}, 2)
    assert [m["content"] for m in endpoint.bodies[-1]["messages"] if m["role"] == "user"] == ["Plan the fix.", "Hand in now."]
    assert "used up" in endpoint.bodies[-1]["messages"][-1]["content"]  # what came of looking once more


def test_a_last_call_without_a_hand_in_ends_after_a_few_turns(kit):
    endpoint = Endpoint(*[look(n) for n in range(1, 9)])
    session = kit.session(endpoint)
    kit.toolbox.closing = True
    done = session.send("Hand in now.")
    assert (done.stop, len(endpoint.bodies)) == ("max_turns", LAST_CALL_TURNS)


def test_a_last_call_answered_in_words_is_reminded_of_what_still_works(kit):
    endpoint = Endpoint(reply("I am nearly there."), reply("Really."))
    session = kit.session(endpoint)
    kit.toolbox.closing = True
    assert session.send("Hand in now.").stop == "no_tool"
    said = endpoint.bodies[1]["messages"][-1]["content"]
    assert "submit_plan" in said and "give_up" in said and "Keep working" not in said


def test_the_model_hears_that_its_turns_are_running_out(kit):
    look = [reply(None, [call(f"c{n}", "read_file", {"path": "app/settings.txt", "lines": n})]) for n in (1, 2, 3, 4)]
    session = kit.session(Endpoint(*look, *look), role_changes={"max_turns": 4})
    for _ in range(2):  # every message starts the count again
        assert session.send("Plan the fix.").stop == "max_turns"
    said = [message["content"] for message in session.messages if message["role"] == "tool"]
    for first, second, third, _ in (said[:4], said[4:]):
        assert "turn" not in first and "2 turns left" in second and "last turn" in third


def test_rate_limit_and_server_errors_are_waited_out(kit):
    endpoint = Endpoint(
        httpx.Response(429, headers={"retry-after": "7"}, json={"error": {"message": "slow down"}}),
        httpx.Response(503, text="overloaded"),
        httpx.ConnectError("connection reset"),
        httpx.Response(429, json={"error": {"message": "Quota exceeded. Please retry in 21.5s."}}),
        reply(None, [call("c1", "submit_plan", {"plan": "p"})]),
    )
    result = kit.session(endpoint).send("Plan the fix.")
    assert result.stop == "submitted" and result.usage.requests == 1
    assert kit.sleeps == [7, 2, 4, 21.5]  # the server's hint when there is one, else 2, 4, 8, ... seconds
    assert [(e["status"], e["wait_s"]) for e in kit.events("retry")] == [(429, 7), (503, 2), (0, 4), (429, 21.5)]


def test_endpoint_that_stays_down_ends_the_turn_with_an_error(kit):
    endpoint = Endpoint(*[httpx.Response(500, text="boom")] * 4)
    result = kit.session(endpoint, max_retries=3).send("Plan the fix.")
    assert (result.stop, result.submission) == ("error", None)
    assert "500" in result.error and "boom" in result.error
    assert kit.sleeps == [2, 4, 8] and len(endpoint.bodies) == 4


def test_waits_are_capped(kit):
    endpoint = Endpoint(httpx.Response(429, headers={"retry-after": "100000"}, text="daily quota"),
                        reply(None, [call("c1", "submit_plan", {"plan": "p"})]))
    assert kit.session(endpoint, max_wait_s=90).send("Plan the fix.").stop == "submitted"
    assert kit.sleeps == [90]


def test_daily_quota_is_not_waited_for(kit):
    body = [{"error": {"code": 429, "status": "RESOURCE_EXHAUSTED", "message": "You exceeded your current quota.", "details": [
        {"violations": [{"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}]}]}}]
    result = kit.session(Endpoint(httpx.Response(429, json=body))).send("Plan the fix.")
    assert result.stop == "error" and "daily quota" in result.error
    assert kit.sleeps == []


def test_request_the_endpoint_refuses_is_not_retried(kit):
    endpoint = Endpoint(httpx.Response(400, json={"error": {"message": "unknown model test-model"}}))
    result = kit.session(endpoint).send("Plan the fix.")
    assert result.stop == "error" and "400" in result.error and "unknown model" in result.error
    assert kit.sleeps == [] and kit.events("error")[0]["status"] == 400


def test_answer_that_is_not_a_chat_completion_is_an_error(kit):
    endpoint = Endpoint(httpx.Response(200, text="<html>gateway</html>"), httpx.Response(200, json={"choices": []}))
    session = kit.session(endpoint, max_retries=0)
    assert session.send("Plan the fix.").stop == "error"
    assert session.send("Plan the fix.").stop == "error"


def test_arguments_that_are_not_json_come_back_as_an_error_the_model_can_read(kit):
    endpoint = Endpoint(reply(None, [call("c1", "read_file", '{"path": "app/settings.txt"')]),
                        reply(None, [call("c2", "submit_plan", {"plan": "p"})]))
    result = kit.session(endpoint).send("Plan the fix.")
    assert result.stop == "submitted"
    answer = endpoint.bodies[1]["messages"][3]
    assert answer["tool_call_id"] == "c1" and answer["content"].startswith("error: the arguments of read_file are not valid JSON")
    assert kit.events("tool_result")[0]["ok"] is False


def test_calls_after_the_hand_in_are_not_run_but_still_answered(kit):
    endpoint = Endpoint(
        reply(None, [call("c1", "submit_plan", {"plan": "p"}), call("c2", "read_file", {"path": "app/settings.txt"})]),
        reply(None, [call("c3", "submit_plan", {"plan": "better"})]),
    )
    session = kit.session(endpoint)
    assert session.send("Plan the fix.").submission["args"] == {"plan": "p"}
    assert [e["tool"] for e in kit.events("tool_call")] == ["submit_plan"]
    second = session.send("The plan misses the cause.")
    assert second.submission["args"] == {"plan": "better"} and second.usage.requests == 1
    messages = endpoint.bodies[1]["messages"]
    # Every tool call of the earlier turn has its answer, or the endpoint would refuse the conversation.
    assert [(m["role"], m.get("tool_call_id")) for m in messages[3:]] == [("tool", "c1"), ("tool", "c2"), ("user", None)]
    assert messages[4]["content"].startswith("not run") and messages[5]["content"] == "The plan misses the cause."


def test_denied_hand_in_does_not_end_the_turn(kit):
    endpoint = Endpoint(reply(None, [call("c1", "submit_fix", {"summary": "done"})]),  # not the planner's tool
                        reply(None, [call("c2", "submit_plan", {"plan": "p"})]))
    result = kit.session(endpoint).send("Plan the fix.")
    assert result.submission == {"tool": "submit_plan", "args": {"plan": "p"}}
    assert endpoint.bodies[1]["messages"][3]["content"].startswith("denied:")


def test_requests_keep_their_distance_when_asked_to(kit):
    endpoint = Endpoint(reply(None, [call("c1", "list_files", {})]), reply(None, [call("c2", "submit_plan", {"plan": "p"})]))
    kit.session(endpoint, min_interval_s=6).send("Plan the fix.")
    assert kit.sleeps == [6]  # nothing before the first request, the rest of the interval before the second


def test_options_of_the_endpoint_are_sent_along(kit):
    endpoint = Endpoint(reply(None, [call("c1", "submit_plan", {"plan": "p"})]))
    kit.session(endpoint, extra_body={"reasoning_effort": "low"}).send("Plan the fix.")
    assert endpoint.bodies[0]["reasoning_effort"] == "low" and endpoint.bodies[0]["tool_choice"] == "auto"


def test_cost_is_counted_when_prices_are_given(kit):
    endpoint = Endpoint(reply(None, [call("c1", "submit_plan", {"plan": "p"})], usage=(1_000_000, 100_000)))
    result = kit.session(endpoint, price_per_mtok=(0.5, 2.0)).send("Plan the fix.")
    assert result.usage.cost_usd == pytest.approx(0.7)


def test_runner_names_itself_and_no_key_means_no_header(kit):
    endpoint = Endpoint(reply(None, [call("c1", "submit_plan", {"plan": "p"})]))
    runner = OpenAICompatRunner(base_url="https://example.test/v1", model="m", transport=httpx.MockTransport(endpoint), name="local")
    runner.open(ROLES["planner"], box(kit.ws, kit.log, "planner"), lambda kind, data: None).send("Plan.")
    assert (runner.name, runner.model) == ("local", "m")
    assert "authorization" not in endpoint.requests[0].headers


def test_a_sandbox_fault_ends_the_turn_without_asking_the_model_again(kit):
    from tamirhane.envs import EnvError

    def no_sandbox(*args, **kwargs):
        raise EnvError("prepare for toy failed: no network")

    kit.ws.rt.runner.run = no_sandbox
    endpoint = Endpoint(reply("Running the tests.", [call("c1", "run_tests", {}), call("c2", "read_file", {"path": "app/settings.txt"})]),
                        reply(None, [call("c3", "give_up", {"reason": "the tools are broken"})]))
    result = kit.session(endpoint, "coder").send("Fix it.")
    assert (result.stop, result.submission) == ("fault", None)
    assert len(endpoint.requests) == 1  # the second answer was never asked for
    results = kit.events("tool_result")
    assert [r["tool"] for r in results] == ["run_tests", "read_file"] and not any(r["ok"] for r in results)
