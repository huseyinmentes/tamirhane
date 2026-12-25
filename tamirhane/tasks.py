"""A task is one real, reverted bug fix: the unit of measurement."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from tamirhane.recipe import Recipe
from tamirhane.tree import RepoCache


@dataclass
class Task:
    id: str
    recipe: str
    fix_commit: str  # the maintainer's fix
    base_commit: str  # its parent: the state the system starts from
    date: str
    subject: str  # subject line of the fix commit
    statement: str  # the bug report shown to the agents
    test_files: list[str]  # the maintainer's tests: hidden from the system, used only for scoring
    src_files: list[str]  # the maintainer's fix
    fail_to_pass: list[str]  # tests that fail on the base and pass with the maintainer's fix

    def test_patch(self, cache: RepoCache, recipe: Recipe) -> str:
        return cache.diff(recipe, self.base_commit, self.fix_commit, self.test_files)

    def fix_patch(self, cache: RepoCache, recipe: Recipe) -> str:
        return cache.diff(recipe, self.base_commit, self.fix_commit, self.src_files)


def _path(task_id: str, recipe: str, directory: Path) -> Path:
    return directory / recipe / f"{task_id}.json"


def save_task(task: Task, directory: Path) -> Path:
    """Write the task; a statement someone wrote by hand earlier survives re-validation."""
    path = _path(task.id, task.recipe, directory)
    data = asdict(task)
    if path.exists():
        old = json.loads(path.read_text(encoding="utf-8"))
        if old.get("statement") and old["statement"] != old.get("subject") and task.statement == task.subject:
            data["statement"] = old["statement"]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return path


def load_tasks(directory: Path, recipe: str | None = None) -> list[Task]:
    """All tasks under the directory, newest fix first."""
    pattern = f"{recipe}/*.json" if recipe else "*/*.json"
    tasks = [Task(**json.loads(p.read_text(encoding="utf-8"))) for p in directory.glob(pattern)]
    return sorted(tasks, key=lambda t: (t.date, t.id), reverse=True)
