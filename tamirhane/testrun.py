"""Run a repository's tests in the sandbox and read the result per test."""

from __future__ import annotations

import fcntl
import json
import shlex
import time
import uuid
from collections.abc import Callable, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path

from tamirhane.config import Settings
from tamirhane.envs import EnvStore
from tamirhane.junit import ReportError, parse_junit
from tamirhane.recipe import Recipe
from tamirhane.sandbox import Mount, Sandbox
from tamirhane.tree import RepoCache, Tree, temp_tree

BUILD_FAILED_EXIT = 97
LOG_TAIL = 6000


@dataclass
class TestRun:
    __test__ = False  # not a pytest class

    status: str  # completed | timeout | build_failed | no_report; of a run that is kept as a measure also nothing_passed
    results: dict[str, str]  # test id -> pass | fail | error | skip (only meaningful when completed)
    exit_code: int
    duration_s: float
    log_tail: str
    run_dir: str  # holds out/output.log and out/junit.xml

    @property
    def passed(self) -> set[str]:
        return {t for t, s in self.results.items() if s == "pass"}

    @property
    def failed(self) -> set[str]:
        return {t for t, s in self.results.items() if s in ("fail", "error")}

    def to_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict) -> "TestRun":
        return cls(**data)


def build_command(recipe: Recipe, files: Sequence[str] | None) -> str:
    if files and recipe.test_select:
        test = recipe.test_select.replace("{files}", " ".join(shlex.quote(f) for f in files))
    else:
        test = recipe.test_all
    if not recipe.build_commands:
        return test
    build = " && ".join(recipe.build_commands)
    return f"( {build} ) > /out/build.log 2>&1 || {{ cat /out/build.log; exit {BUILD_FAILED_EXIT}; }}; {test}"


class TestRunner:
    __test__ = False

    def __init__(self, settings: Settings, sandbox: Sandbox, envs: EnvStore):
        self.settings = settings
        self.sandbox = sandbox
        self.envs = envs

    def run(self, recipe: Recipe, tree: Tree, base_commit: str, *, files: Sequence[str] | None = None,
            label: str = "run", timeout_s: int | None = None) -> TestRun:
        """Run all tests, or only `files`, on the tree as it is now. `base_commit` picks the dependency environment.

        `timeout_s` shortens the recipe's time limit for this run; it never extends it.
        """
        run_dir = self.settings.home / "runs" / f"{time.strftime('%Y%m%d-%H%M%S')}-{label}-{uuid.uuid4().hex[:8]}"
        out = run_dir / "out"
        self.sandbox.prepare_dir(out)
        self.sandbox.prepare_dir(tree.path)
        mounts = [
            Mount(tree.path, "/work"),
            Mount(tree.path / ".git", "/work/.git", readonly=True),  # tests cannot rewrite what we diff against
            Mount(out, "/out"),
            *self.envs.mounts(recipe, base_commit),
        ]
        result = self.sandbox.run(recipe.image, build_command(recipe, files), mounts=mounts, env=recipe.test_env,
                                  timeout_s=min(timeout_s, recipe.timeout_s) if timeout_s else recipe.timeout_s)
        (out / "output.log").write_text(result.output, encoding="utf-8")
        results: dict[str, str] = {}
        if result.timed_out:
            status = "timeout"
        elif recipe.build_commands and result.exit_code == BUILD_FAILED_EXIT:
            status = "build_failed"
        else:
            try:
                results = parse_junit(out / "junit.xml")
                status = "completed"
            except ReportError:
                status = "no_report"
        return TestRun(status=status, results=results, exit_code=result.exit_code, duration_s=result.duration_s,
                       log_tail=result.output[-LOG_TAIL:], run_dir=str(run_dir))


def kept_run(stored: Path, make: Callable[[], TestRun]) -> TestRun:
    """A full run of code that is known to work, made once and kept on disk: what a change is held against.

    When not one test passed in it, the tests could not run at all that time. Held against such a run no change ever
    breaks anything, so it ends as "nothing_passed", is not kept, and is made again the next time.
    """
    stored.parent.mkdir(parents=True, exist_ok=True)
    with open(stored.with_suffix(".lock"), "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)  # parallel workers wait instead of running the suite twice
        if stored.exists() and (run := TestRun.from_json(json.loads(stored.read_text(encoding="utf-8")))).passed:
            return run
        run = make()
        if run.status == "completed" and not run.passed:
            return replace(run, status="nothing_passed")
        if run.status == "completed":
            stored.write_text(json.dumps(run.to_json(), ensure_ascii=False), encoding="utf-8")
        return run


class BaselineStore:
    """Full test run of an untouched base commit, computed once and kept on disk."""

    def __init__(self, settings: Settings, cache: RepoCache, runner):
        self.settings = settings
        self.cache = cache
        self.runner = runner
        self.root = settings.home / "cache" / "baseline"

    def get(self, recipe: Recipe, base_commit: str) -> TestRun:
        def make() -> TestRun:
            with temp_tree(self.cache, recipe, base_commit, self.settings) as tree:
                return self.runner.run(recipe, tree, base_commit, label="baseline")

        return kept_run(self.root / f"{recipe.name}-{base_commit}.json", make)
