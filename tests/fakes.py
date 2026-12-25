"""A stand-in for TestRunner that "runs" the toy language of tests/conftest.py without Docker.

A file `harness.cfg` with the line `pass_all` at the root of the tree makes every check report "pass": the toy's
version of a conftest.py or a build script that flips the results without fixing anything.
"""

from __future__ import annotations

from pathlib import Path

from tamirhane.testrun import TestRun


class FakeRunner:
    def __init__(self):
        self.calls: list[tuple[str, tuple[str, ...] | None]] = []  # (label, files) of every run, in order
        # test id -> statuses to report on its next evaluations ("missing" drops the test), then normal again
        self.script: dict[str, list[str]] = {}
        # run label -> statuses for the next runs with that label, e.g. {"fails-before": ["timeout"]}
        self.run_status: dict[str, list[str]] = {}
        self.timeouts: dict[str, int | None] = {}  # run label -> time limit asked for in the last run with that label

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
        for rel in check_files:
            path = tree.path / rel
            if not path.exists():
                continue
            for line in path.read_text().splitlines():
                if not line.strip():
                    continue
                name, key, expected = line.split()
                test_id = f"{Path(rel).stem}::{name}"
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
