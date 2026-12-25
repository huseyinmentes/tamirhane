"""What lay in the tree of a job that ran into its turn limit? No model is used.

    python docs/kanit/tur-siniri/oynat.py [koşu klasörü]

Takes every stuck job of a measurement, repeats the file edits of its record on a fresh tree and asks: does the gate accept
what was there, do the maintainers' hidden tests accept its source part, and does its own test accept the maintainers' fix?
It also counts the commands that wrote a file under the tests and lost it with the sandbox's copy.
Writes `sonuc.json` next to itself. Needs Docker and the prepared recipes.

A record keeps the first 4,000 characters of an argument. An edit that was longer cannot be repeated: such a job gets no answers.
"""

import json
import sys
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tamirhane.bench import last_rows
from tamirhane.exam import build_cases
from tamirhane.runtime import Runtime, build_runtime
from tamirhane.tasks import Task, load_tasks
from tamirhane.tools import LOGGED_CHARS, TOOLS
from tamirhane.tree import temp_tree
from tamirhane.workspace import Workspace

HERE = Path(__file__).parent
ROOT = HERE.parents[2]
LOST = "that copy is gone: "  # how a command's answer names the files that were thrown away


def lost_test_files(events: list[dict], recipe) -> int:
    """The commands that left a new or changed file under the tests and lost it."""
    said = [e["data"]["text"].partition(LOST)[2].partition(". The next command")[0] for e in events
            if e["kind"] == "tool_result" and e["data"]["tool"] == "run_command"]
    return sum(any(recipe.is_test_path(name.rpartition(" (")[0]) and not name.endswith("(deleted)") for name in names.split(", ")) for names in said if names)


def replay(rt: Runtime, task: Task, row: dict, events: list[dict]) -> dict:
    recipe = rt.recipe(task.recipe)
    calls = [e for e in events if e["kind"] == "tool_call"]
    answers = [e for e in events if e["kind"] == "tool_result"]
    edits = [(c["data"]["tool"], c["data"]["args"]) for c, a in zip(calls, answers, strict=True)
             if TOOLS[c["data"]["tool"]].writes and a["data"]["ok"]]
    found = {"task": task.id, "arm": row["mode"], "job": row["job"], "role": calls[-1]["role"], "detail": row["detail"], "edits": len(edits),
             "cut": sum(any(isinstance(value, str) and len(value) > LOGGED_CHARS for value in args.values()) for _, args in edits),
             "lost_test_files": lost_test_files(events, recipe), "tests": [], "source": [], "gate": None, "hidden_tests": None, "own_test": None}
    if found["cut"]:
        return found
    with temp_tree(rt.cache, recipe, task.base_commit, rt.settings) as tree:
        workspace = Workspace(tree, recipe, task.base_commit, rt)
        for tool, args in edits:
            getattr(workspace, tool)(**args)
        for path in tree.changed_files():
            found["tests" if recipe.is_test_path(path) else "source"].append(path)
        test_patch, fix_patch = (tree.diff(found[part]) if found[part] else "" for part in ("tests", "source"))
    if found["role"] == "test_author":  # the only check there is before a fix
        check, _ = rt.gate.check_repro(recipe, task.base_commit, test_patch)
        found["gate"] = {"check": check.id, "status": check.status, "reason": check.reason}
    else:
        report = rt.gate.evaluate(recipe, task.base_commit, test_patch, fix_patch).to_json()
        against = next((check for check in report["checks"] if check["status"] != "pass"), None)
        found["gate"] = {"check": against["id"], "status": against["status"], "reason": against["reason"]} if against else {"status": "pass"}
        if fix_patch:
            found["hidden_tests"] = rt.scorer.score(task, recipe, fix_patch).status
    if test_patch:
        (right,) = build_cases(task, recipe, rt.cache, rt.settings, kinds=("good",))
        report = rt.gate.evaluate(recipe, task.base_commit, test_patch, right.fix_patch).to_json()
        against = next((check for check in report["checks"] if check["status"] != "pass"), None)
        found["own_test"] = f"{against['id']}: {against['reason']}" if against else "right"
    return found


def main(folder: Path) -> None:
    rt = build_runtime()
    tasks = {task.id: task for task in load_tasks(ROOT / "data" / "tasks")}
    rows = last_rows(folder / "results.jsonl")
    lost = []
    with zipfile.ZipFile(folder / "kayitlar.zip") as records:
        events = {row["job"]: json.loads(records.read(f"{row['job']}.json"))["events"] for row in rows}
    for row in rows:
        if count := lost_test_files(events[row["job"]], rt.recipe(tasks[row["task"]].recipe)):
            lost.append({"task": row["task"], "arm": row["mode"], "job": row["job"], "state": row["state"], "commands": count})
    with ThreadPoolExecutor(3) as pool:
        stuck = list(pool.map(lambda row: replay(rt, tasks[row["task"]], row, events[row["job"]]), [row for row in rows if row["state"] == "stuck"]))
    for found in stuck:
        print(json.dumps(found, ensure_ascii=False))
    result = {"runs": len(rows), "lost_test_files": lost, "stuck": stuck}
    (HERE / "sonuc.json").write_text(json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "runs" / "claude-haiku-4-5")
