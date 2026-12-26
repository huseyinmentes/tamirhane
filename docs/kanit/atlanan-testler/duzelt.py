"""Writes the verdicts of `sonuc.json` into the results of the measurements and renews their summaries.

A run whose patch breaks a test the scorer had skipped becomes "unresolved"; the row keeps what it said before
under `rescored`. Run it from the root of the repository; a second run changes nothing.
"""

import json
from pathlib import Path

from tamirhane.bench import last_rows, render_markdown, summarize

HERE = Path(__file__).parent
found = json.loads((HERE / "sonuc.json").read_text(encoding="utf-8"))
wrong: dict[str, dict[str, dict]] = {}
for use in found["uses"]:
    broken = found["patches"][use["patch"]]["broken"]
    if broken and use["part"] != "patch":
        wrong.setdefault(use["run"], {}).setdefault(use["job"], {})[use["part"]] = broken

for run, jobs in wrong.items():
    results = Path(run) / "results.jsonl"
    lines = []
    for text in results.read_text(encoding="utf-8").splitlines():
        row = json.loads(text)
        parts = jobs.get(row.get("job"))
        if parts and "rescored" not in row:
            row["rescored"] = {"was": {part: row[part]["status"] for part in parts}, "broken": sorted(set().union(*parts.values()))}
            for part in parts:
                row[part] = {"status": "unresolved", "resolved": False}
            text = json.dumps(row, ensure_ascii=False)
        lines.append(text)
    results.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if (Path(run) / "summary.json").exists():
        order = list(json.loads((Path(run) / "summary.json").read_text(encoding="utf-8"))["arms"])
        rows = sorted(last_rows(results), key=lambda row: order.index(row["arm"]))
        summary = summarize(rows)
        (Path(run) / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
        (Path(run) / "summary.md").write_text(render_markdown({"rows": rows, "summary": summary}), encoding="utf-8")
    print(run, ", ".join(jobs))
