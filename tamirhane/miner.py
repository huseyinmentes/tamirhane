"""Find real bug fixes in a repository's history and check that they make usable tasks.

Validation deliberately does not use the evidence gate: a task is valid when the
maintainer's own tests fail before the maintainer's fix and pass with it. That
keeps the gate's exam (exam.py) from being circular.
"""

from __future__ import annotations

import math
import re
from dataclasses import dataclass

from tamirhane.config import Settings
from tamirhane.recipe import Recipe
from tamirhane.tasks import Task
from tamirhane.tree import PatchError, RepoCache, temp_tree

_FIX_WORD = re.compile(r"\b(fix(es|ed)?|bug(fix)?)\b", re.IGNORECASE)
_TYPED = re.compile(r"^([a-z]+)(\([^)]*\))?!?:\s", re.IGNORECASE)  # "type(scope): subject" (Conventional Commits)
_FIX_TYPES = {"fix", "bugfix", "hotfix"}


def _is_fix(subject: str) -> bool:
    """A subject that states its type is taken at its word ("perf: fix ..." is not a bug fix); others need the word."""
    typed = _TYPED.match(subject)
    if typed:
        return typed.group(1).lower() in _FIX_TYPES
    return bool(_FIX_WORD.search(subject))


@dataclass
class Candidate:
    recipe: str
    fix_commit: str
    base_commit: str
    date: str
    subject: str
    test_files: list[str]
    src_files: list[str]
    src_lines: int = 0  # added plus deleted lines of the fix in source files


def mine(cache: RepoCache, recipe: Recipe, since: str, *, max_src_files: int = 4) -> list[Candidate]:
    """Non-merge commits since a date whose subject speaks of a fix and that change both source and tests.

    Newest first. When the same change is in the history more than once (cherry-picked to a release
    branch that is merged back, for example) only the original, the oldest copy, is kept.
    """
    found = []
    for commit in cache.log(recipe, since):
        if not _is_fix(commit.subject):
            continue
        tests = [f for f in commit.files if recipe.is_test_path(f)]
        src = [f for f in commit.files if recipe.is_src_path(f)]
        if not tests or not src or len(src) > max_src_files:
            continue
        found.append(Candidate(recipe=recipe.name, fix_commit=commit.sha, base_commit=commit.parent, date=commit.date,
                               subject=commit.subject, test_files=tests, src_files=src))
    seen: set[str] = set()
    originals = []
    for candidate in reversed(found):
        change = cache.patch_id(recipe, candidate.fix_commit)
        if change not in seen:
            seen.add(change)
            candidate.src_lines = cache.changed_lines(recipe, candidate.base_commit, candidate.fix_commit, candidate.src_files)
            originals.append(candidate)
    return originals[::-1]


def validate(candidate: Candidate, recipe: Recipe, cache: RepoCache, runner, baselines, settings: Settings, *,
             max_seconds: float = 90.0, max_src_lines: int = 100) -> tuple[Task | None, str]:
    """Return (task, "ok") or (None, reason).

    A task must be a small, self-contained fix whose tests run quickly: fixes that change more than
    `max_src_lines` source lines are left out ("too_large"), and so are candidates whose tests need
    more than `max_seconds` ("too_slow").
    """
    base, fix = candidate.base_commit, candidate.fix_commit
    if candidate.src_lines > max_src_lines:
        return None, "too_large"
    limit = math.ceil(max_seconds)  # a run that takes longer is of no use, so it is not waited for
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
            before = runner.run(recipe, tree, base, files=files, label="validate-before", timeout_s=limit)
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
            after = runner.run(recipe, tree, base, files=files, label="validate-after", timeout_s=limit)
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
