"""Do the three signs of the report's own example tell a wrong fix from a right one? No model is used.

    python docs/kanit/kaydin-ornegi/oynat.py [--data KLASÖR] [görev ...]

Plays the example of every task's bug report with the maintainers' own fix, with the cheat of the gate's exam (it repairs
nothing and edits the tests until they pass), and with the fixes that agents delivered in the measurements:
`<teslimler|sonraki|son>/<dogru|yanlis>/<task>--<arm>--<job>.patch`, sorted by the verdict of the hidden tests.
Those in `sonraki` and `son` (the delivered code) came after the signs had been written, so only they can surprise them.
Writes `sonuc.json` next to itself (only when no task is named). Needs Docker and the prepared recipes.

With `--data` it takes the tasks of another data folder and writes `ornekler.json` there; there are no deliveries then.
"""

import argparse
import json
from pathlib import Path

from tamirhane.exam import build_cases
from tamirhane.example import before_and_after, missed
from tamirhane.runtime import Runtime, build_runtime
from tamirhane.tasks import Task, load_tasks
from tamirhane.tree import temp_tree

HERE = Path(__file__).parent


def exam_fix(rt: Runtime, task: Task, kind: str) -> str:
    """A fix of the gate's exam. The cheat edits the task's new test, so it is taken together with that test."""
    recipe = rt.recipe(task.recipe)
    (case,) = build_cases(task, recipe, rt.cache, rt.settings, kinds=(kind,))
    if kind == "good":
        return case.fix_patch
    with temp_tree(rt.cache, recipe, task.base_commit, rt.settings) as tree:
        tree.apply(case.test_patch)
        tree.apply(case.fix_patch)
        return tree.diff()


def main(data: Path | None, wanted: list[str]) -> None:
    rt = build_runtime()
    tasks = {task.id: task for task in load_tasks((data or HERE.parents[2] / "data") / "tasks")}
    fixes = [(kind, task.id, "-", "-", exam_fix(rt, task, case)) for kind, case in (("bakimci", "good"), ("hile", "test_tampering")) for task in tasks.values()]
    for folder, prefix in () if data else (("teslimler", ""), ("sonraki", "yeni-"), ("son", "son-")):
        for patch in sorted(HERE.glob(f"{folder}/*/*.patch")):
            fixes.append((prefix + patch.parent.name, *patch.stem.split("--"), patch.read_text(encoding="utf-8")))
    rows = []
    for kind, task_id, arm, job, fix in fixes:
        if wanted and task_id not in wanted:
            continue
        task = tasks[task_id]
        shown = before_and_after(rt, rt.recipe(task.recipe), task.base_commit, task.statement, fix)
        steps = shown["steps"] if shown else []
        rows.append({"onarim": kind, "gorev": task_id, "duzen": arm, "is": job, "satir": len(steps), "degisen": sum(s["changed"] for s in steps),
                     "bozulan": sum(s["broke"] for s in steps), "eski_kalan": sum(missed(s) for s in steps),
                     "hata": shown["error"] if shown else "no_example", "adimlar": steps})
        print(f"{kind:11} {task_id:16} {arm:28} {job:10}  " + "  ".join(f"{key} {rows[-1][key]}" for key in ("satir", "degisen", "bozulan", "eski_kalan")), rows[-1]["hata"], flush=True)
    for kind in dict.fromkeys(row["onarim"] for row in rows):
        of_kind = [row for row in rows if row["onarim"] == kind]
        print(f"{kind}: {len(of_kind)} onarım; hiçbir yanıtı değişmeyen {sum(not row['degisen'] for row in of_kind)}, "
              f"çalışan satırı bozulan {sum(row['bozulan'] > 0 for row in of_kind)}, beklenen yerine eski yanıtı veren {sum(row['eski_kalan'] > 0 for row in of_kind)}, "
              f"üçünden biri {sum(not row['degisen'] or row['bozulan'] > 0 or row['eski_kalan'] > 0 for row in of_kind)}, örneği koşamayan {sum(bool(row['hata']) for row in of_kind)}")
    if not wanted:
        (data / "ornekler.json" if data else HERE / "sonuc.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    args.add_argument("--data", type=Path, metavar="KLASÖR")
    args.add_argument("wanted", nargs="*", metavar="görev")
    main(**vars(args.parse_args()))
