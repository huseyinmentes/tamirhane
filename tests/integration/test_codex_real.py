"""The Codex runner with the real Codex program, against a stand-in for OpenAI's server.

No account and no network: the stand-in answers from a list and keeps what it was asked, so these tests show what the model
would get to see. They run where Codex was set up with `tamirhane codex-login`, or where TAMIRHANE_CODEX names the program.
"""

import base64
import dataclasses
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from tamirhane.llm.codex import BILLED, CodexRunner, prepare_home
from tamirhane.llm.codex_setup import find_program
from tamirhane.llm.probe import probe
from tamirhane.roles import ROLES
from tests.test_tools import box

PROGRAM = find_program()
pytestmark = pytest.mark.skipif(PROGRAM is None, reason="Codex is not set up here")


class Server:
    """Answers the Responses API with scripted steps: a list of output items, or (status, error body)."""

    def __init__(self, *steps, headers=None):
        self.steps, self.headers, self.bodies, self.keys = list(steps), headers or [], [], []
        server = self

        class Handler(BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"

            def log_message(self, *args):
                pass

            def reply(self, status, body, kind="application/json", extra=()):
                self.send_response(status)
                for name, value in {"content-type": kind, "content-length": str(len(body)), **dict(extra)}.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self):
                self.reply(404, b"{}")

            def do_POST(self):
                body = self.rfile.read(int(self.headers.get("content-length") or 0))
                if not self.path.endswith("/responses"):
                    return self.reply(404, b"{}")
                number = len(server.bodies)
                server.bodies.append(json.loads(body))
                server.keys.append(self.headers.get("authorization"))
                extra = server.headers[number] if number < len(server.headers) else {}
                step = server.steps[min(number, len(server.steps) - 1)]
                if isinstance(step, tuple):
                    return self.reply(step[0], json.dumps(step[1]).encode(), extra=extra)
                events = [{"type": "response.created", "response": {"id": f"r{number}"}}]
                events += [{"type": "response.output_item.done", "output_index": n, "item": item} for n, item in enumerate(step)]
                usage = {"input_tokens": 1000, "input_tokens_details": {"cached_tokens": 900}, "output_tokens": 50,
                         "output_tokens_details": {"reasoning_tokens": 5}, "total_tokens": 1050}
                events.append({"type": "response.completed", "response": {"id": f"r{number}", "usage": usage}})
                self.reply(200, "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events).encode(), "text/event-stream", extra)

        self.http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.http.server_address[1]}"
        threading.Thread(target=self.http.serve_forever, daemon=True).start()


def call(name, args, number=1):
    return {"type": "function_call", "id": f"fc_{number}", "call_id": f"call_{number}", "name": name, "arguments": json.dumps(args)}


def say(text, number=1):
    return {"type": "message", "id": f"msg_{number}", "role": "assistant", "content": [{"type": "output_text", "text": text}]}


def runner(home, server, **options):
    """Codex pointed at the stand-in; everything else is as in the product."""
    settings = {"model_provider": "sahte", "chatgpt_base_url": server.url + "/backend-api/", "features.enable_request_compression": False,
                "model_providers.sahte.name": "sahte", "model_providers.sahte.base_url": server.url + "/v1", "model_providers.sahte.wire_api": "responses",
                "model_providers.sahte.requires_openai_auth": (home / "auth.json").exists()}
    flags = [part for key, value in settings.items() for part in ("-c", f"{key}={json.dumps(value)}")]
    return CodexRunner(model="gpt-6-luna", program=[PROGRAM, *flags], home=home, idle_limit=60.0, **options)


def sign_in(home):
    """A made-up sign-in in the shape of a real one. Codex does not check the signature; the stand-in takes anything."""
    prepare_home(home)
    claims = {"email": "deneme@example.com", "exp": int(time.time()) + 86400,
              "https://api.openai.com/auth": {"chatgpt_plan_type": "plus", "chatgpt_account_id": "acc", "chatgpt_user_id": "user"}}
    token = ".".join(base64.urlsafe_b64encode(json.dumps(part).encode()).rstrip(b"=").decode() for part in ({"alg": "none"}, claims)) + ".c2ln"
    (home / "auth.json").write_text(json.dumps({
        "auth_mode": "chatgpt", "OPENAI_API_KEY": None, "last_refresh": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "tokens": {"id_token": token, "access_token": token, "refresh_token": "none", "account_id": "acc"}}))


class Role:
    def __init__(self, ws, home, server, **changes):
        self.log = []
        self.role = dataclasses.replace(ROLES["coder"], **changes)
        self.session = runner(home, server).open(self.role, box(ws, self.log, "coder", **changes), lambda kind, data: self.log.append((kind, data)))

    def events(self, kind):
        return [data for k, data in self.log if k == kind]


@pytest.fixture
def home(tmp_path):
    return tmp_path / "codex-home"


def test_the_model_sees_the_roles_text_and_tools_and_nothing_else(ws, home):
    server = Server([say("Let me look."), call("read_file", {"path": "app/settings.txt"})], [call("submit_fix", {"summary": "done"}, 2)], [say("Bye.", 3)])
    work = Role(ws, home, server)
    done = work.session.send("Fix the bug.")
    work.session.close()
    assert (done.stop, done.usage.requests, done.usage.input_tokens, done.usage.output_tokens) == ("submitted", 3, 3000, 150)
    first, last = server.bodies[0], server.bodies[-1]
    texts = [part["text"] for item in first["input"] if item["type"] == "message" for part in item["content"]]
    assert texts == [work.role.system_prompt, "Fix the bug."]  # no note on the machine, no instructions of Codex
    offered = [tool["name"] for item in first["input"] if item["type"] == "additional_tools" for space in item["tools"] for tool in space["tools"]]
    assert offered == list(work.role.tools) and not first.get("tools") and not first.get("instructions")  # no shell, no search, no files of its own
    answers = [item["output"] for item in last["input"] if item["type"] == "function_call_output"]
    assert "greeting=helo" in answers[0] and "your turn ends here" in answers[1]


def test_a_long_answer_of_a_tool_arrives_whole(ws, home):
    server = Server([call("read_file", {"path": "app/long.txt", "lines": 700})], [call("submit_fix", {"summary": "done"}, 2)], [say("Bye.", 3)])
    (ws.tree.path / "app/long.txt").write_text("".join(f"{n:04d} {'ş' * 60}\n" for n in range(700)))
    work = Role(ws, home, server)
    work.session.send("Fix the bug.")
    work.session.close()
    [answer] = [item["output"] for item in server.bodies[1]["input"] if item["type"] == "function_call_output"]
    assert len(answer) > 50_000 and "truncated" not in answer and all(f"{n:04d} ş" in answer for n in range(700))  # by itself Codex cuts at 48,000


def test_the_probe_goes_twice_through_one_conversation(home):
    server = Server([call("lookup_code", {"word": "tamirhane"})], [call("submit_answer", {"answer": "K7Q2"}, 2)], [say("Bye.", 3)],
                    [call("lookup_code", {"word": "kanit"}, 4)], [call("submit_answer", {"answer": "M3X9"}, 5)], [say("Bye.", 6)])
    result = probe(runner(home, server), codes=("K7Q2", "M3X9"))
    assert (result.ok, result.error, result.usage.requests) == (True, "", 6)
    assert "K7Q2" in json.dumps(server.bodies[-1])  # the first message is still in the conversation


def test_the_conversation_is_stopped_at_the_turn_limit_and_can_go_on(ws, home):
    server = Server([call("read_file", {"path": "app/settings.txt"})], [call("list_files", {}, 2)], [call("submit_fix", {"summary": "done"}, 3)], [say("Bye.", 4)])
    work = Role(ws, home, server, max_turns=2)
    assert work.session.send("Fix the bug.").stop == "max_turns" and len(server.bodies) == 2  # the model was not asked a third time
    done = work.session.send("Hand in now.")
    work.session.close()
    assert (done.stop, done.usage.requests) == ("submitted", 2)
    answers = [item["output"] for item in server.bodies[2]["input"] if item["type"] == "function_call_output"]
    assert len(answers) == 2 and "settings.txt" in answers[1]  # the last answer before the stop is not lost


def test_calls_that_codex_refuses_itself_are_counted(ws, home):
    server = Server([call("rm_rf", {"path": "/"})])
    work = Role(ws, home, server, max_turns=3)
    done = work.session.send("Fix the bug.")
    work.session.close()
    assert done.stop == "max_turns" and 3 <= len(server.bodies) <= 4


def limits(percent, credits):
    soon = str(int(time.time()) + 3600)
    return {"x-codex-primary-used-percent": str(percent), "x-codex-primary-window-minutes": "300", "x-codex-primary-reset-at": soon,
            "x-codex-credits-has-credits": str(credits), "x-codex-credits-unlimited": "False", "x-codex-credits-balance": "5"}


def test_it_stops_where_the_credits_would_begin(ws, home):
    sign_in(home)
    server = Server([call("read_file", {"path": "app/settings.txt"})], [call("submit_fix", {"summary": "done"}, 2)], headers=[limits(99, True)])
    work = Role(ws, home, server)
    done = work.session.send("Fix the bug.")
    assert (done.stop, done.error) == ("error", BILLED) and len(server.bodies) <= 2  # the next request may already have been on its way
    assert work.session.send("Again.").error == BILLED and len(server.bodies) <= 2
    work.session.close()
    assert work.events("limit")[0]["status"] == "rejected"


def test_a_plan_without_credits_ends_as_a_failed_turn(ws, home):
    sign_in(home)
    refusal = {"error": {"type": "usage_limit_reached", "message": "The usage limit has been reached", "plan_type": "plus", "resets_in_seconds": 3600}}
    server = Server((429, refusal), headers=[limits(100, False)])
    work = Role(ws, home, server)
    done = work.session.send("Fix the bug.")
    work.session.close()
    assert done.stop == "error" and "usageLimitExceeded" in done.error and len(server.bodies) == 1
    assert server.keys[0].startswith("Bearer ")
