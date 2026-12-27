"""Every page as a visitor gets it: the real scripts, the real server and the records that ship with the repository."""

import json
import re
from dataclasses import replace
from pathlib import Path

import pytest

from tamirhane.config import load_settings
from tamirhane.models import CLAUDE_KEYS, load_models
from tamirhane.runtime import build_runtime
from tamirhane.store import Store
from tamirhane.web.app import create_app
from tamirhane.web.views import CHECK_IDS
from tests.pages import every, needs_node, run, served, visit, words
from tests.test_orchestrator import NEW_TEST, SUBMIT_FIX
from tests.test_web import Site, alone

DATA = Path(__file__).parents[1] / "data"
RECORDS = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in sorted((DATA / "kayitlar").glob("*.json"))}
QUOTED = ("pre", "code", "textarea")  # tags and classes whose words are a model's, a maintainer's or a program's, not the page's
QUOTED_CLASSES = {"prose", "diff", "mono", "args", "answer"}

pytestmark = needs_node


def app_of(home: Path, store: Store, data: Path = DATA):
    return create_app(rt=build_runtime(replace(load_settings({}), home=home)), store=store, data=data, models=load_models(None),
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
    kept = [path.parent for path in (DATA / "runs").glob("*/results.jsonl")]
    about = {folder.name: json.loads((folder / "kunye.json").read_text(encoding="utf-8")) for folder in kept}
    folders = [name for told in every(page["main"], "p", of="about") for name in re.findall(r"data/runs/(\S+)", words(told))]
    assert sorted(folders) == sorted(about) and folders
    assert sorted(words(heading) for heading in every(page["main"], "h3")) == sorted(one["title"] for one in about.values())
    folded = [words(told) for box in every(page["main"], "details", of="earlier") for told in every(box, "p", of="about")]
    assert len(folded) == sum(one["earlier"] for one in about.values()) and all("71d400c" in told for told in folded)
    assert page["menu"] == ["karne"]
    runs = [link["href"] for table in every(page["main"], "table", of="matrix") for link in every(table, "a")]
    opened = sound(visit(base, runs[0]))
    assert "Ölçümün sonucu" in words(opened["main"]) and opened["menu"] == ["karne"]


def test_money_is_written_the_turkish_way_and_never_without_saying_that_it_is_no_bill(base):
    for address in ("#/is/54951c0aeb", "#/karne"):
        text = words(visit(base, address)["main"])
        amounts = re.findall(r"\S+(?= USD)", text)
        assert amounts and all(re.fullmatch(r"[\d.]+,\d\d", amount) for amount in amounts), (address, amounts)
        assert "fatura değil" in text


def test_the_board_counts_tokens_not_money(base):
    # A price there read like a charge to someone who works under a plan (the owner, 25 December).
    text = words(visit(base, "#/")["main"])
    assert "token" in text and "USD" not in text


@pytest.mark.parametrize("job_id", RECORDS)
def test_the_page_says_where_the_time_of_a_job_went(base, job_id):
    job, events = RECORDS[job_id]["job"], RECORDS[job_id]["events"]
    page = visit(base, f"#/is/{job_id}")
    table, = every(page["main"], "table", of="time")
    rows = [[words(cell) for cell in every(row, "td")] for row in every(table, "tr") if every(row, "td")]
    assert "Modelin yanıtı" in [name for name, _ in rows] and rows[-1][0] == "Toplam"
    assert ("Kanıt kapısı" in [name for name, _ in rows]) == any(event["kind"] == "gate" for event in events) == (job["mode"] != "solo")
    seconds = [int(minutes or 0) * 60 + int(rest) for minutes, rest in (re.fullmatch(r"(?:(\d+) dk )?(\d+) sn", time).groups() for _, time in rows)]
    assert sum(seconds[:-1]) == pytest.approx(seconds[-1], abs=2)  # each row is rounded on its own
    outcome = next(event for event in events if event["kind"] == "outcome")
    assert seconds[-1] == pytest.approx(outcome["data"]["seconds"], abs=2)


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


def test_the_dialog_offers_one_gated_agent_first(base):
    dialog = visit(base, "#/", "Yeni iş aç")["dialog"]
    ways = [(radio["value"], "checked" in radio) for radio in every(dialog, "input") if radio.get("name") == "mode"]
    assert ways == [("solo+gate", True), ("team", False), ("solo", False)]


def test_the_dialog_says_what_each_model_still_wants(base, tmp_path, monkeypatch):
    for name in (*CLAUDE_KEYS, "GEMINI_API_KEY", "TAMIRHANE_CODEX"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("TAMIRHANE_HOME", str(tmp_path))

    def dialog():
        seen = visit(base, "#/", "Yeni iş aç")["dialog"]
        return [words(option) for option in every(seen, "option")], words(seen)

    options, text = dialog()
    assert "Claude Opus 5.6 (anahtarı yok)" in options and "GPT-6 Luna (giriş yapılmamış)" in options
    assert "Hazır model yok" in text and "GEMINI_API_KEY" in text and "tamirhane codex-login" in text

    monkeypatch.setenv("GEMINI_API_KEY", "k")
    options, text = dialog()
    assert "Gemini 3.8 Flash" in options and "GPT-6 Luna (giriş yapılmamış)" in options
    assert "Hazır model yok" not in text and "GEMINI_API_KEY" not in text and "CLAUDE_CODE_OAUTH_TOKEN" in text and "tamirhane codex-login" in text

    (tmp_path / "codex/home").mkdir(parents=True)
    (tmp_path / "codex/home/auth.json").write_text("{}")
    (tmp_path / "codex/program").write_text("codex")
    monkeypatch.setenv("TAMIRHANE_CODEX", str(tmp_path / "codex/program"))
    options, text = dialog()  # a sign-in made in a terminal is seen without a restart
    assert "GPT-6 Luna" in options and "codex-login" not in text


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


def test_the_decision_says_that_the_change_moved_no_answer_of_the_report(tmp_path):
    """Seen in the measurement: all five needless repairs that came through the gate left every answer as it was."""
    same = {"code": "count(2)", "before": "2\n", "after": "2\n", "changed": False, "broke": False}
    store, told = Store(tmp_path / "events.db"), {}
    for name, steps, error in (("same", [same, same], ""), ("moved", [same, {**same, "before": "3\n", "changed": True}], ""), ("did not run", [], "timeout")):
        job = store.create_job(title=name, recipe="toy", base_commit="abc", statement="It counts wrong.", mode="team", config={"model": "strong"})
        store.add(job.id, "system", "patch", {"kind": "fix", "diff": "FIX-DIFF", "files": ["app/count.py"]})
        store.add(job.id, "system", "example", {"steps": steps, "error": error})
        store.set_state(job.id, "awaiting_approval", "")
        told[name] = job.id
    with served(app_of(tmp_path, store)) as base:
        for name, job_id in told.items():
            decision, = (part for part in every(sound(visit(base, f"#/is/{job_id}"))["main"], "section") if "Karar sizin" in words(part))
            assert ("hiçbir yanıt değişmedi" in words(decision)) == (name == "same"), name
            assert "Onayla" in words(decision)  # it warns; the decision stays with the person


def test_both_objections_to_a_test_are_told_with_who_raised_them(tmp_path):
    store = Store(tmp_path / "events.db")
    job = store.create_job(title="Fix the count", recipe="toy", base_commit="abc", statement="It counts wrong.", mode="team", config={"model": "strong"})
    store.add(job.id, "system", "dispute", {"objection": "OBJECTION: 17 is right", "verdict": "kept", "answer": "ANSWER: the report says 5"})
    store.add(job.id, "system", "note", {"code": "second_look"})
    store.add(job.id, "system", "patch", {"kind": "test", "diff": "TEST-DIFF", "files": ["tests/test_time.py"], "revised": True})
    store.add(job.id, "system", "dispute", {"by": "example", "objection": "parse('5 PM')\n  önce : 5", "verdict": "changed", "answer": "ANSWER: added the case"})
    store.set_state(job.id, "awaiting_approval", "")
    with served(app_of(tmp_path, store)) as base:
        evidence, backstage = (sound(visit(base, f"#/is/{job.id}{part}"))["main"] for part in ("", "/perde-arkasi"))
    section, = (part for part in every(evidence, "section") if words(every(part, "h2")[0]) == "Teste itiraz")
    coder, example = every(section, of="attempt")
    assert "Kodlayıcının itirazı" in words(coder) and "OBJECTION: 17 is right" in words(coder) and "ANSWER: the report says 5" in words(coder)
    assert "Kaydın örneği" in words(example) and "Kodlayıcının itirazı" not in words(example) and "önce : 5" in words(example)
    assert "ANSWER: added the case" in words(example) and "Test yazarı testi değiştirdi" in words(example)
    told = [words(row) for row in every(backstage, "li") if "Test yazarı testi" in words(row)]
    assert len(told) == 2 and "Kodlayıcının itirazı" in told[0] and "Örneğin yanıtları" in told[1] and "Kodlayıcının itirazı" not in told[1]


PASSED = {"verdict": "pass", "checks": [{"id": id, "status": "pass", "reason": "", "details": {}} for id in CHECK_IDS], "duration_s": 3.0}
LOST = {**PASSED, "checks": [*PASSED["checks"][:-1], {**PASSED["checks"][-1], "details": {"removed_by_test_patch": ["tests.test_old::test_gone"]}}]}


class Attempts:
    """A job whose changes come to the gate one after another."""

    def __init__(self, home: Path, mode: str):
        self.home, self.store, self.number = home, Store(home / "events.db"), 0
        self.id = self.store.create_job(title="Fix the count", recipe="toy", base_commit="abc", statement="It counts wrong.", mode=mode,
                                        config={"model": "strong"}).id

    def at_the_gate(self, report: dict):
        self.number += 1
        return self.add("gate", stage="full", report=report, attempt=1, diff="", summary=f"SUMMARY {self.number}")

    def looked_at_again(self):
        steps = [{"code": "count(2)", "before": "3\n", "after": "ValueError: 2\n", "changed": True, "broke": True}]
        return self.add("example", steps=steps, error="").add("note", code="second_look")

    def add(self, event_kind: str, /, **data):
        self.store.add(self.id, "system", event_kind, data)
        return self

    def page(self, state: str, part: str = "") -> tuple[dict, list[str]]:
        self.store.set_state(self.id, state, "")
        with served(app_of(self.home, self.store)) as base:
            main = sound(visit(base, f"#/is/{self.id}{part}"))["main"]
        return main, [words(block) for block in every(main, of="attempt")]


@pytest.mark.parametrize("goes_on", [True, False])
def test_the_page_tells_what_sent_a_single_agent_back_after_the_gate_had_passed(tmp_path, goes_on):
    job = Attempts(tmp_path, "solo+gate").at_the_gate(LOST).at_the_gate(PASSED).looked_at_again()
    main, told = (job.at_the_gate(PASSED) if goes_on else job).add("patch", kind="fix", diff="FIX-DIFF").page("awaiting_approval")
    assert "1. deneme kapıdan döndü: denetimler geçti, ama var olan testler kaldırılmış" in told[0]
    assert "tests.test_old::test_gone" in told[0] and "count(2)" not in told[0] and "SUMMARY 1" in told[0]
    assert ("2. deneme kapıdan geçti, ama geri döndü" in told[1]) is goes_on and ("olduğu gibi kaldı" in told[1]) is not goes_on
    assert "göze çarpan" in told[1] and "count(2)" in told[1] and "sonra: ValueError: 2" in told[1]
    assert len(told) == 2 + goes_on and not (goes_on and "göze çarpan" in told[2])
    assert "beşi de geçti. Kapı bir model değil" in words(main)


def test_the_page_tells_what_sent_the_change_of_the_team_back_after_the_gate_had_passed(tmp_path):
    job = Attempts(tmp_path, "team").at_the_gate(PASSED).looked_at_again().add("dispute", by="example", objection="count(2)", verdict="changed", answer="A")
    job.at_the_gate(PASSED).add("review", round=1, verdict="request_changes", reasons="REASONS").at_the_gate(PASSED)
    _, (objection, first, second, third, review, _) = job.add("review", round=2, verdict="approve", reasons="").page("awaiting_approval")
    assert "1. deneme kapıdan geçti, ama geri döndü" in first and "test yazarı" in first and "count(2)" in objection and "count(2)" not in first
    assert "2. deneme kapıdan geçti, ama geri döndü" in second and "Gözden geçirici" in second and "göze çarpan" not in second
    assert "3. deneme kapıdan geçti" in third and "geri döndü" not in third and "REASONS" in review


def test_five_passed_checks_are_not_called_a_pass_when_tests_are_gone(tmp_path):
    main, (told,) = Attempts(tmp_path, "team").at_the_gate(LOST).page("stuck")
    assert "bu yüzden geçti sayılmadı" in words(every(main, "section", of="proof")[0])
    assert "1. deneme kapıdan döndü" in told and words(main).count("tests.test_old::test_gone") == 1


def test_behind_the_scenes_five_passed_checks_are_no_pass_when_tests_are_gone(tmp_path):
    main, _ = Attempts(tmp_path, "solo+gate").at_the_gate(LOST).at_the_gate(PASSED).page("awaiting_approval", "/perde-arkasi")
    lost, passed = (words(row) for row in every(main, "li") if "Beş denetimin beşi de geçti" in words(row))
    assert "RET" in lost and "var olan 1 testi kaldırıyor" in lost and "GEÇTİ" in passed and "kaldırıyor" not in passed


def test_a_measured_run_is_called_by_the_name_the_report_card_uses(tmp_path):
    store = Store(tmp_path / "events.db")
    job = store.create_job(title="Fix the count", recipe="toy", base_commit="abc", statement="It counts wrong.", mode="solo", config={"model": "strong", "bench": "old-name"})
    store.set_state(job.id, "stuck", "")
    results = tmp_path / "runs" / "new-name" / "results.jsonl"
    results.parent.mkdir(parents=True)
    results.write_text(json.dumps({"task": "toy-1", "arm": "solo:strong", "job": job.id, "error": "", "first": None, "final": None}) + "\n", encoding="utf-8")
    with served(app_of(tmp_path, store, data=tmp_path)) as base:
        told = words(sound(visit(base, f"#/is/{job.id}"))["main"])
    assert "“new-name” ölçümünün bir parçası" in told and "old-name" not in told


def test_an_address_that_leads_nowhere_says_so(base):
    page = visit(base, "#/is/yok")
    assert [words(node) for node in every(page["main"]) if node.get("role") == "alert"] == ["iş bulunamadı: yok"]


def test_a_visitor_opens_a_job_and_lets_the_change_out(toy, tmp_path):
    site = Site(toy, tmp_path)
    site.steps = alone()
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


LOOK = {"model": "claude-haiku", "verdict": "objects", "tests": ["t::empty", "t::zero"], "failing": ["t::zero"], "log": "E  assert 1 == 0",
        "test_diff": "diff --git a/t.py b/t.py\n--- a/t.py\n+++ b/t.py\n@@ -1 +1,2 @@\n a\n+second_test\n", "reason": "", "seconds": 40.0}


@pytest.mark.parametrize("look, told, warned", [
    ({}, "Yazdığı 2 testten 1 tanesi bu onarımla kalıyor", True),
    ({"verdict": "agrees", "failing": []}, "Yazdığı 2 test bu onarımla da geçiyor", False),
    ({"verdict": "none", "tests": [], "failing": [], "test_diff": None, "reason": "WHY it stopped"}, "WHY it stopped", False)])
def test_the_owner_sees_what_the_second_eye_made_of_the_change(tmp_path, look, told, warned):
    store = Store(tmp_path / "events.db")
    job = store.create_job(title="Count", recipe="toy", base_commit="abc", statement="It counts wrong.", mode="solo+gate", config={"model": "strong"})
    store.add(job.id, "system", "patch", {"kind": "fix", "diff": "FIX-DIFF", "files": ["app/count.py"]})
    store.add(job.id, "second", "second_gate", {"attempt": 1, "report": {"verdict": "pass", "checks": [], "duration_s": 3.0}})
    store.add(job.id, "second", "second_eye", {**LOOK, **look})
    store.set_state(job.id, "awaiting_approval", "")
    with served(app_of(tmp_path, store)) as base:
        page, backstage, board = (sound(visit(base, address))["main"] for address in (f"#/is/{job.id}", f"#/is/{job.id}/perde-arkasi", "#/"))
    part, = every(page, "section", of="second")
    assert told in words(part) and "Haiku" in words(part)
    assert ("second_test" in words(part)) == bool({**LOOK, **look}["test_diff"])
    decision, = every(page, "section", of="decide")
    assert ("İkinci modelin testi" in words(decision)) == warned and "Onayla" in words(decision)  # it warns; the decision stays with the person
    assert ("ikinci göz itiraz ediyor" in words(board)) == warned
    assert words(backstage).count("İkinci göz") >= 2 and "second_" not in words(backstage)


def test_a_visitor_can_ask_a_second_model_and_not_the_same_one(toy, tmp_path, monkeypatch):
    monkeypatch.setenv("SOME_KEY", "k")
    site = Site(toy, tmp_path)
    site.steps = alone()
    with served(site.app) as base:
        dialog = visit(base, "#/", "Yeni iş aç")["dialog"]
        select, = (node for node in every(dialog, "select") if node.get("id") == "nj-second")
        assert [(option["value"], "disabled" in option) for option in every(select, "option")] == [("", False), ("script", True), ("keyed", False)]
        sound(run("""
const page = await dom.browse(args[0], "#/");
await page.press("Yeni iş aç");
page.choose("nj-second", "keyed");
await page.press("İşi aç");
await page.until("Karar sizin");
dom.finish(page.seen());
""", base))
    job, = site.store.jobs()
    assert job.config["second"] == "keyed"


@pytest.mark.parametrize("line, told", [("-    assert count(0) == 1\n+    assert count(0) == 0\n", True), ("+    assert count(2) == 2\n", False)])
def test_the_owner_is_told_when_a_test_that_was_there_has_changed(tmp_path, line, told):
    store = Store(tmp_path / "events.db")
    job = store.create_job(title="Count", recipe="toy", base_commit="abc", statement="It counts wrong.", mode="solo+gate", config={"model": "strong"})
    diff = f"diff --git a/t/test_count.py b/t/test_count.py\n--- a/t/test_count.py\n+++ b/t/test_count.py\n@@ -1,2 +1,2 @@\n def test():\n{line}"
    store.add(job.id, "system", "patch", {"kind": "test", "diff": diff, "files": ["t/test_count.py"]})
    store.add(job.id, "system", "patch", {"kind": "fix", "diff": "FIX-DIFF", "files": ["app/count.py"]})
    store.set_state(job.id, "awaiting_approval", "")
    with served(app_of(tmp_path, store)) as base:
        page = sound(visit(base, f"#/is/{job.id}"))["main"]
    decision, = every(page, "section", of="decide")
    assert ("var olan testlerden 1 satırı" in words(decision) and "t/test_count.py" in words(decision)) == told
