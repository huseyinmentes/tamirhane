"""The pages without a browser: their own scripts, run in node on a stand-in for the document (dom.mjs)."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
import time
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest
import uvicorn

DOM = Path(__file__).parent / "dom.mjs"


def _node() -> int:
    """The major version of the node on this computer; 0 when there is none."""
    if shutil.which("node") is None:
        return 0
    return int(subprocess.run(["node", "--version"], capture_output=True, text=True).stdout.lstrip("v").split(".")[0])


needs_node = pytest.mark.skipif(_node() < 21, reason="node 21 or newer is not installed")


def run(script: str, *args: str):
    """What `script` hands to `finish`. It finds everything of dom.mjs in `dom` and its arguments in `args`."""
    head = f"import * as dom from {json.dumps(DOM.as_uri())};\nconst args = process.argv.slice(1);\n"
    done = subprocess.run(["node", "--input-type=module", "-e", head + script, *args], capture_output=True, text=True, encoding="utf-8", timeout=60)
    assert done.returncode == 0, done.stderr
    return json.loads(done.stdout)


@contextmanager
def served(app) -> Iterator[str]:
    """The app on a port of its own, for as long as the block runs."""
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=0, log_level="warning"))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    while not server.started:
        assert thread.is_alive(), "the server did not start"
        time.sleep(0.01)
    try:
        yield f"http://127.0.0.1:{server.servers[0].sockets[0].getsockname()[1]}"
    finally:
        server.should_exit = True
        thread.join(10)


def visit(base: str, address: str, *presses: str) -> dict:
    """What a visitor of `address` has in front of them after pressing these, with every fold of the page open."""
    return run("""
const page = await dom.browse(args[0], args[1]);
for (const label of args.slice(2)) await page.press(label);
await page.unfold();
dom.finish(page.seen());
""", base, address, *presses)


# What was seen is a tree: a text, or an element as a dict of its tag, its attributes and its `kids`.

def every(node, tag: str | None = None, *, of: str | None = None) -> list[dict]:
    """The elements with this tag, or of this class, in the order in which they stand on the page."""
    if isinstance(node, str):
        return []
    here = (tag is None or node["tag"] == tag) and (of is None or of in node.get("class", "").split())
    return ([node] if here else []) + [found for kid in node["kids"] for found in every(kid, tag, of=of)]


def words(node) -> str:
    return node if isinstance(node, str) else " ".join(filter(None, map(words, node["kids"])))
