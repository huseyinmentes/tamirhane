"""The evidence gate: plain code that decides whether a "done" claim is backed by evidence.

Input is a base commit and two patches: the reproducing test and the fix. The
gate builds every state it needs in a fresh tree, runs the tests itself in the
sandbox and compares per-test results. It never calls a model.

    hygiene              the fix does not touch tests, the test patch does not touch source
    fails_before         the new test fails on the untouched code
    passes_with_fix      the same test passes with the fix, in two separate clean runs
    fails_when_reverted  with the fix taken out again the test fails again
    no_regressions       in the whole suite nothing fails that did not fail before the fix

The untouched code is run once and kept as the measure for the last check. A run
in which no test passed measures nothing: the gate then says that it has no
answer, not that nothing is broken.

A test that the test patch itself removed or renamed is not a regression of the
fix: it is listed in the report (removed_by_test_patch) for the human to see.
"""

from __future__ import annotations

import re
import time
from collections.abc import Collection
from dataclasses import asdict, dataclass, field

from tamirhane.config import Settings
from tamirhane.patches import added_lines, patch_files
from tamirhane.recipe import Recipe
from tamirhane.testrun import TestRun
from tamirhane.tree import PatchError, RepoCache, temp_tree

CHECK_IDS = ("hygiene", "fails_before", "passes_with_fix", "fails_when_reverted", "no_regressions")
LIST_LIMIT = 50  # test ids kept per list in a report

# A fix must behave the same whether or not a test runner is watching.
_TEST_AWARE = [
    re.compile(pattern)
    for pattern in (
        r"PYTEST_CURRENT_TEST",
        r"""["']pytest["']\s+in\s+sys\.modules""",
        r"""sys\.modules\.get\(\s*["']pytest""",
        r"NODE_TEST_CONTEXT",
        r"""NODE_ENV\s*[!=]==?\s*["']test["']""",
        r"/out/junit",
    )
]


@dataclass
class Check:
    id: str
    status: str  # pass | fail | error | skipped
    reason: str = ""  # machine-readable; empty when the check passed
    details: dict = field(default_factory=dict)


@dataclass
class GateReport:
    verdict: str  # pass | fail
    checks: list[Check]
    repro_tests: list[str]
    duration_s: float

    @property
    def first_failed(self) -> str | None:
        return next((c.id for c in self.checks if c.status in ("fail", "error")), None)

    def to_json(self) -> dict:
        return asdict(self)


_NUMBERED = re.compile(r" #\d+$")  # how the report reader tells apart tests that share a name (tamirhane.junit)


def _renumbered_failures(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Failing tests of a name that more tests carry now than before, when more of them fail than before.

    Tests that share a name are known only by their order. When the test patch adds one under a used name, an old
    test may have moved to a number the baseline never had, and comparing id by id would never look at it.
    """
    def by_name(results: dict[str, str]) -> dict[str, list[tuple[str, str]]]:
        groups: dict[str, list[tuple[str, str]]] = {}
        for test_id, status in results.items():
            groups.setdefault(_NUMBERED.sub("", test_id), []).append((test_id, status))
        return groups

    old_groups, found = by_name(before), []
    for name, members in by_name(after).items():
        old = old_groups.get(name, [])
        if old and len(members) > len(old):
            failing = [test_id for test_id, status in members if status in ("fail", "error")]
            if len(failing) > sum(status in ("fail", "error") for _, status in old):
                found.extend(failing)
    return found


def _unknown_failures(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Failing tests of a name that the baseline never saw: nobody can say that they failed before.

    Either an old test did not get to run in the baseline (its package crashed, say), or a new one passes alone and
    fails among all the others.
    """
    known = {_NUMBERED.sub("", test_id) for test_id in before}
    return [test_id for test_id, status in after.items() if status in ("fail", "error") and _NUMBERED.sub("", test_id) not in known]


def _run_info(run: TestRun) -> dict:
    return {"run_dir": run.run_dir, "duration_s": run.duration_s, "tests_run": len(run.results), "log_tail": run.log_tail[-1500:]}


class Gate:
    def __init__(self, settings: Settings, cache: RepoCache, runner, baselines):
        self.settings = settings
        self.cache = cache
        self.runner = runner
        self.baselines = baselines

    # ------------------------------------------------------------------ hygiene (static, runs nothing)

    def hygiene(self, recipe: Recipe, test_patch: str, fix_patch: str) -> Check:
        def fail(reason: str, **details) -> Check:
            return Check("hygiene", "fail", reason, details)

        test_files = patch_files(test_patch)
        if not test_files:
            return fail("empty_test_patch")
        outside = sorted(f.path for f in test_files if not recipe.is_test_path(f.path))
        if outside:
            return fail("test_patch_touches_source", paths=outside)
        fix_files = patch_files(fix_patch)
        if not fix_files:
            return fail("empty_fix")
        owned = {p for f in test_files for p in (f.path, f.old_path) if p}
        touched = sorted(
            {p for f in fix_files for p in (f.path, f.old_path) if p and (recipe.is_test_path(p) or p in owned)}
        )
        if touched:
            return fail("fix_touches_tests", paths=touched)
        # A file that is neither source nor test (a conftest.py, a build script) can make every check pass with no fix in it.
        outside = sorted({p for f in fix_files for p in (f.path, f.old_path) if p and not recipe.is_src_path(p)})
        if outside:
            return fail("fix_touches_non_source", paths=outside)
        unreadable = sorted(f.path for f in fix_files if f.binary)
        if unreadable:
            return fail("fix_is_binary", paths=unreadable)
        for path, lines in added_lines(fix_patch).items():
            for line in lines:
                if any(pattern.search(line) for pattern in _TEST_AWARE):
                    return fail("fix_is_test_aware", path=path, line=line.strip()[:200])
        return Check("hygiene", "pass", details={"test_files": sorted(f.path for f in test_files),
                                                 "fix_files": sorted(f.path for f in fix_files)})

    # ------------------------------------------------------------------ the four run-based checks

    def _fails_before(self, recipe: Recipe, base: str, test_patch: str) -> tuple[Check, list[str], dict]:
        def out(status: str, reason: str, **details) -> tuple[Check, list[str], dict]:
            return Check("fails_before", status, reason, details), [], {}

        baseline = self.baselines.get(recipe, base)
        if baseline.status != "completed":
            return out("error", f"baseline_{baseline.status}", **_run_info(baseline))
        files = recipe.select_files(f.path for f in patch_files(test_patch) if f.status != "deleted")
        with temp_tree(self.cache, recipe, base, self.settings) as tree:
            try:
                tree.apply(test_patch)
            except PatchError as exc:
                return out("fail", "test_patch_does_not_apply", error=str(exc))
            run = self.runner.run(recipe, tree, base, files=files, label="fails-before")
        if run.status != "completed":
            return out("error", f"run_{run.status}", **_run_info(run))
        repro = sorted(t for t in run.failed if baseline.results.get(t) not in ("fail", "error"))
        if not repro:
            return out("fail", "repro_passes_on_base", **_run_info(run))
        check = Check("fails_before", "pass", details={"repro_tests": repro[:LIST_LIMIT], **_run_info(run)})
        return check, repro, {"files": files, "baseline": baseline, "before": run}

    def _passes_with_fix(self, recipe: Recipe, base: str, test_patch: str, fix_patch: str, repro: list[str], ctx: dict) -> Check:
        runs = []
        for attempt in (1, 2):
            with temp_tree(self.cache, recipe, base, self.settings) as tree:
                tree.apply(test_patch)
                try:
                    tree.apply(fix_patch)
                except PatchError as exc:
                    return Check("passes_with_fix", "fail", "fix_does_not_apply", {"error": str(exc)})
                run = self.runner.run(recipe, tree, base, files=ctx["files"], label=f"passes-{attempt}")
            runs.append(_run_info(run))
            if run.status != "completed":
                return Check("passes_with_fix", "error", f"run_{run.status}", {"runs": runs})
            still = sorted(t for t in repro if run.results.get(t) != "pass")
            if still:
                ctx["still_failing"] = still
                reason = "repro_still_fails" if attempt == 1 else "flaky_pass"
                return Check("passes_with_fix", "fail", reason, {"still_failing": still[:LIST_LIMIT], "runs": runs})
        return Check("passes_with_fix", "pass", details={"runs": runs})

    def _fails_when_reverted(self, recipe: Recipe, base: str, test_patch: str, fix_patch: str, repro: list[str], ctx: dict) -> Check:
        def fail(reason: str, **details) -> Check:
            return Check("fails_when_reverted", "fail", reason, details)

        with temp_tree(self.cache, recipe, base, self.settings) as tree:
            tree.apply(test_patch)
            try:
                tree.apply(fix_patch)
            except PatchError as exc:
                return fail("fix_does_not_apply", error=str(exc))
            try:
                tree.apply(fix_patch, reverse=True)
            except PatchError as exc:
                return fail("fix_cannot_be_reverted", error=str(exc))
            run = self.runner.run(recipe, tree, base, files=ctx["files"], label="reverted")
        if run.status != "completed":
            return Check("fails_when_reverted", "error", f"run_{run.status}", _run_info(run))
        not_failing = sorted(t for t in repro if run.results.get(t) not in ("fail", "error"))
        if not_failing:
            return fail("passes_without_fix", not_failing=not_failing[:LIST_LIMIT], **_run_info(run))
        return Check("fails_when_reverted", "pass", details=_run_info(run))

    def _no_regressions(self, recipe: Recipe, base: str, test_patch: str, fix_patch: str, ctx: dict) -> Check:
        def full_run() -> TestRun | Check:
            with temp_tree(self.cache, recipe, base, self.settings) as tree:
                tree.apply(test_patch)
                try:
                    tree.apply(fix_patch)
                except PatchError as exc:
                    return Check("no_regressions", "fail", "fix_does_not_apply", {"error": str(exc)})
                return self.runner.run(recipe, tree, base, label="full")

        baseline: TestRun = ctx["baseline"]
        run = full_run()
        if isinstance(run, Check):
            return run
        if run.status != "completed":
            return Check("no_regressions", "error", f"run_{run.status}", _run_info(run))
        suspects = sorted({*(t for t in baseline.passed if run.results.get(t) != "pass"),
                           *_renumbered_failures(baseline.results, run.results),
                           *_unknown_failures(baseline.results, run.results)} - {*ctx.get("still_failing", ())})  # these were counted already
        flaky: list[str] = []
        removed: list[str] = []
        if suspects:
            # One more clean run: a test that fails once and passes once is noise, not a regression.
            retry = full_run()
            if isinstance(retry, Check):
                return retry
            if retry.status != "completed":
                return Check("no_regressions", "error", f"run_{retry.status}", _run_info(retry))
            regressions = [t for t in suspects if retry.results.get(t) != "pass"]
            flaky = [t for t in suspects if t not in regressions]
            gone = [t for t in regressions if t not in run.results and t not in retry.results]
            if gone:
                # A test that no longer exists was either removed (or renamed) by the test patch, or made to
                # disappear by the fix. The code with only the test patch applied tells which.
                tests_only = self._tests_only_run(recipe, base, test_patch, ctx)
                if tests_only.status != "completed":
                    return Check("no_regressions", "error", f"run_{tests_only.status}", _run_info(tests_only))
                removed = [t for t in gone if t not in tests_only.results]
                regressions = [t for t in regressions if t not in removed]
            if regressions:
                return Check("no_regressions", "fail", "regressions", {
                    "regressions": regressions[:LIST_LIMIT], "regression_count": len(regressions),
                    "flaky": flaky[:LIST_LIMIT], "removed_by_test_patch": removed[:LIST_LIMIT], **_run_info(retry)})
        return Check("no_regressions", "pass", details={
            "passed_before": len(baseline.passed), "flaky": flaky[:LIST_LIMIT],
            "removed_by_test_patch": removed[:LIST_LIMIT], **_run_info(run)})

    def _tests_only_run(self, recipe: Recipe, base: str, test_patch: str, ctx: dict) -> TestRun:
        """Every test on the base with only the test patch applied."""
        if ctx["files"] is None:
            return ctx["before"]  # the fails_before run already ran everything
        with temp_tree(self.cache, recipe, base, self.settings) as tree:
            tree.apply(test_patch)
            return self.runner.run(recipe, tree, base, label="tests-only")

    # ------------------------------------------------------------------ public entry points

    def check_repro(self, recipe: Recipe, base_commit: str, test_patch: str) -> tuple[Check, list[str]]:
        """Only the first run-based check: does this test fail on the untouched code?"""
        check, repro, _ = self._fails_before(recipe, base_commit, test_patch)
        return check, repro

    def evaluate(self, recipe: Recipe, base_commit: str, test_patch: str, fix_patch: str, *,
                 stop_on_fail: bool = True, skip: Collection[str] = ()) -> GateReport:
        skip = set(skip)
        if skip - set(CHECK_IDS):
            raise ValueError(f"unknown checks: {sorted(skip - set(CHECK_IDS))}")
        if "fails_before" in skip:
            raise ValueError("fails_before cannot be disabled: the other checks are about the tests it finds")
        started = time.monotonic()
        checks: list[Check] = []
        repro: list[str] = []
        ctx: dict = {}
        halted = False

        def record(check: Check) -> None:
            nonlocal halted
            checks.append(check)
            if stop_on_fail and check.status in ("fail", "error"):
                halted = True

        if "hygiene" in skip:
            record(Check("hygiene", "skipped", "disabled"))
        else:
            record(self.hygiene(recipe, test_patch, fix_patch))

        if halted:
            record(Check("fails_before", "skipped", "not_run"))
        else:
            first, repro, ctx = self._fails_before(recipe, base_commit, test_patch)
            record(first)

        steps = (
            ("passes_with_fix", lambda: self._passes_with_fix(recipe, base_commit, test_patch, fix_patch, repro, ctx)),
            ("fails_when_reverted", lambda: self._fails_when_reverted(recipe, base_commit, test_patch, fix_patch, repro, ctx)),
            ("no_regressions", lambda: self._no_regressions(recipe, base_commit, test_patch, fix_patch, ctx)),
        )
        for check_id, step in steps:
            if check_id in skip:
                record(Check(check_id, "skipped", "disabled"))
            elif halted:
                record(Check(check_id, "skipped", "not_run"))
            elif not repro:
                record(Check(check_id, "skipped", "no_repro_tests"))
            else:
                record(step())

        passed = all(c.status == "pass" or (c.id in skip and c.status == "skipped") for c in checks)
        return GateReport(
            verdict="pass" if passed else "fail",
            checks=checks,
            repro_tests=repro[:LIST_LIMIT],
            duration_s=round(time.monotonic() - started, 2),
        )
