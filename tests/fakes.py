"""A stand-in for TestRunner that "runs" the toy language of tests/conftest.py without Docker.

A file `harness.cfg` with the line `pass_all` at the root of the tree makes every check report "pass": the toy's
version of a conftest.py or a build script that flips the results without fixing anything.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from pathlib import Path
from types import SimpleNamespace

from tamirhane.sandbox import ExecResult
from tamirhane.testrun import TestRun
from tamirhane.tree import RepoCache


class FakeSandbox:
    """Answers for the example player: the "example" of the toy repository says what the greeting is.

    With `say` the example is a program instead, and this makes its output of the scratch folder and the settings.
    With `endings` every run ends in the next one of them, with `ending` they all end the same way.
    """

    def __init__(self, ending: ExecResult | None = None, endings: Sequence[ExecResult] = (), say: Callable[[Path, dict[str, str]], str] | None = None):
        self.runs: list[dict] = []
        self.ending, self.endings, self.say = ending, endings, say

    def prepare_dir(self, path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def run(self, image, command, *, mounts=(), env=None, **options) -> ExecResult:
        self.runs.append({"image": image, "command": command, "env": env, "options": options})
        if self.ending or self.endings:
            return self.ending or self.endings[len(self.runs) - 1]
        work = next(mount.source for mount in mounts if mount.target == "/work")
        settings = dict(line.split("=", 1) for line in (work / "app/settings.txt").read_text(encoding="utf-8").splitlines())
        if self.say:
            return ExecResult(0, self.say(work / ".tamirhane", settings), 0.1, False)
        code = (work / ".tamirhane/example.py").read_text(encoding="utf-8").strip()
        step = json.dumps({"code": code, "said": settings["greeting"] + "\n", "raised": False})
        return ExecResult(0, f"TAMIRHANE-STEP {step}\n", 0.1, False)


class NoEnvs:
    def mounts(self, recipe, commit) -> list:
        return []


def example_runtime(toy, ending: ExecResult | None = None, **answers):
    """A runtime that can play examples on the toy repository, and its sandbox."""
    sandbox = FakeSandbox(ending, **answers)
    return SimpleNamespace(settings=toy.settings, cache=RepoCache(toy.settings), sandbox=sandbox, envs=NoEnvs()), sandbox


class FakeRunner:
    def __init__(self):
        self.calls: list[tuple[str, tuple[str, ...] | None]] = []  # (label, files) of every run, in order
        # test id -> statuses to report on its next evaluations ("missing" drops the test), then normal again
        self.script: dict[str, list[str]] = {}
        # run label -> statuses for the next runs with that label, e.g. {"fails-before": ["timeout"]}
        self.run_status: dict[str, list[str]] = {}
        self.timeouts: dict[str, int | None] = {}  # run label -> time limit asked for in the last run with that label
        # Two checks of one name in a file: False, the later one replaces the earlier (a Python module); True, both
        # run and the second is reported as "name #2", the way tamirhane.junit numbers a repeated id (node:test).
        self.number_repeats = False

    def labels(self) -> list[str]:
        return [label for label, _ in self.calls]

    def run(self, recipe, tree, base_commit, *, files=None, label="run", timeout_s=None) -> TestRun:
        self.calls.append((label, tuple(files) if files else None))
        self.timeouts[label] = timeout_s
        settings = dict(
            line.split("=", 1) for line in (tree.path / "app" / "settings.txt").read_text().splitlines() if "=" in line
        )
        harness = tree.path / "harness.cfg"
        flipped = harness.is_file() and "pass_all" in harness.read_text().split()
        check_files = list(files) if files else sorted(p.relative_to(tree.path).as_posix() for p in tree.path.glob("checks/test_*.txt"))
        results: dict[str, str] = {}
        seen: dict[str, int] = {}
        for rel in check_files:
            path = tree.path / rel
            if not path.exists():
                continue
            for line in path.read_text().splitlines():
                if not line.strip():
                    continue
                name, key, expected = line.split()
                test_id = f"{Path(rel).stem}::{name}"
                seen[test_id] = seen.get(test_id, 0) + 1
                if self.number_repeats and seen[test_id] > 1:
                    test_id = f"{test_id} #{seen[test_id]}"
                status = "pass" if flipped or settings.get(key) == expected else "fail"
                if self.script.get(test_id):
                    status = self.script[test_id].pop(0)
                if status != "missing":
                    results[test_id] = status
        status = self.run_status[label].pop(0) if self.run_status.get(label) else "completed"
        completed = status == "completed"
        return TestRun(
            status=status,
            results=results if completed else {},
            exit_code=0 if completed and "fail" not in results.values() else 1,
            duration_s=0.01,
            log_tail=f"fake run of {len(results)} checks",
            run_dir=f"/fake/{label}",
        )
