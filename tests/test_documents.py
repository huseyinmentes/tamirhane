"""The numbers in README.md and docs/olcumler.md are those of the result files. A measurement that is run again fails here until they are rewritten."""

import json
import re
from pathlib import Path
from statistics import median

import pytest

from tamirhane.bench import last_rows
from tamirhane.exam import CASE_KINDS

ROOT = Path(__file__).parents[1]
RUNS = ROOT / "data" / "runs"
README = (ROOT / "README.md").read_text(encoding="utf-8")
DETAILS = (ROOT / "docs" / "olcumler.md").read_text(encoding="utf-8")
MODES = {"solo": "tek ajan", "solo+gate": "tek ajan + kapı", "team": "ekip + kapı"}
MODELS = {"claude-haiku-4-5": "Haiku 4.5", "claude-haiku": "Haiku 5.5"}
ARMS = [(model, mode) for model in MODELS for mode in MODES]


def rows_of(folder: str, mode: str) -> list[dict]:
    rows = [row for row in last_rows(RUNS / folder / "results.jsonl") if row["mode"] == mode]
    assert len(rows) == 20 and not any(row["error"] for row in rows)
    return rows


def right(scores: list[dict | None]) -> str:
    judged = [score for score in scores if score and score.get("resolved") is not None]
    return f"{sum(score['resolved'] for score in judged)}/{len(judged)}"


def time_of(rows: list[dict]) -> str:
    seconds = round(median(row["seconds"] for row in rows))
    return f"{seconds // 60} dk {seconds % 60} sn" if seconds >= 60 else f"{seconds} sn"


def line(model: str, mode: str, *cells: object) -> str:
    return " | ".join([f"| **{MODELS[model]}**, {MODES[mode]}", *map(str, cells)]) + " |"


def outcome(folder: str, model: str, mode: str) -> str:
    rows = rows_of(folder, mode)
    done = [row for row in rows if row["state"] == "awaiting_approval"]
    good = sum(row["final"]["resolved"] for row in done)
    proven = f"{sum(row['proof']['verdict'] == 'pass' for row in done)}/{len(done)} \\*" if mode == "solo" else f"{len(done)}/{len(done)}"
    price = f"{sum(row['usage']['cost_usd'] for row in rows):.2f} USD".replace(".", ",")
    return line(model, mode, right([row["first"] for row in rows]), good, len(done) - good, len(rows) - len(done), proven, time_of(rows), price)


def stale(folder: str, model: str, mode: str) -> str:
    rows = rows_of(folder, mode)
    done = [row for row in rows if row["state"] == "awaiting_approval"]
    changed = sum(row["final"]["status"] == "changed_anyway" for row in done)
    left = sum("işi bıraktı" in row["detail"].split(":")[0] for row in rows if row["state"] == "stuck")
    return line(model, mode, changed, len(done) - changed, left, len(rows) - len(done) - left, time_of(rows))


@pytest.mark.parametrize("model, mode", ARMS)
def test_the_tables_show_what_was_measured_with_the_delivered_code(model, mode):
    told = outcome(f"{model}-son", model, mode)
    assert told in README and told in DETAILS
    told = stale(f"{model}-bayat-son", model, mode)
    assert told in README and told in DETAILS


@pytest.mark.parametrize("model, mode", ARMS)
def test_the_earlier_measurement_stands_beside_it(model, mode):
    assert outcome(model, model, mode) in DETAILS and stale(f"{model}-bayat", model, mode) in DETAILS


def test_how_many_jobs_ended_otherwise_is_told():
    told = []
    for model in MODELS:
        before, after = ({(row["task"], row["mode"]): (row["state"], (row["final"] or {}).get("resolved")) for row in last_rows(RUNS / folder / "results.jsonl")}
                         for folder in (model, f"{model}-son"))
        assert before.keys() == after.keys()
        told.append(sum(before[key] != after[key] for key in before))
    assert re.findall(r"60 işin (\d+)", DETAILS) == [str(times) for times in told]


def test_the_exam_and_the_drill_are_told_as_they_ended():
    exam = json.loads((ROOT / "data" / "exam" / "result.json").read_text(encoding="utf-8"))["summary"]
    assert exam["true_accept"] + exam["true_reject"] == exam["decisions"] == 20 * len(CASE_KINDS) == 100
    assert "100 durum" in README and "100 kararın 100'ü doğru" in DETAILS


@pytest.mark.parametrize("path", sorted([*ROOT.glob("*.md"), *(ROOT / "docs").rglob("*.md")]), ids=lambda path: str(path.relative_to(ROOT)))
def test_no_link_inside_the_repository_is_broken(path):
    text = re.sub(r"```.*?```", "", path.read_text(encoding="utf-8"), flags=re.DOTALL)
    for target in re.findall(r"\]\((?!https?:|mailto:)([^)\s]+)\)", text):
        name, _, anchor = target.partition("#")
        file = (path.parent / name).resolve() if name else path
        assert file.exists(), target
        if anchor and file.suffix == ".md":
            headings = re.findall(r"^#+ (.+)$", file.read_text(encoding="utf-8"), re.MULTILINE)
            slugs = {re.sub(r"[^\w\- ]", "", re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", h).lower()).replace(" ", "-") for h in headings}
            assert anchor in slugs, target
