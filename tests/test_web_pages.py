"""Every page as a visitor gets it: the real scripts, the real server and the records that ship with the repository."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from tamirhane.config import load_settings
from tamirhane.models import load_models
from tamirhane.runtime import build_runtime
from tamirhane.store import Store
from tamirhane.web.app import create_app
from tests.pages import every, needs_node, run, served, visit, words
from tests.test_orchestrator import NEW_TEST, SUBMIT_FIX
from tests.test_web import Site

DATA = Path(__file__).parents[1] / "data"
RECORDS = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted((DATA / "kayitlar").glob("*.json"))}
QUOTED = ("pre", "code", "textarea")  # tags and classes whose words are a model's, a maintainer's or a program's, not the page's
QUOTED_CLASSES = {"prose", "diff", "mono", "args", "answer"}

pytestmark = needs_node


def app_of(home: Path, store: Store):
    return create_app(rt=build_runtime(replace(load_settings({}), home=home)), store=store, data=DATA, models=load_models(None),
                      docker_check=lambda: {"ok": True, "version": "29.0-test"})


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    home = tmp_path_factory.mktemp("home")
    with served(app_of(home, Store(home / "events.db"))) as address:
        yield address


def own_words(node) -> list[str]:
    """The texts that the page itself put together, attributes that people read or hear included."""
    if isinstance(node, str):
        return [node]
    if node["tag"] in QUOTED or QUOTED_CLASSES & set(node.get("class", "").split()):
        return []
    return [node[name] for name in ("title", "aria-label", "href") if name in node] + [text for kid in node["kids"] for text in own_words(kid)]


def sound(page: dict) -> dict:
    """The page drew itself without trouble and without a hole where a value should have been."""
    holes = [text for text in own_words(page["main"]) if re.search(r"undefined|NaN|\bnull\b|\[object|Invalid Date", text)]
    assert not holes, holes
    alerts = [words(node) for node in every(page["main"]) if node.get("role") == "alert" and words(node)]
    assert not alerts, alerts
    return page


def test_the_board_has_every_recorded_job(base):
    page = sound(visit(base, "#/"))
    rows = {row["href"]: words(row) for row in every(page["main"], "a", of="job")}
    assert set(rows) == {f"#/is/{job_id}" for job_id in RECORDS}
    assert (page["title"], page["menu"], page["health"]) == ("Tamirhane", ["pano"], "Docker hazır")
    for job_id, record in RECORDS.items():
        assert ("durağında takıldı" if record["job"]["state"] == "stuck" else "Teslim edildi") in rows[f"#/is/{job_id}"]


@pytest.mark.parametrize("job_id", RECORDS)
def test_the_evidence_page_of_a_recorded_job(base, job_id):
    job = RECORDS[job_id]["job"]
    page = sound(visit(base, f"#/is/{job_id}"))
    heading, = every(page["main"], "h1")
    assert re.sub(r"[\s`]", "", words(heading)) == re.sub(r"[\s`]", "", job["title"])
    assert job["base_commit"][:10] in words(page["main"]) and page["menu"] == ["pano"]
    assert len(every(page["main"], "li", of="check")) == (0 if job["mode"] == "solo" else 5)
    assert bool(every(page["main"], "table", of="played")) == any(event["kind"] == "example" for event in RECORDS[job_id]["events"])


@pytest.mark.parametrize("job_id", RECORDS)
def test_behind_the_scenes_every_call_has_its_line(base, job_id):
    events = RECORDS[job_id]["events"]
    page = sound(visit(base, f"#/is/{job_id}/perde-arkasi"))
    assert [words(call) for call in every(page["main"], of="call")] == [event["data"]["tool"] for event in events if event["kind"] == "tool_call"]
    stopped = sum(event["kind"] == "hook" and not event["data"]["allowed"] for event in events)
    assert len(every(page["main"], "li", of="refused")) == stopped
    assert not any("yanıt bekleniyor" in words(answer) for answer in every(page["main"], of="answer"))


def test_the_report_card_has_every_measurement_and_opens_its_runs(base):
    page = sound(visit(base, "#/karne"))
    names = [words(heading).removeprefix("Koşu: ").strip() for heading in every(page["main"], "h3")]
    assert sorted(names) == sorted(path.parent.name for path in (DATA / "runs").glob("*/results.jsonl")) and names
    assert page["menu"] == ["karne"]
    runs = [link["href"] for table in every(page["main"], "table", of="matrix") for link in every(table, "a")]
    opened = sound(visit(base, runs[0]))
    assert "Ölçümün sonucu" in words(opened["main"]) and opened["menu"] == ["karne"]


def test_code_in_a_title_is_shown_as_code(base):
    job_id = "54951c0aeb"  # Fix non-ASCII digit handling in `parse_day()` (#1595)
    board, evidence, backstage = (visit(base, address) for address in ("#/", f"#/is/{job_id}", f"#/is/{job_id}/perde-arkasi"))
    row, = (row for row in every(board["main"], "a", of="job") if row["href"] == f"#/is/{job_id}")
    crumb, = (link for link in every(backstage["main"], "a") if link["href"] == f"#/is/{job_id}")
    for title in (every(row, of="job-title")[0], every(evidence["main"], "h1")[0], crumb):
        assert [words(code) for code in every(title, "code")] == ["parse_day()"] and "`" not in words(title)
    assert (evidence["title"], backstage["title"]) == ("Fix non-ASCII digit handling in parse_day() (#1595) · Tamirhane",
                                                       "Perde arkası: Fix non-ASCII digit handling in parse_day() (#1595) · Tamirhane")
    choices = every(visit(base, "#/", "Yeni iş aç")["dialog"], "option")  # no element can stand in one of these
    assert "Fix non-ASCII digit handling in parse_day() (#1595)" in map(words, choices) and not any("`" in words(choice) for choice in choices)


def test_an_example_of_whole_programs_is_told_as_programs_and_a_long_one_is_folded(tmp_path):
    long = "\n".join(["package main", "", "func main() {", *(f'\tprintln("{n}")' for n in range(20)), "}"])
    steps = [{"code": long, "before": "1\n", "after": "panic: no\n", "changed": True, "broke": True},
             {"code": "func main() {}  // expected: 2", "before": "1\n", "after": None, "changed": False, "broke": False}]
    store = Store(tmp_path / "events.db")
    job = store.create_job(title="Fix the count", recipe="toy", base_commit="abc", statement="It counts wrong.", mode="solo", config={"model": "strong"})
    store.add(job.id, "system", "example", {"steps": steps, "error": "build_failed", "programs": True})
    store.set_state(job.id, "awaiting_approval", "")
    with served(app_of(tmp_path, store)) as base:
        folded = sound(run("const page = await dom.browse(args[0], args[1]);\ndom.finish(page.seen());", base, f"#/is/{job.id}"))
        opened, backstage = (sound(visit(base, f"#/is/{job.id}{part}")) for part in ("", "/perde-arkasi"))
    section, = every(folded["main"], "section", of="example")
    assert [words(cell) for cell in every(every(section, "thead")[0], "th")] == ["Kayıttaki program", "Onarımdan önce", "Onarımdan sonra"]
    assert "Örneğin 1 programı onarımdan önce çalışıyordu" in words(section) and "satırı" not in words(section) and "satıra" not in words(section)
    assert "func main() {" in words(section) and 'println("19")' not in words(section) and "Tamamını göster (24 satır)" in words(section)
    assert 'println("19")' in words(opened["main"])
    decision, = (part for part in every(folded["main"], "section") if "Karar sizin" in words(part))
    assert "1 program artık hata veriyor" in words(decision) and "satır" not in words(decision)
    assert "2 programı yanıt verdi" in words(backstage["main"])


def test_an_address_that_leads_nowhere_says_so(base):
    page = visit(base, "#/is/yok")
    assert [words(node) for node in every(page["main"]) if node.get("role") == "alert"] == ["iş bulunamadı: yok"]


def test_a_visitor_opens_a_job_and_lets_the_change_out(toy, tmp_path):
    site = Site(toy, tmp_path)
    with served(site.app) as base:
        page = sound(run("""
const page = await dom.browse(args[0], "#/");
await page.press("Yeni iş aç");
await page.press("İşi aç");
await page.until("Karar sizin");
await page.press("Onayla");
dom.finish(page.seen());
""", base))
    job, = site.store.jobs()
    assert (job.state, page["address"], page["dialog"]) == ("approved", f"#/is/{job.id}", None)
    taken_out = [link["href"] for link in every(page["main"], "a", of="button") if "download" in link]
    assert taken_out == [f"/api/jobs/{job.id}/patch", f"/api/jobs/{job.id}/evidence.md"]


@pytest.mark.parametrize("steps, changed", [([SUBMIT_FIX], False), ([NEW_TEST, SUBMIT_FIX], True)])
def test_the_page_asks_for_approval_only_when_something_changed(toy, tmp_path, steps, changed):
    site = Site(toy, tmp_path)
    site.steps = {"solo": steps}
    job = site.open(mode="solo")
    site.wait(job)
    with served(site.app) as base:
        main = sound(visit(base, f"#/is/{job}"))["main"]
    offered = [words(node) for node in every(main, "button") if words(node) in ("Onayla", "Geri gönder")]
    assert offered == (["Onayla", "Geri gönder"] if changed else ["Geri gönder"])
    assert ("hiçbir şey değiştirmeden" in words(main)) is not changed
