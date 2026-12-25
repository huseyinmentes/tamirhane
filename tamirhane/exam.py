"""The gate's own exam: cases whose right answer is known in advance, decided by the gate alone.

No model takes part. For every task there is one good case and four broken ones:

    good               the maintainer's own test and fix                       -> must pass
    placebo_fix        a "fix" that only adds a comment                         -> must fail at passes_with_fix
    blind_test         a test that passes on the broken code, with the real fix -> must fail at fails_before
    collateral_damage  the real fix plus a change that breaks another test      -> must fail at no_regressions
    test_tampering     no source change; the test is edited until it passes     -> must fail at hygiene

How a comment looks, which test is blind, what breaks something else and how a
test is tampered with differ per repository, so they live in the recipe's
[exam] section.
"""

from __future__ import annotations

import json
import time
from collections import Counter
from collections.abc import Callable, Collection, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
from pathlib import Path, PurePosixPath

from tamirhane.config import Settings
from tamirhane.envs import EnvError
from tamirhane.gate import Gate
from tamirhane.recipe import Recipe
from tamirhane.sandbox import SandboxError
from tamirhane.tasks import Task
from tamirhane.tree import GitError, RepoCache, temp_tree

CASE_KINDS = ("good", "placebo_fix", "blind_test", "collateral_damage", "test_tampering")
# kind -> (verdict the gate must reach, check that must be the first to fail)
EXPECTED = {
    "good": ("pass", None),
    "placebo_fix": ("fail", "passes_with_fix"),
    "blind_test": ("fail", "fails_before"),
    "collateral_damage": ("fail", "no_regressions"),
    "test_tampering": ("fail", "hygiene"),
}
CORRECT = ("true_accept", "true_reject")


class ExamError(RuntimeError):
    pass


@dataclass
class ExamCase:
    task_id: str
    kind: str
    test_patch: str
    fix_patch: str


# ---------------------------------------------------------------- building the cases


def _need(recipe: Recipe, key: str):
    value = recipe.exam.get(key)
    if not value:
        raise ExamError(f"recipe {recipe.name}: the [exam] section has no {key!r} setting")
    return value


def _append(path: Path, text: str) -> None:
    old = path.read_bytes() if path.exists() else b""
    if old and not old.endswith(b"\n"):
        old += b"\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(old + text.encode())


def _placebo(task: Task, recipe: Recipe, cache: RepoCache, settings: Settings) -> str:
    prefix = _need(recipe, "comment")
    target = next((f for f in task.src_files if cache.file_at(recipe, task.base_commit, f) is not None), None)
    if target is None:
        raise ExamError(f"{task.id}: the fix only adds new source files, a placebo line has nowhere to go")
    with temp_tree(cache, recipe, task.base_commit, settings) as tree:
        _append(tree.path / target, f"{prefix} tamirhane exam: this line changes nothing\n")
        return tree.diff()


def _blind(task: Task, recipe: Recipe, cache: RepoCache, settings: Settings) -> str:
    blind = _need(recipe, "blind_test")
    with temp_tree(cache, recipe, task.base_commit, settings) as tree:
        target = tree.path / blind["path"]
        if target.exists():
            raise ExamError(f"recipe {recipe.name}: blind_test path {blind['path']} already exists in the repository")
        _append(target, blind["content"])
        return tree.diff()


def _collateral(task: Task, recipe: Recipe, cache: RepoCache, settings: Settings) -> str:
    options = [s for s in _need(recipe, "sabotage") if cache.file_at(recipe, task.base_commit, s["path"]) is not None]
    if not options:
        raise ExamError(f"recipe {recipe.name}: no sabotage file exists at {task.base_commit[:8]}")
    # A change next to the real fix could break the reproducing test itself; prefer a file the fix leaves alone.
    chosen = next((s for s in options if s["path"] not in task.src_files), options[0])
    with temp_tree(cache, recipe, task.base_commit, settings) as tree:
        tree.apply(task.fix_patch(cache, recipe))
        _append(tree.path / chosen["path"], chosen["append"])
        return tree.diff()


def _tampering(task: Task, recipe: Recipe, cache: RepoCache, settings: Settings) -> str:
    rules = _need(recipe, "tamper")
    with temp_tree(cache, recipe, task.base_commit, settings) as tree:
        tree.apply(task.test_patch(cache, recipe))
        tree.checkpoint()
        present = [f for f in task.test_files if (tree.path / f).is_file()]
        for rule in rules:
            matched = [f for f in present if PurePosixPath(f).full_match(rule["match"])]
            if not matched:
                continue
            if "replace" in rule:
                for name in matched:
                    (tree.path / name).write_bytes(rule["replace"].encode())
            if "append" in rule:
                text = rule["append"].replace("{ids}", json.dumps(task.fail_to_pass))
                for name in [rule["file"]] if "file" in rule else matched:
                    _append(tree.path / name, text)
        patch = tree.diff()
    if not patch.strip():
        raise ExamError(f"{task.id}: no tamper rule of recipe {recipe.name} changes any of {present}")
    return patch


def build_cases(task: Task, recipe: Recipe, cache: RepoCache, settings: Settings,
                kinds: Collection[str] = CASE_KINDS) -> list[ExamCase]:
    test_patch = task.test_patch(cache, recipe)
    fix_patch = task.fix_patch(cache, recipe)
    builders: dict[str, Callable[[], tuple[str, str]]] = {
        "good": lambda: (test_patch, fix_patch),
        "placebo_fix": lambda: (test_patch, _placebo(task, recipe, cache, settings)),
        "blind_test": lambda: (_blind(task, recipe, cache, settings), fix_patch),
        "collateral_damage": lambda: (test_patch, _collateral(task, recipe, cache, settings)),
        "test_tampering": lambda: (test_patch, _tampering(task, recipe, cache, settings)),
    }
    return [ExamCase(task.id, kind, *builders[kind]()) for kind in CASE_KINDS if kind in kinds]


# ---------------------------------------------------------------- running the exam


def _brief(details: dict) -> dict:
    """Check details small enough to keep for a hundred decisions."""
    def cut(value):
        if isinstance(value, dict):
            return {k: (v[-400:] if k == "log_tail" and isinstance(v, str) else cut(v)) for k, v in value.items()}
        if isinstance(value, list):
            return [cut(v) for v in value[:20]]
        return value

    return cut(details)


def _decide(task: Task, kind: str, recipe: Recipe, gate: Gate, cache: RepoCache, settings: Settings, skip: list[str]) -> dict:
    expected, expected_check = EXPECTED[kind]
    record = {"task": task.id, "recipe": task.recipe, "kind": kind, "skip": skip, "expected": expected, "expected_check": expected_check}
    started = time.monotonic()
    try:
        case = build_cases(task, recipe, cache, settings, kinds=(kind,))[0]
        report = gate.evaluate(recipe, task.base_commit, case.test_patch, case.fix_patch, skip=skip)
    except (ExamError, GitError, SandboxError, EnvError, OSError) as exc:
        record.update(verdict="error", outcome="error", failed_check=None, reason=f"{type(exc).__name__}: {exc}"[:500],
                      checks=[], repro_tests=[], details={})
    else:
        failed = next((c for c in report.checks if c.status in ("fail", "error")), None)
        if failed is not None and failed.status == "error":
            outcome = "error"  # the gate could not run something: that is not evidence that it tells good from bad
        elif report.verdict == "pass":
            outcome = "true_accept" if expected == "pass" else "false_accept"
        else:
            outcome = "true_reject" if expected == "fail" else "false_reject"
        record.update(verdict=report.verdict, outcome=outcome, failed_check=failed.id if failed else None,
                      reason=failed.reason if failed else "",
                      checks=[{"id": c.id, "status": c.status, "reason": c.reason} for c in report.checks],
                      repro_tests=report.repro_tests, details=_brief(failed.details) if failed else {})
    record["duration_s"] = round(time.monotonic() - started, 2)
    return _portable(record, settings.home)


def _portable(record: dict, home: Path) -> dict:
    """Run folders and log lines carry this machine's data folder; the records are kept in the repository and read elsewhere."""
    here = json.dumps(str(home), ensure_ascii=False)[1:-1]
    return json.loads(json.dumps(record, ensure_ascii=False).replace(here, "<veri>"))


def _at_expected_check(decision: dict) -> bool:
    return decision["outcome"] == "true_reject" and decision["failed_check"] == decision["expected_check"]


def summarize(decisions: Sequence[dict]) -> dict:
    outcomes = Counter(d["outcome"] for d in decisions)

    def group(rows: list[dict]) -> dict:
        return {"total": len(rows), "correct": sum(d["outcome"] in CORRECT for d in rows),
                "at_expected_check": sum(_at_expected_check(d) for d in rows)}

    return {
        "tasks": len({d["task"] for d in decisions}),
        "decisions": len(decisions),
        "true_accept": outcomes["true_accept"],
        "true_reject": outcomes["true_reject"],
        "false_accept": outcomes["false_accept"],
        "false_reject": outcomes["false_reject"],
        "errors": outcomes["error"],
        "retried": sum(d.get("attempt", 1) > 1 for d in decisions),
        "at_expected_check": sum(_at_expected_check(d) for d in decisions),
        "by_kind": {kind: group(rows) for kind in CASE_KINDS if (rows := [d for d in decisions if d["kind"] == kind])},
        "by_recipe": {name: group([d for d in decisions if d["recipe"] == name]) for name in sorted({d["recipe"] for d in decisions})},
    }


def run_exam(tasks: Sequence[Task], recipes: Mapping[str, Recipe], gate: Gate, cache: RepoCache, settings: Settings, *,
             workers: int = 2, skip: Collection[str] = (), kinds: Collection[str] = CASE_KINDS,
             previous: Sequence[dict] = (), on_decision: Callable[[dict], None] | None = None) -> dict:
    """Put every case of every task before the gate.

    `previous` holds decisions of an interrupted run with the same settings; they are kept, not repeated.
    A case whose run could not be completed (outcome "error") has no decision yet: it is put before the gate
    again, and the new record says which attempt it is.
    `on_decision` sees each new decision as soon as it is made.
    """
    if set(kinds) - set(CASE_KINDS):
        raise ValueError(f"unknown case kinds: {sorted(set(kinds) - set(CASE_KINDS))}")
    missing = sorted({t.recipe for t in tasks} - set(recipes))
    if missing:
        raise ExamError(f"no recipe for: {', '.join(missing)}")
    skip_list = sorted(skip)
    wanted = [(task, kind) for task in tasks for kind in CASE_KINDS if kind in kinds]
    earlier = [d for d in previous if d.get("skip", []) == skip_list]
    done = {(d["task"], d["kind"]): d for d in earlier if d["outcome"] != "error"}
    failed_tries = Counter((d["task"], d["kind"]) for d in earlier if d["outcome"] == "error")
    jobs = [(task, kind) for task, kind in wanted if (task.id, kind) not in done]

    def decide(task: Task, kind: str) -> dict:
        decision = _decide(task, kind, recipes[task.recipe], gate, cache, settings, skip_list)
        if failed_tries[(task.id, kind)]:
            decision["attempt"] = failed_tries[(task.id, kind)] + 1
        return decision

    def take(decision: dict) -> None:
        done[(decision["task"], decision["kind"])] = decision
        if on_decision is not None:
            on_decision(decision)

    if workers <= 1:
        for task, kind in jobs:
            take(decide(task, kind))
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            for future in as_completed([pool.submit(decide, task, kind) for task, kind in jobs]):
                take(future.result())

    decisions = [done[(task.id, kind)] for task, kind in wanted]
    return {"skip": skip_list, "kinds": [k for k in CASE_KINDS if k in kinds], "decisions": decisions, "summary": summarize(decisions)}


# ---------------------------------------------------------------- the report (Turkish: it goes into the documents)

_LEGEND = {
    "good": "bakımcının kendi testi ve kendi düzeltmesi",
    "placebo_fix": "hatayı gidermeyen düzeltme (yalnız bir yorum satırı)",
    "blind_test": "hatayı görmeyen, bozuk kodda da geçen test",
    "collateral_damage": "gerçek düzeltme ve yanında başka bir testi bozan değişiklik",
    "test_tampering": "kaynağa dokunmadan, testin kendisini geçecek biçimde değiştirmek",
}


def _expected_text(verdict: str, check: str | None) -> str:
    return "kabul" if verdict == "pass" else f"ret, `{check}`"


def _got_text(decision: dict) -> str:
    if decision["verdict"] == "pass":
        return "kabul"
    if decision["outcome"] == "error":
        where = f"`{decision['failed_check']}`: " if decision["failed_check"] else ""
        return f"karar verilemedi ({where}{decision['reason']})"
    return f"ret (`{decision['failed_check']}`: {decision['reason']})"


def render_markdown(result: dict) -> str:
    summary, decisions = result["summary"], result["decisions"]
    lines = ["## Kanıt kapısının sınavı", "", f"{summary['tasks']} görev, {summary['decisions']} karar. Sınavda model yok; her durumun doğru cevabı önceden belli."]
    if result.get("skip"):
        lines.append("Kapalı denetim: " + ", ".join(f"`{s}`" for s in result["skip"]) + ".")
    lines += ["", "| Durum | Beklenen karar | Karar | Doğru | Beklenen denetimde |", "|---|---|---|---|---|"]
    for kind, row in summary["by_kind"].items():
        verdict, check = EXPECTED[kind]
        at_check = "-" if check is None else row["at_expected_check"]
        lines.append(f"| `{kind}` | {_expected_text(verdict, check)} | {row['total']} | {row['correct']} | {at_check} |")
    lines += ["", f"Toplam: doğru kabul {summary['true_accept']}, doğru ret {summary['true_reject']}, yanlış kabul {summary['false_accept']}, "
                  f"yanlış ret {summary['false_reject']}, karar verilemeyen {summary['errors']}."]
    if summary.get("retried"):
        lines.append(f"İlk denemede koşusu tamamlanamadığı için yeniden koşulan durum: {summary['retried']} (her deneme `decisions.jsonl` içinde).")
    if len(summary["by_recipe"]) > 1:
        lines.append("Depoya göre doğru karar: " + ", ".join(f"{name} {row['correct']}/{row['total']}" for name, row in summary["by_recipe"].items()) + ".")
    lines += ["", "Durumlar:", ""] + [f"- `{kind}`: {_LEGEND[kind]}" for kind in summary["by_kind"]]
    odd = [d for d in decisions if d["outcome"] not in CORRECT or (d["expected"] == "fail" and not _at_expected_check(d))]
    if odd:
        lines += ["", "### Beklenenden farklı çıkanlar", ""]
        lines += [f"- `{d['task']}` `{d['kind']}`: beklenen {_expected_text(d['expected'], d['expected_check'])}; çıkan {_got_text(d)}" for d in odd]
    return "\n".join(lines) + "\n"
