"""A stand-in for `codex app-server`: a real process that speaks its protocol and plays a script.

    python fake_codex.py SCRIPT.json app-server ...

The script is {"turns": [[answer, ...], ...], ...}. An answer is what the model sends back to one request:

    {"say": "words", "calls": [["read_file", {"path": "a"}], ...], "usage": [input, output], "limits": {...}, "wait": seconds}

and it can go wrong: "garbled" (a call that Codex refuses by itself), "retries": n, "fail": {...}, "own": "commandExecution",
"asks": "a/method", "dies": "last words". The other keys of the script: "isolated", "refuses", "limits_now".
What it was started with and everything it was told goes to SCRIPT.json.log, one JSON per line.
The order and the shape of its messages are those of Codex 0.180.0; tests/integration/test_codex_real.py works with that one.
"""

import json
import os
import queue
import sys
import threading
import time

NOTHING = {"limitId": "codex", "primary": None, "secondary": None, "credits": None, "planType": None, "rateLimitReachedType": None}


class Interrupted(Exception):
    pass


class Codex:
    def __init__(self, path):
        with open(path, encoding="utf-8") as file:
            self.script = json.load(file)
        self.log = open(path + ".log", "a", encoding="utf-8")  # noqa: SIM115 - open as long as the process lives
        self.note({"started": sys.argv[2:], "env": dict(os.environ), "cwd": os.getcwd(), "found": os.listdir()})
        self.inbox = queue.Queue()
        threading.Thread(target=self.listen, daemon=True).start()
        self.used, self.turn, self.asked, self.interrupted = [0, 0], 0, 0, False

    def note(self, what):
        self.log.write(json.dumps(what) + "\n")
        self.log.flush()

    def listen(self):
        for line in sys.stdin:
            self.inbox.put(json.loads(line))
        self.inbox.put(None)

    def hear(self, timeout=None):
        """The next thing it is told, None when `timeout` seconds pass in silence. The end of its input is its own end."""
        try:
            message = self.inbox.get(timeout=timeout)
        except queue.Empty:
            return None
        if message is None:
            sys.exit(0)
        self.note(message)
        if message.get("method") == "turn/interrupt":
            self.interrupted = True
            self.send({"id": message["id"], "result": {}})
        return message

    def send(self, message):
        sys.stdout.write(json.dumps(message) + "\n")
        sys.stdout.flush()

    def tell(self, method, **params):
        self.send({"method": method, "params": {"threadId": "thread-1", "turnId": f"turn-{self.turn}", **params}})

    def item(self, kind, **what):
        self.tell("item/started", item={"type": kind, "id": "item"})
        self.tell("item/completed", item={"type": kind, "id": "item", **what})

    def serve(self):
        while True:
            message = self.hear()
            method = message.get("method")
            if "id" not in message or method == "turn/interrupt":
                continue
            if refusal := self.script.get("refuses", {}).get(method):
                self.send({"id": message["id"], "error": {"code": -32600, "message": refusal}})
            elif method == "initialize":
                self.send({"id": message["id"], "result": {"userAgent": "fake"}})
                self.tell("configWarning", summary="nothing to worry about")
            elif method == "thread/start":
                self.send({"id": message["id"], "result": {"isolatedDynamicTools": self.script.get("isolated", True), "thread": {"id": "thread-1"}}})
            elif method == "account/rateLimits/read":
                if "limits_now" in self.script:
                    self.send({"id": message["id"], "result": {"rateLimits": {**NOTHING, **self.script["limits_now"]}}})
                else:
                    self.send({"id": message["id"], "error": {"code": -32600, "message": "codex account authentication required to read rate limits"}})
            elif method == "turn/start":
                self.play(message)

    def play(self, message):
        self.turn, self.interrupted = self.turn + 1, False
        self.send({"id": message["id"], "result": {"turn": {"id": f"turn-{self.turn}", "status": "inProgress"}}})
        self.tell("turn/started", turn={"id": f"turn-{self.turn}"})
        self.item("userMessage")
        failure = None
        try:
            for answer in self.script["turns"][self.turn - 1]:
                if self.interrupted:
                    raise Interrupted
                failure = self.answer(answer)
                if failure:
                    break
        except Interrupted:
            pass
        status = "interrupted" if self.interrupted else "failed" if failure else "completed"
        self.tell("turn/completed", turn={"id": f"turn-{self.turn}", "status": status, "error": failure})

    def answer(self, answer):
        for n in range(answer.get("retries", 0)):
            self.tell("error", error={"message": f"Reconnecting... {n + 1}/5", "additionalDetails": "no connection"}, willRetry=True)
            self.pause(answer.get("wait", 0))
        if answer.get("retries"):
            return None
        if answer.get("dies"):
            sys.stderr.write("\x1b[31mERROR\x1b[0m " + answer["dies"] + "\n")
            sys.stderr.flush()
            os._exit(3)
        if answer.get("fail"):
            self.tell("error", error=answer["fail"], willRetry=False)
            return answer["fail"]
        if not answer.get("garbled"):  # of a call that Codex refuses by itself only the tokens are ever heard of
            self.item("reasoning")
        if answer.get("say"):
            self.item("agentMessage", text=answer["say"])
        if answer.get("own"):
            self.item(answer["own"])
            self.pause(3)
        if answer.get("asks"):
            self.ask(answer["asks"], {})
        for name, args in answer.get("calls", ()):
            self.tell("item/started", item={"type": "dynamicToolCall", "id": "item"})
            self.ask("item/tool/call", {"callId": "call", "tool": name, "arguments": args, "namespace": None})
            self.tell("item/completed", item={"type": "dynamicToolCall", "id": "item"})
        new = answer.get("usage", [100, 10])
        self.used = [self.used[0] + new[0], self.used[1] + new[1]]
        total = {"inputTokens": self.used[0], "cachedInputTokens": 0, "outputTokens": self.used[1], "reasoningOutputTokens": 0, "totalTokens": sum(self.used)}
        last = {"inputTokens": new[0], "outputTokens": new[1], "totalTokens": sum(new)}
        for _ in range(answer.get("usage_reports", 1)):
            self.tell("thread/tokenUsage/updated", tokenUsage={"total": total, "last": last})
        self.send({"method": "account/rateLimits/updated", "params": {"rateLimits": {**NOTHING, **answer.get("limits", {})}}})
        self.pause(answer.get("wait", 0))  # the model takes its time over the next answer
        return None

    def pause(self, seconds):
        """Time that passes; an interrupt ends it."""
        end = time.monotonic() + seconds
        while not self.interrupted and (left := end - time.monotonic()) > 0:
            self.hear(timeout=left)
        if self.interrupted:
            raise Interrupted

    def ask(self, method, params):
        self.asked += 1
        self.send({"id": self.asked, "method": method, "params": {"threadId": "thread-1", "turnId": f"turn-{self.turn}", **params}})
        while True:
            message = self.hear()
            if message.get("id") == self.asked and "method" not in message:
                return message


if __name__ == "__main__":
    Codex(sys.argv[1]).serve()
