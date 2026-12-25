"""The report card's grid of single runs. Runs the page's own script in node, on a stand-in for the page."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from tamirhane.bench import summarize

KARNE = Path(__file__).parents[1] / "tamirhane" / "web" / "static" / "karne.js"
PAGE = """
const element = (tag) => ({
  nodeType: 1, tag, attrs: {}, kids: [], setAttribute(name, value) { this.attrs[name] = value; }, addEventListener() {},
  append(...kids) { this.kids.push(...kids); }, replaceChildren(...kids) { this.kids = kids; },
});
globalThis.document = {createElement: element, createTextNode: (text) => ({nodeType: 3, text})};
globalThis.fetch = async () => ({ok: true, json: async () => JSON.parse(process.argv[2])});
const {karnePage} = await import(process.argv[1]);
const main = element("main");
await karnePage(main, {models: new Map([["small", "Small Model"]])});
const shown = (node) => node.nodeType === 3 ? node.text : {tag: node.tag, ...node.attrs, kids: node.kids.map(shown)};
console.log(JSON.stringify(shown(main)));
"""

pytestmark = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


def run(task, mode, first=None, final=None, **more):
    """One line of a results.jsonl."""
    def score(right):
        return None if right is None else {"status": "resolved" if right else "failed", "resolved": right}
    return {"task": task, "recipe": task, "arm": f"{mode}:small", "mode": mode, "model": "small", "error": "", "job": f"job-{task}-{mode}",
            "state": "awaiting_approval" if final is not None else "stuck", "detail": "", "seconds": 60.0, "gate_verdict": None,
            "usage": {"requests": 1, "input_tokens": 10, "output_tokens": 5, "cost_usd": None}, "first": score(first), "final": score(final),
            "recorded": False, **more}


def every(node, tag):
    if isinstance(node, str):
        return []
    return ([node] if node["tag"] == tag else []) + [found for kid in node["kids"] for found in every(kid, tag)]


def words(node):
    return node if isinstance(node, str) else " ".join(filter(None, map(words, node["kids"])))


def grid(rows):
    """The grid of a measurement with these runs: its header cells and its rows."""
    board = {"exam": None, "cases": [], "drill": None, "runs": [{"name": "m", "summary": summarize(rows), "rows": rows}]}
    done = subprocess.run(["node", "--input-type=module", "-e", PAGE, KARNE.as_uri(), json.dumps(board)], capture_output=True, text=True, timeout=30)
    assert done.returncode == 0, done.stderr
    table, = [table for table in every(json.loads(done.stdout), "table") if table.get("class") == "matrix"]
    head, body = every(table, "thead")[0], every(table, "tbody")[0]
    return every(head, "th"), every(body, "tr")


def test_a_row_for_each_way_of_working_and_a_column_for_each_task_under_its_repo():
    rows = [run(task, mode, True, True) for task in ("jar-b1", "jar-2", "jar-b-1") for mode in ("team", "solo+gate")]
    head, body = grid(rows)
    assert [(words(cell), cell["colspan"]) for cell in head] == [("jar", 2), ("jar-b", 1)]
    assert [words(every(row, "th")[0]) for row in body] == ["Ekip Small Model", "Tek ajan, kapılı Small Model"]
    assert [[cell["title"].split(":")[0] for cell in every(row, "td")] for row in body] == [["jar-2", "jar-b1", "jar-b-1"]] * 2


def test_a_cell_names_its_task_and_says_what_came_of_the_run():
    rows = [run("jar-1", "team", False, True, recorded=True), run("jar-2", "team", False), run("jar-1", "solo", True, True)]
    _, (team, solo) = grid(rows)
    opened, stuck = every(team, "td")
    assert opened["title"] == "jar-1: ilk “bitti” yanlış; teslim doğru"
    assert [mark["class"] for mark in every(opened, "i")] == ["round wrong", "square right"]
    assert [link["href"] for link in every(opened, "a")] == ["#/is/job-jar-1-team"]
    assert stuck["title"] == "jar-2: ilk “bitti” yanlış; teslim yok" and not every(stuck, "a")
    ungated, missing = every(solo, "td")
    assert ungated["title"] == "jar-1: ilk “bitti” doğru; kapı yok" and [mark["class"] for mark in every(ungated, "i")] == ["round right"]
    assert missing["title"] == "jar-2: koşulmadı" and words(missing) == "–"
