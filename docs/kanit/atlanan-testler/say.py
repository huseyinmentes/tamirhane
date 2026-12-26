"""Do patches the measurements called right break a hidden test the scorer had skipped? No model is called.

Until 26 December the scorer looked at the tests that had to turn green and at those that existed before. A test that
came with the maintainer's fix and passes before it as well ("this must stay as it is") was in neither list.
For every task this lists such tests; every distinct patch that was scored as right is run against them, and the
maintainer's own fix and the untouched code as well. A test counts as broken when it fails twice.

    .venv/bin/python docs/kanit/atlanan-testler/say.py          # from the root of the repository, with Docker
"""

import hashlib
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from tamirhane.runtime import build_runtime
from tamirhane.tasks import load_tasks
from tamirhane.tree import temp_tree

OUT = Path(__file__).with_name("sonuc.json")
ONCE = "docs/kanit/arac-kusurlari/once"
SETS = {
    "data/tasks": ["data/runs/claude-haiku-4-5-son", "data/runs/claude-haiku-son", "data/runs/claude-haiku-4-5", "data/runs/claude-haiku",
                   *(f"{ONCE}/{name}" for name in ("claude-haiku", "claude-haiku-4-5", "gemini-3.1-flash-lite", "gemini-flash-lite"))],
    "docs/kanit/ucuncu-dil/tasks": ["docs/kanit/ucuncu-dil/runs/claude-haiku", "docs/kanit/ucuncu-dil/runs/claude-haiku-4-5"],
}

rt = build_runtime()
scorer = rt.scorer
tasks = {task.id: task for folder in SETS for task in load_tasks(Path(folder))}


def skipped_tests(task) -> list[str]:
    recipe = rt.recipe(task.recipe)
    before = scorer.baselines.get(recipe, task.base_commit)
    after = scorer.reference(task, recipe)
    return sorted(after.passed - before.results.keys() - set(task.fail_to_pass))


def broken(task, skipped: list[str], patch: str | None) -> dict:
    """`patch` None is the maintainer's own fix, "" the untouched code."""
    recipe = rt.recipe(task.recipe)
    left = skipped
    for _ in range(2):
        with temp_tree(scorer.cache, recipe, task.base_commit, scorer.settings) as tree:
            if patch != "":
                tree.apply(task.fix_patch(scorer.cache, recipe) if patch is None else patch)
            scorer._put_hidden_tests(tree, task, recipe)
            run = scorer.runner.run(recipe, tree, task.base_commit, files=recipe.select_files(task.test_files), label="skipped")
        left = [test for test in left if run.results.get(test) != "pass"]
        if not left:
            break
    return {"task": task.id, "status": run.status, "broken": left}


with ThreadPoolExecutor(2) as pool:
    skipped = dict(zip(tasks, pool.map(skipped_tests, tasks.values())))

claims = []  # (run, arm, task, job, part, patch) of everything that was counted as right
for runs in SETS.values():
    for run in runs:
        with zipfile.ZipFile(Path(run) / "kayitlar.zip") as records:
            for text in (Path(run) / "results.jsonl").read_text(encoding="utf-8").splitlines():
                row = json.loads(text)
                if not skipped[row["task"]]:
                    continue
                events = json.loads(records.read(f"{row['job']}.json"))["events"]
                outcome = [event["data"] for event in events if event["kind"] == "outcome"][-1]
                for part, key in (("first", "first_fix_patch"), ("final", "fix_patch")):
                    was = (row.get("rescored") or {}).get("was", {}).get(part) or (row.get(part) or {}).get("status")
                    if was == "resolved":
                        claims.append((run, row["arm"], row["task"], row["job"], part, outcome[key].replace("<veri>", "/data")))
# The deliveries kept for the report's example: some come from runs that are not in the repository. Those of
# marked-a38c6c38 were moved to `yanlis` after this count; one lay there before, the scorer had refused it itself.
for file in sorted(Path("docs/kanit/kaydin-ornegi").glob("*/*/*.patch")):
    task_id, arm, job = file.stem.split("--")
    if skipped[task_id] and (file.parent.name == "dogru" or (task_id == "marked-a38c6c38" and job != "acf42e724b")):
        claims.append((str(file.parents[1]), arm, task_id, job, "patch", file.read_text(encoding="utf-8")))


def named(claim) -> tuple[str, str]:
    task = tasks[claim[2]]
    patch, _ = scorer.source_part(task, rt.recipe(task.recipe), claim[5])
    return f"{task.id}:{hashlib.sha256(patch.encode()).hexdigest()[:12]}", patch


todo, uses = {}, []
with ThreadPoolExecutor(4) as pool:
    for claim, (name, patch) in zip(claims, pool.map(named, claims)):
        todo[name] = (tasks[claim[2]], patch)
        uses.append({**dict(zip(("run", "arm", "task", "job", "part"), claim)), "patch": name})
for name, tests in skipped.items():
    if tests:
        todo[f"{name}:bakimci"] = (tasks[name], None)
        todo[f"{name}:onarimsiz"] = (tasks[name], "")

with ThreadPoolExecutor(3) as pool:
    answers = dict(zip(todo, pool.map(lambda item: broken(item[0], skipped[item[0].id], item[1]), todo.values())))
OUT.write_text(json.dumps({"skipped": skipped, "patches": answers, "uses": uses}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
for name, answer in answers.items():
    if answer["broken"]:
        print(name, *answer["broken"], sep="\n    ")
