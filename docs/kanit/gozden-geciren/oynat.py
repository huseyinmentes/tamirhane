"""Was the reviewer right? The fixes of one task against the CommonMark reference implementation (Docker, no model).

    python docs/kanit/gozden-geciren/oynat.py

Every fix of `marked-68d3dc4f` renders the same 100,000 random emphasis runs. What counts is the difference to the unfixed
code: inputs that the fix repaired, and inputs that were right before and are wrong now. Writes `sonuc.json` next to itself.
"""
import json
import shutil
import zipfile
from pathlib import Path

from tamirhane.exam import build_cases
from tamirhane.runtime import build_runtime
from tamirhane.sandbox import Mount
from tamirhane.tasks import load_tasks
from tamirhane.tree import temp_tree

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
TASK, STOPPED = "marked-68d3dc4f", "33bfc6b77e"


def stopped_fixes() -> list[str]:
    """What the coder of the stopped job handed in, first and second time."""
    with zipfile.ZipFile(ROOT / "data" / "runs" / "claude-haiku" / "kayitlar.zip") as archive:
        events = json.loads(archive.read(f"{STOPPED}.json"))["events"]
    return [event["data"]["diff"] for event in events if event["kind"] == "patch" and event["data"]["kind"] == "fix"]


def main() -> None:
    rt = build_runtime()
    (task,) = [task for task in load_tasks(ROOT / "data" / "tasks") if task.id == TASK]
    recipe = rt.recipe(task.recipe)
    (maintainer,) = build_cases(task, recipe, rt.cache, rt.settings, kinds=("good",))

    def play(patch: str) -> tuple[list[str], set[int]]:
        with temp_tree(rt.cache, recipe, task.base_commit, rt.settings) as tree:
            if patch:
                tree.apply(patch)
            folder = tree.path / "kanit"
            folder.mkdir()
            shutil.copyfile(HERE / "karsilastir.mjs", folder / "karsilastir.mjs")
            rt.sandbox.prepare_dir(tree.path)
            result = rt.sandbox.run(recipe.image, f"{' && '.join(recipe.build_commands)} && node kanit/karsilastir.mjs kanit/sonuc.json",
                                    mounts=[Mount(tree.path, "/work"), *rt.envs.mounts(recipe, task.base_commit)], env=recipe.test_env, timeout_s=300)
            assert result.exit_code == 0, result.output[-2000:]
            said = json.loads((folder / "sonuc.json").read_text(encoding="utf-8"))
        return said["inputs"], set(said["wrong"])

    inputs, before = play("")
    fixes = [("bakımcı", maintainer.fix_patch)] + [(f"ekip, {STOPPED}, {n}. teslim", fix) for n, fix in enumerate(stopped_fixes(), 1)]
    for folder in ("teslimler", "sonraki"):
        for path in sorted((HERE.parent / "kaydin-ornegi" / folder).glob(f"*/{TASK}--*.patch")):
            fixes.append((f"{folder}/{path.parent.name}/{path.stem.split('--', 1)[1]}", path.read_text(encoding="utf-8")))
    rows, by_maintainer = [], None
    print(f"{len(inputs)} girdi; onarılmamış kod {len(before)} tanesinde yanlış")
    for name, fix in fixes:
        after = play(fix)[1]
        by_maintainer = by_maintainer or before - after  # the maintainers' own fix comes first
        broken = sorted((inputs[i] for i in after - before), key=lambda text: (len(text), text))
        rows.append({"onarim": name, "duzelen": len(before - after), "bakimcinin_duzelttiklerinden": len(by_maintainer - after),
                     "bozulan": len(broken), "bozulan_ornekler": list(dict.fromkeys(broken))[:5]})
        print(f"{name:60} düzelen {rows[-1]['duzelen']:4} (bakımcınınkilerden {rows[-1]['bakimcinin_duzelttiklerinden']:3})  bozulan {rows[-1]['bozulan']:3}  {rows[-1]['bozulan_ornekler'][:2]}", flush=True)
    (HERE / "sonuc.json").write_text(json.dumps({"girdi": len(inputs), "once_yanlis": len(before), "onarimlar": rows}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")


main()
