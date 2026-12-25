import json
import re

import httpx

from tamirhane.llm.openai_compat import OpenAICompatRunner
from tamirhane.llm.probe import probe
from tamirhane.llm.scripted import ScriptedRunner


CODES = ("K7Q2", "M3X9")
TWICE = [
    {"tool": "lookup_code", "args": {"word": "tamirhane"}},
    {"tool": "submit_answer", "args": {"answer": "The code is K7Q2."}},
    {"tool": "lookup_code", "args": {"word": "kanit"}},
    {"tool": "submit_answer", "args": {"answer": "M3X9"}},
]


def test_probe_passes_when_the_tool_round_trip_works_twice_in_one_conversation():
    result = probe(ScriptedRunner({"probe": TWICE}), codes=CODES)
    assert (result.ok, result.stop, result.answer, result.error) == (True, "submitted", "M3X9", "")
    assert result.usage.requests == 4 and result.seconds >= 0
    assert [kind for kind, _ in result.events] == ["prompt", "tool_call", "tool_result", "tool_call", "tool_result"] * 2


def test_probe_fails_when_the_second_message_of_the_conversation_gets_no_work_done():
    # The gate sends the coder's work back in the same conversation. A runner that has used up its turns by then,
    # or cannot go on there at all, would end every such job as stuck.
    result = probe(ScriptedRunner({"probe": TWICE[:2] + [{"stop": "max_turns"}]}), codes=CODES)
    assert (result.ok, result.stop) == (False, "max_turns")
    assert "second message" in result.error and "max_turns" in result.error


def test_probe_fails_when_the_second_answer_is_the_first_code_again():
    result = probe(ScriptedRunner({"probe": TWICE[:3] + [{"tool": "submit_answer", "args": {"answer": "K7Q2"}}]}), codes=CODES)
    assert (result.ok, result.stop) == (False, "submitted")
    assert "second message" in result.error and "M3X9" in result.error


def test_probe_fails_when_the_model_guesses_instead_of_using_the_tool():
    runner = ScriptedRunner({"probe": [{"tool": "submit_answer", "args": {"answer": "1234"}}]})
    result = probe(runner, codes=CODES)
    assert (result.ok, result.stop) == (False, "submitted")
    assert "K7Q2" not in result.answer and "did not come back" in result.error
    assert [kind for kind, _ in result.events].count("prompt") == 1  # no second message after a failed first one


def test_probe_fails_when_the_model_never_calls_a_tool():
    result = probe(ScriptedRunner({"probe": [{"say": "Hello!"}]}), codes=CODES)
    assert (result.ok, result.stop) == (False, "no_tool")
    assert "no_tool" in result.error and "second message" not in result.error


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
        asked = max(i for i, m in enumerate(body["messages"]) if m["role"] == "user")  # the message being worked on
        word = re.search(r'the word "(\w+)"', body["messages"][asked]["content"]).group(1)
        tool_answers = [m for m in body["messages"][asked:] if m["role"] == "tool"]
        if not tool_answers:
            calls = [{"id": f"c{len(seen)}", "type": "function", "function": {"name": "lookup_code", "arguments": json.dumps({"word": word})}}]
        else:
            calls = [{"id": f"c{len(seen)}", "type": "function",
                      "function": {"name": "submit_answer", "arguments": json.dumps({"answer": tool_answers[0]["content"]})}}]
        return httpx.Response(200, json={"choices": [{"message": {"role": "assistant", "content": None, "tool_calls": calls}}],
                                         "usage": {"prompt_tokens": 50, "completion_tokens": 5}})

    result = probe(OpenAICompatRunner(base_url="https://example.test/v1", model="m", transport=httpx.MockTransport(endpoint)))
    assert result.ok and result.usage.input_tokens == 200  # two messages, two requests each
    assert [m["role"] for m in seen[-1]["messages"]].count("user") == 2  # the second message went into the same conversation
    assert [t["function"]["name"] for t in seen[0]["tools"]] == ["lookup_code", "submit_answer", "give_up"]
