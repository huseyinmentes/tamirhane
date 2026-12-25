"""The bug report's own example, played on the code before the fix and after it.

The gate shows that a test and a fix belong together. It cannot show that the test says what the report says: an
author who misreads the report writes a wrong test, and a fix that follows it passes all five checks. So the evidence
page also shows what the example in the report did before the change and what it does now. The reviewer reads the same
answers, and an agent that works alone gets its work back once when one of them stands out. No model is asked and
nothing is judged here: holding the answers against the report is left to whoever reads them.

Python and JavaScript have a player, which runs the example one statement at a time. For any other language the recipe
can have every code block that is a whole program run as it stands; what it printed is then its answer.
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
from tamirhane.sandbox import ExecResult, Mount
from tamirhane.testrun import BUILD_FAILED_EXIT
from tamirhane.text import lines_of
from tamirhane.tree import Tree, temp_tree
from tamirhane.workspace import clip

PLAYERS = Path(__file__).parent / "players"
PLAYER = {"python": ("python.py", "example.py"), "javascript": ("javascript.cjs", "example.mjs")}  # by the recipe's language
FOLDER = ".tamirhane"  # where the player and the example are put, in a copy of the repository that is thrown away
MARK = "TAMIRHANE-STEP "
TIMEOUT_S = 60
ANSWER_CHARS = 1_200  # most of one answer that a role reads

_FENCE = re.compile(r"^( *)(`{3,}|~{3,}) *([\w+-]*)[^`]*$")
_RESTLESS = re.compile(r"0x[0-9a-fA-F]+|(?:\d{4}-\d\d-\d\d[ T])?\d\d:\d\d:\d\d(?:[.,]\d+)?")  # another one on every run: addresses, clock times
_EXPECTED = re.compile(r"\bexpected\b[^:\n]*:(.*)", re.I | re.S)  # what a report writes in a comment beside the statement
_CONTROL = re.compile(r"[\x00-\x08\x0b-\x1f\x7f]")  # shown as text: an escape sequence in the answer is what the reader has to see
_ESCAPE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|[ntrf])")


def example_blocks(statement: str, fences: Sequence[str]) -> list[str]:
    """The report's code blocks in one of these languages."""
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
    return blocks


def _parts(recipe: Recipe, statement: str) -> list[str]:
    """What is run one after the other: all code as one example for the player, or every block that is a whole program."""
    blocks = example_blocks(statement, recipe.example_fences) if recipe.example_run else []
    if recipe.example_program:
        return [block for block in blocks if recipe.example_program_has in block]
    return ["\n".join(blocks)] if blocks and recipe.language in PLAYER else []


def read_steps(output: str) -> list[dict]:
    """The players' answers: one statement and what it said per line."""
    steps = []
    for line in lines_of(output):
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


def _bare(text: str) -> str:
    """A value without its dress: quotes, escapes, white space and the marks that make a line a comment."""
    text = re.sub(r"(?m)^\s*(?://|#)", "", text)
    text = _ESCAPE.sub(lambda m: chr(int(m[1] or m[2], 16)) if m[1] or m[2] else "", text)
    return re.sub(r"[\s'\"`\\]", "", text)


def missed(step: dict) -> bool:
    """The report says beside this statement what it expects, and the answer is still the old one, which is not that."""
    wanted = _EXPECTED.search(step["code"])
    if not wanted or step["changed"] or step["after"] is None:
        return False
    answer, wanted = _bare(step["after"]), _bare(wanted[1])
    return answer not in wanted if answer else bool(wanted)


def _run(rt: Runtime, recipe: Recipe, base_commit: str, tree: Tree, command: str) -> ExecResult:
    rt.sandbox.prepare_dir(tree.path)
    if recipe.build_commands:
        command = f"( {' && '.join(recipe.build_commands)} ) > /tmp/build.log 2>&1 || {{ cat /tmp/build.log; exit {BUILD_FAILED_EXIT}; }}; {command}"
    return rt.sandbox.run(recipe.image, command, mounts=[Mount(tree.path, "/work"), *rt.envs.mounts(recipe, base_commit)],
                          env=recipe.test_env, timeout_s=TIMEOUT_S)


def _not_built(recipe: Recipe, result: ExecResult) -> bool:
    return bool(recipe.build_commands) and result.exit_code == BUILD_FAILED_EXIT


def _play(rt: Runtime, recipe: Recipe, base_commit: str, tree: Tree, code: str) -> tuple[list[dict], str]:
    """What every statement of the example said on this tree, and why there is no (full) answer ("" when there is)."""
    player, file = PLAYER[recipe.language]
    shutil.copyfile(PLAYERS / player, tree.path / FOLDER / player)
    (tree.path / FOLDER / file).write_text(code, encoding="utf-8")
    result = _run(rt, recipe, base_commit, tree, f"{recipe.example_run} {FOLDER}/{player} {FOLDER}/{file}")
    steps = read_steps(result.output)
    if result.timed_out:
        return steps, "timeout"
    if _not_built(recipe, result) and not steps:
        return steps, "build_failed"
    return steps, "" if steps else "no_answer"


def _run_programs(rt: Runtime, recipe: Recipe, base_commit: str, tree: Tree, programs: Sequence[str]) -> tuple[list[dict], str]:
    """What each program said on this tree. One that fails or never ends has answered too: that may be the very bug."""
    steps = []
    for code in programs:
        (tree.path / FOLDER / recipe.example_program).write_text(code, encoding="utf-8")
        result = _run(rt, recipe, base_commit, tree, f"{recipe.example_run} {FOLDER}/{recipe.example_program}")
        if _not_built(recipe, result):
            return steps, "build_failed"
        said = _CONTROL.sub(lambda m: f"\\x{ord(m[0]):02x}", result.output)
        if result.timed_out:
            said = "\n".join(filter(None, [said.rstrip("\n"), f"It did not end: stopped after {TIMEOUT_S} s.\n"]))
        elif result.exit_code and not said.strip():
            said = f"exit code {result.exit_code}\n"
        steps.append({"code": code.strip("\n"), "said": said, "raised": result.timed_out or result.exit_code != 0})
    return steps, ""


def before_and_after(rt: Runtime, recipe: Recipe, base_commit: str, statement: str, fix_patch: str) -> dict | None:
    """The report's example on the code without the fix and with it; None when there is no example that can be played."""
    parts = _parts(recipe, statement)
    if not parts:
        return None
    sides = []
    for patch in ("", fix_patch):
        with temp_tree(rt.cache, recipe, base_commit, rt.settings) as tree:
            if patch:
                tree.apply(patch)
            (tree.path / FOLDER).mkdir()
            sides.append(_run_programs(rt, recipe, base_commit, tree, parts) if recipe.example_program else _play(rt, recipe, base_commit, tree, parts[0]))
    (before, trouble_before), (after, trouble_after) = sides
    return {"steps": pair(before, after), "error": trouble_after or trouble_before} | ({"programs": True} if recipe.example_program else {})


def _answer(text: str | None) -> str:
    if text is None:
        return "buraya gelinmedi"
    return (text.strip() or "hatasız koştu, çıktı vermedi").replace("\n", "\n         ")  # under its label


def in_words(steps: Sequence[dict]) -> str:
    """The example as plain text: every statement with its answer before the fix and after it."""
    told = []
    for step in steps:
        after = "aynı kaldı" if step["before"] == step["after"] else _answer(step["after"])
        mark = "\n         (önce çalışıyordu, şimdi hata veriyor)" if step["broke"] else "\n         (kayıt burada başka bir yanıt bekliyor)" if missed(step) else ""
        told.append(f"{step['code']}\n  önce : {_answer(step['before'])}\n  sonra: {after}{mark}")
    return "\n\n".join(told)


def _nothing_changed(shown: dict) -> bool:
    """Half an answer is no sign of that."""
    return bool(shown["steps"]) and not shown["error"] and not any(step["changed"] for step in shown["steps"])


def warning(shown: dict) -> str:
    """What the reader should look at first; "" when nothing stands out."""
    part = "program" if shown.get("programs") else "satır"
    if worse := sum(step["broke"] for step in shown["steps"]):
        return f"örneğin {worse} {part}ı onarımdan önce çalışıyordu, şimdi hata veriyor. Kayıt bunu istemiyorsa onarım yanlıştır; testler geçse de."
    if _nothing_changed(shown):
        return "örneğin hiçbir yanıtı değişmedi (saatler ve bellek adresleri dışında). Onarım, kaydın anlattığı hataya dokunmuyor olabilir ya da o hata bu kodda zaten yoktur."
    if old := sum(map(missed, shown["steps"])):
        return f"örneğin {old} {part}ında kayıt başka bir yanıt bekliyor, onarımdan sonra da eskisi geliyor. Onarım eksik olabilir; testler geçse de."
    return ""


def stands_out(shown: dict) -> bool:
    return bool(warning(shown))


def told_to_a_role(shown: dict) -> str:
    """The answers as a model reads them, with what stands out about each; "" when the example said nothing."""
    parts = []
    for step in shown["steps"]:
        before, after = (("(not reached)" if text is None else clip(text.rstrip(), ANSWER_CHARS) or "(ran, no output)") for text in (step["before"], step["after"]))
        sign = ("-> This ran before the change and raises an error now. Unless the report asks for an error here, the fix is wrong.\n" if step["broke"]
                else "-> The report expects something else here, and this is still the old answer.\n" if missed(step) else "")
        parts.append(f"{step['code']}\nbefore: {before}\nafter:  {'the same' if step['before'] == step['after'] else after}\n{sign}")
    if _nothing_changed(shown):
        parts.append("-> No answer changed (apart from clock times and addresses). The change may not touch what the report is about.\n")
    if parts and shown["error"]:
        parts.append(f"The example stopped before its end ({shown['error']}).\n")
    return "\n".join(parts)
