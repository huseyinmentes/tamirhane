"""Where did the time of the measured jobs go? Counts from the records, runs nothing and asks no model.

    python docs/kanit/sure/say.py [measurement ...]

Reads `data/runs/<measurement>/` and prints a Markdown table: the minutes of all jobs of an arm, split into the
model's answers, the tests and commands that the agents asked for, and the gate. The job page shows the same split
for one job (`tamirhane/web/views.py`, `time_spent`).

The last column is an estimate: what the gate would have taken if its four short runs had gone side by side.
"""

import json
import sys
import zipfile
from collections import Counter, defaultdict
from pathlib import Path

from tamirhane.bench import last_rows
from tamirhane.records import ARCHIVE
from tamirhane.store import Event
from tamirhane.web.views import time_spent

RUNS = Path(__file__).parents[3] / "data" / "runs"
MODES = {"solo": "tek ajan", "solo+gate": "tek ajan, kapılı", "team": "ekip"}


def saved_side_by_side(report: dict) -> float:
    """Seconds between running the gate's short runs one after another and running them at once."""
    details = {check["id"]: check["details"] for check in report["checks"]}
    short = [run["duration_s"] for run in details["passes_with_fix"].get("runs", [])]
    short += [details[check]["duration_s"] for check in ("fails_before", "fails_when_reverted") if "duration_s" in details[check]]
    return sum(short) - max(short, default=0.0)


def main(names: list[str]) -> None:
    print("| Ölçüm | Düzen | İş | Toplam | Modelin yanıtı | Ajanların testleri ve komutları | Kapı | Kapının kısa koşuları yan yana olsaydı |")
    print("|---|---|---|---|---|---|---|---|")
    for name in names:
        rows = {row["job"]: row for row in last_rows(RUNS / name / "results.jsonl")}
        spent, saved, jobs = defaultdict(Counter), Counter(), Counter()
        with zipfile.ZipFile(RUNS / name / ARCHIVE) as archive:
            for entry in archive.namelist():
                record = json.loads(archive.read(entry))
                if record["job"]["id"] not in rows:
                    continue
                mode = rows[record["job"]["id"]]["mode"]
                events = [Event(number, record["job"]["id"], e["ts"], e["role"], e["kind"], e["data"]) for number, e in enumerate(record["events"])]
                jobs[mode] += 1
                spent[mode].update(time_spent(events))
                saved[mode] += sum(saved_side_by_side(e.data["report"]) for e in events if e.kind == "gate" and e.data["stage"] == "full")
        for mode in MODES:
            if not jobs[mode]:
                continue
            total = sum(spent[mode].values())
            model, runs, gate = (f"{spent[mode][part] / 60:.0f} dk (%{100 * spent[mode][part] / total:.0f})" for part in ("model", "runs", "gate"))
            less = f"%{100 * saved[mode] / total:.0f} kısa" if saved[mode] else "kapı yok"
            print(f"| `{name}` | {MODES[mode]} | {jobs[mode]} | {total / 60:.0f} dk | {model} | {runs} | {gate if spent[mode]['gate'] else 'kapı yok'} | {less} |")


if __name__ == "__main__":
    main(sys.argv[1:] or sorted(path.parent.name for path in RUNS.glob(f"*/{ARCHIVE}")))
