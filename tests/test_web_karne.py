"""The report card's grid of single runs, drawn by the page's own script."""

import json

from tamirhane.bench import summarize
from tests.pages import every, needs_node, run, words

pytestmark = needs_node


def line(task, mode, first=None, final=None, **more):
    """One line of a results.jsonl."""
    def score(right):
        return None if right is None else {"status": "resolved" if right else "failed", "resolved": right}
    return {"task": task, "recipe": task, "arm": f"{mode}:small", "mode": mode, "model": "small", "error": "", "job": f"job-{task}-{mode}",
            "state": "awaiting_approval" if final is not None else "stuck", "detail": "", "seconds": 60.0, "gate_verdict": None,
            "usage": {"requests": 1, "input_tokens": 10, "output_tokens": 5, "cost_usd": None}, "first": score(first), "final": score(final),
            "recorded": False, **more}


def measurement(rows, name="m", **about):
    return {"name": name, "summary": summarize(rows), "rows": rows, "about": about}


def report_card(*runs):
    """The whole page, with these measurements on it."""
    board = {"exam": None, "cases": [], "drill": None, "runs": runs}
    return run("""
globalThis.fetch = async () => Response.json(JSON.parse(args[0]));
const {karnePage} = await import(new URL("karne.js", dom.STATIC));
const main = new dom.Element("main");
await karnePage(main, {models: new Map([["small", "Small Model"]])});
dom.finish(main.seen());
""", json.dumps(board))


def grid(rows):
    """The grid of a measurement with these runs: its header cells and its rows."""
    card = report_card(measurement(rows))
    table, = every(card, "table", of="matrix")
    head, body = every(table, "thead")[0], every(table, "tbody")[0]
    return every(head, "th"), every(body, "tr")


def test_a_row_for_each_way_of_working_and_a_column_for_each_task_under_its_repo():
    rows = [line(task, mode, True, True) for task in ("jar-b1", "jar-2", "jar-b-1") for mode in ("team", "solo+gate")]
    head, body = grid(rows)
    assert [(words(cell), cell["colspan"]) for cell in head] == [("jar", "2"), ("jar-b", "1")]
    assert [words(every(row, "th")[0]) for row in body] == ["Ekip Small Model", "Tek ajan, kapılı Small Model"]
    assert [[cell["title"].split(":")[0] for cell in every(row, "td")] for row in body] == [["jar-2", "jar-b1", "jar-b-1"]] * 2


def test_a_cell_names_its_task_and_says_what_came_of_the_run():
    rows = [line("jar-1", "team", False, True, recorded=True), line("jar-2", "team", False), line("jar-1", "solo", True, True)]
    _, (team, solo) = grid(rows)
    opened, stuck = every(team, "td")
    assert opened["title"] == "jar-1: ilk “bitti” yanlış; teslim doğru"
    assert [mark["class"] for mark in every(opened, "i")] == ["round wrong", "square right"]
    assert [link["href"] for link in every(opened, "a")] == ["#/is/job-jar-1-team"]
    assert stuck["title"] == "jar-2: ilk “bitti” yanlış; teslim yok" and not every(stuck, "a")
    ungated, missing = every(solo, "td")
    assert ungated["title"] == "jar-1: ilk “bitti” doğru; kapı yok" and [mark["class"] for mark in every(ungated, "i")] == ["round right"]
    assert missing["title"] == "jar-2: koşulmadı" and words(missing) == "–"


def test_a_measurement_says_which_code_it_measured_and_an_earlier_one_is_folded_away():
    rows = [line("jar-1", "team", True, True)]
    card = report_card(measurement(rows, "new", title="Small Model, 20 hata", code="83ee3f9", measured="26 Aralık 2026"),
                       measurement(rows, "old", title="Small Model, 20 hata", code="71d400c", measured="25 Aralık 2026", earlier=True))
    folded, = every(card, "details")
    assert "Önceki sürümün ölçümü" in words(every(folded, "summary")[0])
    assert "71d400c" in words(folded) and "83ee3f9" not in words(folded)
    assert "Small Model, 20 hata" in words(card) and "83ee3f9" in words(card) and "26 Aralık 2026" in words(card)
