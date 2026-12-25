import json

import httpx

from tamirhane.llm.openai_compat import OpenAICompatRunner
from tamirhane.llm.probe import probe
from tamirhane.llm.scripted import ScriptedRunner


def test_probe_passes_when_the_tool_round_trip_works():
    runner = ScriptedRunner({"probe": [
        {"tool": "lookup_code", "args": {"word": "tamirhane"}},
        {"tool": "submit_answer", "args": {"answer": "The code is K7Q2."}},
    ]})
    result = probe(runner, code="K7Q2")
    assert (result.ok, result.stop, result.answer, result.error) == (True, "submitted", "The code is K7Q2.", "")
    assert result.usage.requests == 2 and result.seconds >= 0
    assert [kind for kind, _ in result.events] == ["prompt", "tool_call", "tool_result", "tool_call", "tool_result"]


def test_probe_fails_when_the_model_guesses_instead_of_using_the_tool():
    runner = ScriptedRunner({"probe": [{"tool": "submit_answer", "args": {"answer": "1234"}}]})
    result = probe(runner, code="K7Q2")
    assert (result.ok, result.stop) == (False, "submitted")
    assert "K7Q2" not in result.answer and "did not come back" in result.error


def test_probe_fails_when_the_model_never_calls_a_tool():
    result = probe(ScriptedRunner({"probe": [{"say": "Hello!"}]}), code="K7Q2")
    assert (result.ok, result.stop) == (False, "no_tool")
    assert "no_tool" in result.error


def test_probe_reports_an_endpoint_error():
    transport = httpx.MockTransport(lambda request: httpx.Response(401, json={"error": {"message": "bad key"}}))
    runner = OpenAICompatRunner(base_url="https://example.test/v1", model="m", transport=transport)
    result = probe(runner)
    assert (result.ok, result.stop) == (False, "error") and "401" in result.error and "bad key" in result.error


def test_probe_speaks_the_real_protocol_with_an_endpoint():
    seen = []

    def endpoint(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body)
        tool_answers = [m for m in body["messages"] if m["role"] == "tool"]
        if not tool_answers:
            calls = [{"id": "c1", "type": "function", "function": {"name": "lookup_code", "arguments": json.dumps({"word": "tamirhane"})}}]
        else:
            calls = [{"id": "c2", "type": "function", "function": {"name": "submit_answer", "arguments": json.dumps({"answer": tool_answers[0]["content"]})}}]
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": calls}}],
                                         "usage": {"prompt_tokens": 50, "completion_tokens": 5}})

    result = probe(OpenAICompatRunner(base_url="https://example.test/v1", model="m", transport=httpx.MockTransport(endpoint)))
    assert result.ok and result.usage.input_tokens == 100
    assert [t["function"]["name"] for t in seen[0]["tools"]] == ["lookup_code", "submit_answer", "give_up"]
