"""The evidence of an approved job as Markdown: what the readers of a pull request get to see."""

import json
import re
from pathlib import Path

from tamirhane.store import Store
from tamirhane.web.note import CHECKS, evidence_note
from tamirhane.web.views import evidence
from tests.test_web_views import Play, report

RECORDS = Path(__file__).parents[1] / "data" / "kayitlar"


def note_of(play: Play) -> str:
    return evidence_note(evidence(play.store.job(play.job_id), play.store.events(play.job_id, limit=-1)))


def delivered(tmp_path, *, summary="Read the key.", reasons="Fine.", mode="team", **example) -> Play:
    play = Play(tmp_path, mode=mode)
    if mode != "solo":
        play.add("gate", "gate", stage="full", attempt=1, report=report(), diff="--- a\n", summary=summary)
    play.add("coder" if mode == "team" else "solo", "patch", kind="fix", diff="--- a\n")
    if mode == "team":
        play.add("reviewer", "review", round=1, verdict="approve", reasons=reasons)
    if example:
        play.add("system", "example", **{"steps": [], "error": "", **example})
    return play.state("awaiting_approval").state("approved")


def test_the_note_of_a_real_job_states_what_the_gate_saw(tmp_path):
    store = Store(tmp_path / "events.db")
    store.import_job(json.loads((RECORDS / "54951c0aeb.json").read_text(encoding="utf-8")))
    note = evidence_note(evidence(store.job("54951c0aeb"), store.events("54951c0aeb", limit=-1)))
    assert note.startswith("## Fix non-ASCII digit handling in `parse_day()` (#1595)\n")
    for row in ("| Değişiklik temiz | geçti | onarım 1, test 1 dosyaya dokunuyor |",
                "| Test hatayı yakalıyor | geçti | yeni testlerden 3 tanesi onarımsız kodda kaldı |",
                "| Onarımla geçiyor | geçti | 2 koşu |",
                "| Onarım geri alınınca yine kalıyor | geçti | |",
                "| Öbür testler bozulmadı | geçti | önceden geçen 1801 test yeniden koşuldu |"):
        assert row in note
    assert "test_parse_day_non_decimal_digit_is_not_a_weekday[w\\xb2]" in note
    assert "> Cause: parse_day() in loguru/_string_parsers.py guarded" in note and "> The fix replaces str.isdigit()" in note
    assert "  önce : ValueError: invalid literal for int() with base 10: '²'" in note
    assert "`54951c0aeb`" in note and "`089ab3674c" in note and "claude-haiku" in note
    assert "<veri>" not in note and "70 passed in" not in note  # facts, not the logs of the machine it ran on
    assert note == (RECORDS.parents[1] / "docs" / "kanit" / "kanit-ozeti-ornegi.md").read_text(encoding="utf-8")  # the one the README links to


def test_a_models_words_are_quoted_and_call_nobody(tmp_path):
    note = note_of(delivered(tmp_path, summary="Thanks @maintainer, see `@decorator`.\n\n# Big title", reasons="cc @team/core"))
    assert "> Thanks @<!-- -->maintainer, see `@decorator`.\n>\n> # Big title\n" in note
    assert "> cc @<!-- -->team/core" in note
    assert "\n# Big title" not in note


def test_the_reports_example_travels_along_with_its_warning(tmp_path):
    step = {"code": "parse('```')", "before": "1\n", "after": "Error: no\n", "changed": True, "broke": True}
    note = note_of(delivered(tmp_path, steps=[step]))
    assert "````text\nparse('```')\n  önce : 1\n  sonra: Error: no\n         (önce çalışıyordu, şimdi hata veriyor)\n````" in note
    assert "**Dikkat:** örneğin 1 satırı onarımdan önce çalışıyordu, şimdi hata veriyor." in note
    assert "Kaydın kendi örneği" not in note_of(delivered(tmp_path / "b"))


def test_a_single_agents_change_says_that_there_is_no_evidence(tmp_path):
    note = note_of(delivered(tmp_path, mode="solo"))
    assert "Bu değişikliğin arkasında kanıt yok" in note and "| Değişiklik temiz" not in note


def test_the_note_says_who_wrote_the_test_when_one_agent_wrote_everything(tmp_path):
    note = note_of(delivered(tmp_path, mode="solo+gate"))
    assert "| Test hatayı yakalıyor | geçti |" in note and "Testi de onarımı da aynı ajan yazdı; gözden geçiren olmadı." in note
    assert "aynı ajan" not in note_of(delivered(tmp_path / "team"))


def test_the_note_names_the_checks_as_the_page_does():
    labels = (Path(__file__).parents[1] / "tamirhane" / "web" / "static" / "labels.js").read_text(encoding="utf-8")
    for check_id, name in CHECKS.items():
        assert f'{check_id}: {{name: "{name}"' in labels


def test_the_page_has_words_for_every_note_the_flow_leaves():
    package = RECORDS.parents[1] / "tamirhane"
    codes = set(re.findall(r'"note", {"code": "(\w+)"', (package / "orchestrator.py").read_text(encoding="utf-8")))
    page = (package / "web" / "static" / "backstage.js").read_text(encoding="utf-8")
    assert "no_plan" in codes and not [code for code in sorted(codes) if f"  {code}: " not in page]


def test_an_objection_of_the_second_eye_travels_along(tmp_path):
    play = delivered(tmp_path)
    look = {"model": "other", "verdict": "objects", "tests": ["t::a", "t::b"], "failing": ["t::b"], "test_diff": "", "log": "", "reason": "", "seconds": 1.0}
    assert "İkinci göz" not in note_of(play)
    play.add("second", "second_eye", **look)
    note = note_of(play)
    assert "### İkinci göz" in note and "`other`" in note and "**Dikkat:**" in note and "```text\nt::b\n```" in note
    play.add("second", "second_eye", **{**look, "verdict": "agrees", "failing": []})
    assert "**Dikkat:**" not in note_of(play) and "2 test bu onarımla da geçti" in note_of(play)
    play.add("second", "second_eye", **{**look, "verdict": "none", "tests": [], "failing": [], "reason": "gave up"})
    assert "yanıt çıkmadı" in note_of(play) and "gave up" not in note_of(play)  # a model's words, and they are on the page


def test_the_note_says_when_a_test_that_was_there_has_changed(tmp_path):
    play = delivered(tmp_path)
    assert "var olan testlerden" not in note_of(play)
    diff = "diff --git a/t.py b/t.py\n--- a/t.py\n+++ b/t.py\n@@ -1 +1 @@\n-    assert f(1) == 2\n+    assert f(1) == 3\n"
    play.add("system", "patch", kind="test", diff=diff, files=["t.py"], revised=True)
    assert "**Dikkat:** Test değişikliği var olan testlerden 1 satırı değiştiriyor ya da siliyor (`t.py`)." in note_of(play)
