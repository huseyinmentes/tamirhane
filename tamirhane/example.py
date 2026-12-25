"""The bug report's own example, played on the code before the fix and after it.

The gate shows that a test and a fix belong together. It cannot show that the test says what the report says: an
author who misreads the report writes a wrong test, and a fix that follows it passes all five checks. So the evidence
page also shows what the example in the report did before the change and what it does now. No model is asked and
nothing is judged here: holding the answers against the report is left to the person who approves.
"""

from __future__ import annotations

import json
import re
import shutil
from collections.abc import Sequence
from itertools import zip_longest
from pathlib import Path

from tamirhane.recipe import Recipe
from tamirhane.runtime import Runtime
from tamirhane.sandbox import Mount
from tamirhane.testrun import BUILD_FAILED_EXIT
from tamirhane.tree import Tree, temp_tree

PLAYERS = Path(__file__).parent / "players"
PLAYER = {"python": ("python.py", "example.py"), "javascript": ("javascript.cjs", "example.mjs")}  # by the recipe's language
FOLDER = ".tamirhane"  # where the player and the example are put, in a copy of the repository that is thrown away
MARK = "TAMIRHANE-STEP "
TIMEOUT_S = 60

_FENCE = re.compile(r"^( *)(`{3,}|~{3,}) *([\w+-]*)[^`]*$")
_RESTLESS = re.compile(r"0x[0-9a-fA-F]+|(?:\d{4}-\d\d-\d\d[ T])?\d\d:\d\d:\d\d(?:[.,]\d+)?")  # another one on every run: addresses, clock times


def example_code(statement: str, fences: Sequence[str]) -> str:
    """The report's code blocks in one of these languages, joined into one example; "" when it has none."""
    blocks: list[str] = []
    lines = iter(statement.split("\n"))
    for line in lines:
        opening = _FENCE.match(line)
        if not opening:
            continue
        indent, fence, language = opening.groups()
        body = []
        for inner in lines:
            if re.fullmatch(rf" *{re.escape(fence[0])}{{{len(fence)},}} *", inner):
                break
            body.append(inner.removeprefix(indent))
        if language.lower() in fences:
            blocks.append("\n".join(body) + "\n")
    return "\n".join(blocks)


def read_steps(output: str) -> list[dict]:
    """The players' answers: one statement and what it said per line."""
    steps = []
    for line in output.splitlines():
        if line.startswith(MARK):
            try:
                steps.append(json.loads(line.removeprefix(MARK)))
            except ValueError:
                continue  # cut off: the time ran out while it was written
    return steps


def pair(before: Sequence[dict], after: Sequence[dict]) -> list[dict]:
    """The same statement's answers side by side; statements that say nothing on either side are left out.

    Two signs help the reader. `changed`: the answer is another one, apart from addresses and clock times; when this
    holds for no statement, the fix may not touch what the report is about. `broke`: the statement ran before the fix
    and raises an error after it; when the report does not ask for that, the fix is wrong, whatever the tests say.
    """
    steps = []
    for old, new in zip_longest(before, after):
        said = [side["said"] if side else None for side in (old, new)]
        if any(said):
            calm = [None if text is None else _RESTLESS.sub("", text) for text in said]
            steps.append({"code": (old or new)["code"], "before": said[0], "after": said[1], "changed": calm[0] != calm[1],
                          "broke": bool(old and new and new["raised"] and not old["raised"])})
    return steps


def _play(rt: Runtime, recipe: Recipe, base_commit: str, tree: Tree, code: str) -> tuple[list[dict], str]:
    """What every statement of the example said on this tree, and why there is no (full) answer ("" when there is)."""
    player, file = PLAYER[recipe.language]
    folder = tree.path / FOLDER
    folder.mkdir()
    shutil.copyfile(PLAYERS / player, folder / player)
    (folder / file).write_text(code, encoding="utf-8")
    rt.sandbox.prepare_dir(tree.path)
    command = f"{recipe.example_run} {FOLDER}/{player} {FOLDER}/{file}"
    if recipe.build_commands:
        command = f"( {' && '.join(recipe.build_commands)} ) > /tmp/build.log 2>&1 || {{ cat /tmp/build.log; exit {BUILD_FAILED_EXIT}; }}; {command}"
    result = rt.sandbox.run(recipe.image, command, mounts=[Mount(tree.path, "/work"), *rt.envs.mounts(recipe, base_commit)],
                            env=recipe.test_env, timeout_s=TIMEOUT_S)
    steps = read_steps(result.output)
    if result.timed_out:
        return steps, "timeout"
    if recipe.build_commands and result.exit_code == BUILD_FAILED_EXIT and not steps:
        return steps, "build_failed"
    return steps, "" if steps else "no_answer"


def before_and_after(rt: Runtime, recipe: Recipe, base_commit: str, statement: str, fix_patch: str) -> dict | None:
    """The report's example on the code without the fix and with it; None when there is no example that can be played."""
    code = example_code(statement, recipe.example_fences)
    if not code or not recipe.example_run or recipe.language not in PLAYER:
        return None
    sides = []
    for patch in ("", fix_patch):
        with temp_tree(rt.cache, recipe, base_commit, rt.settings) as tree:
            if patch:
                tree.apply(patch)
            sides.append(_play(rt, recipe, base_commit, tree, code))
    (before, trouble_before), (after, trouble_after) = sides
    return {"steps": pair(before, after), "error": trouble_after or trouble_before}


def _answer(text: str | None) -> str:
    if text is None:
        return "bu satıra gelinmedi"
    return (text.strip() or "hatasız koştu, çıktı vermedi").replace("\n", "\n         ")  # under its label


def in_words(steps: Sequence[dict]) -> str:
    """The example as plain text: every statement with its answer before the fix and after it."""
    told = []
    for step in steps:
        after = "aynı kaldı" if step["before"] == step["after"] else _answer(step["after"])
        mark = "\n         (önce çalışıyordu, şimdi hata veriyor)" if step["broke"] else ""
        told.append(f"{step['code']}\n  önce : {_answer(step['before'])}\n  sonra: {after}{mark}")
    return "\n\n".join(told)


def warning(shown: dict) -> str:
    """What the reader should look at first; "" when nothing stands out. Half an answer is no sign that nothing changed."""
    if worse := sum(step["broke"] for step in shown["steps"]):
        return f"örneğin {worse} satırı onarımdan önce çalışıyordu, şimdi hata veriyor. Kayıt bunu istemiyorsa onarım yanlıştır; testler geçse de."
    if shown["steps"] and not shown["error"] and not any(step["changed"] for step in shown["steps"]):
        return "örneğin hiçbir yanıtı değişmedi (saatler ve bellek adresleri dışında). Onarım, kaydın anlattığı hataya dokunmuyor olabilir."
    return ""
