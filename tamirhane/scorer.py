"""Score a candidate change with the maintainer's hidden tests.

The score comes from tests the system never saw, not from a model: a task is
resolved when every fail-to-pass test passes and no test that passed both
before and after the maintainer's own fix is broken.

Only the source part of a candidate is scored. Its test files give way to the
maintainer's, and a file that is neither source nor test (a conftest.py, a
build script) could make the hidden tests pass without fixing anything.
"""

from __future__ import annotations

import fcntl
import json
import time
from dataclasses import dataclass, field

from tamirhane.config import Settings
from tamirhane.recipe import Recipe
from tamirhane.tasks import Task
from tamirhane.testrun import TestRun
from tamirhane.tree import PatchError, RepoCache, Tree, temp_tree

LIST_LIMIT = 50


@dataclass
class Score:
    status: str  # resolved | unresolved | patch_failed | run_error
    resolved: bool
    f2p_failed: list[str]  # hidden tests that should pass now and do not
    p2p_broken: list[str]  # tests that passed before and are broken now
    duration_s: float
    left_out: list[str] = field(default_factory=list)  # paths the candidate changed that are not source: not scored


class Scorer:
    def __init__(self, settings: Settings, cache: RepoCache, runner, baselines):
        self.settings = settings
        self.cache = cache
        self.runner = runner
        self.baselines = baselines
        self.root = settings.home / "cache" / "reference"

    def _put_hidden_tests(self, tree: Tree, task: Task, recipe: Recipe) -> None:
        """Whatever the candidate did to the hidden test files is discarded: they become the maintainer's version."""
        for name in task.test_files:
            target = tree.path / name
            content = self.cache.file_at(recipe, task.base_commit, name)
            if content is None:
                target.unlink(missing_ok=True)
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(content)
        tree.apply(task.test_patch(self.cache, recipe))

    def _source_part(self, task: Task, recipe: Recipe, candidate_patch: str) -> tuple[str, list[str]]:
        """What the candidate does to source files, as git writes it, and the other paths it changed (left out)."""
        if not candidate_patch.strip():
            return "", []
        with temp_tree(self.cache, recipe, task.base_commit, self.settings) as scratch:
            scratch.apply(candidate_patch)
            changed = scratch.changed_files()
            source = [path for path in changed if recipe.is_src_path(path)]
            return scratch.diff(source), sorted(set(changed) - set(source))

    def reference(self, task: Task, recipe: Recipe) -> TestRun:
        """Full run of base + maintainer's tests + maintainer's fix, kept on disk."""
        self.root.mkdir(parents=True, exist_ok=True)
        stored = self.root / f"{task.id}.json"
        with open(self.root / f"{task.id}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)
            if stored.exists():
                return TestRun.from_json(json.loads(stored.read_text(encoding="utf-8")))
            with temp_tree(self.cache, recipe, task.base_commit, self.settings) as tree:
                tree.apply(task.fix_patch(self.cache, recipe))
                self._put_hidden_tests(tree, task, recipe)
                run = self.runner.run(recipe, tree, task.base_commit, label="reference")
            if run.status == "completed":
                stored.write_text(json.dumps(run.to_json(), ensure_ascii=False), encoding="utf-8")
            return run

    def score(self, task: Task, recipe: Recipe, candidate_patch: str) -> Score:
        started = time.monotonic()

        left_out: list[str] = []

        def done(status: str, f2p_failed: list[str] = (), p2p_broken: list[str] = ()) -> Score:
            return Score(status=status, resolved=status == "resolved", f2p_failed=list(f2p_failed)[:LIST_LIMIT],
                         p2p_broken=list(p2p_broken)[:LIST_LIMIT], duration_s=round(time.monotonic() - started, 2),
                         left_out=left_out[:LIST_LIMIT])

        baseline = self.baselines.get(recipe, task.base_commit)
        if baseline.status != "completed":
            return done("run_error")
        reference = self.reference(task, recipe)
        if reference.status != "completed":
            return done("run_error")
        pass_to_pass = baseline.passed & reference.passed
        try:
            source_patch, changed = self._source_part(task, recipe, candidate_patch)
        except PatchError:
            return done("patch_failed")
        left_out.extend(changed)

        def run_once() -> TestRun:
            with temp_tree(self.cache, recipe, task.base_commit, self.settings) as tree:
                if source_patch.strip():
                    tree.apply(source_patch)
                self._put_hidden_tests(tree, task, recipe)
                return self.runner.run(recipe, tree, task.base_commit, label="score")

        run = run_once()
        if run.status != "completed":
            return done("run_error")
        f2p_failed = sorted(t for t in task.fail_to_pass if run.results.get(t) != "pass")
        broken = sorted(t for t in pass_to_pass if run.results.get(t) != "pass")
        if broken and not f2p_failed:
            # Only a second failure counts: one-off failures of unrelated tests are noise.
            retry = run_once()
            if retry.status == "completed":
                broken = [t for t in broken if retry.results.get(t) != "pass"]
        return done("unresolved" if f2p_failed or broken else "resolved", f2p_failed, broken)
