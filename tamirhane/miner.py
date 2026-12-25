"""Find real bug fixes in a repository's history and check that they make usable tasks.

Validation deliberately does not use the evidence gate: a task is valid when the
maintainer's own tests fail before the maintainer's fix and pass with it. That
keeps the gate's exam (exam.py) from being circular.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from tamirhane.config import Settings
from tamirhane.recipe import Recipe
from tamirhane.tasks import Task
from tamirhane.tree import PatchError, RepoCache, temp_tree

_FIX_SUBJECT = re.compile(r"\b(fix(es|ed)?|bug(fix)?)\b", re.IGNORECASE)


@dataclass
class Candidate:
    recipe: str
    fix_commit: str
    base_commit: str
    date: str
    subject: str
    test_files: list[str]
    src_files: list[str]


def mine(cache: RepoCache, recipe: Recipe, since: str, *, max_src_files: int = 4) -> list[Candidate]:
    """Non-merge commits since a date whose subject speaks of a fix and that change both source and tests."""
    found = []
    for commit in cache.log(recipe, since):
        if not _FIX_SUBJECT.search(commit.subject):
            continue
        tests = [f for f in commit.files if recipe.is_test_path(f)]
        src = [f for f in commit.files if recipe.is_src_path(f)]
        if not tests or not src or len(src) > max_src_files:
            continue
        found.append(Candidate(recipe=recipe.name, fix_commit=commit.sha, base_commit=commit.parent, date=commit.date,
                               subject=commit.subject, test_files=tests, src_files=src))
    return found


def validate(candidate: Candidate, recipe: Recipe, cache: RepoCache, runner, baselines, settings: Settings, *,
             max_seconds: float = 90.0) -> tuple[Task | None, str]:
    """Return (task, "ok") or (None, reason)."""
    base, fix = candidate.base_commit, candidate.fix_commit
    test_patch = cache.diff(recipe, base, fix, candidate.test_files)
    fix_patch = cache.diff(recipe, base, fix, candidate.src_files)
    baseline = baselines.get(recipe, base)
    if baseline.status != "completed":
        return None, f"baseline_{baseline.status}"
    present = [f for f in candidate.test_files if cache.file_at(recipe, fix, f) is not None]
    files = recipe.select_files(present)
    try:
        with temp_tree(cache, recipe, base, settings) as tree:
            tree.apply(test_patch)
            before = runner.run(recipe, tree, base, files=files, label="validate-before")
        if before.status == "timeout" or before.duration_s > max_seconds:
            return None, "too_slow"
        if before.status != "completed":
            return None, f"before_{before.status}"
        fail_to_pass = sorted(t for t in before.failed if baseline.results.get(t) not in ("fail", "error"))
        if not fail_to_pass:
            return None, "tests_pass_without_fix"
        with temp_tree(cache, recipe, base, settings) as tree:
            tree.apply(test_patch)
            tree.apply(fix_patch)
            after = runner.run(recipe, tree, base, files=files, label="validate-after")
    except PatchError:
        return None, "patch_does_not_apply"
    if after.status != "completed":
        return None, f"after_{after.status}"
    if any(after.results.get(t) != "pass" for t in fail_to_pass):
        return None, "tests_fail_with_fix"
    task = Task(id=f"{recipe.name}-{fix[:8]}", recipe=recipe.name, fix_commit=fix, base_commit=base, date=candidate.date,
                subject=candidate.subject, statement=candidate.subject, test_files=candidate.test_files,
                src_files=candidate.src_files, fail_to_pass=fail_to_pass)
    return task, "ok"
