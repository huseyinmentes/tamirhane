"""Shared fixtures.

`toy` is a small upstream repository written in a made-up "language" so that
unit tests need neither Docker nor a real test framework:

    app/settings.txt     key=value lines (the "source")
    checks/test_*.txt    "<test name> <key> <expected value>" lines (the "tests")

A check passes when the setting has the expected value (see tests/fakes.py).
"""

from __future__ import annotations

import os
import subprocess
from dataclasses import dataclass
from pathlib import Path

import pytest

from tamirhane.config import Settings, load_settings
from tamirhane.recipe import Recipe

GIT_ENV = {
    **os.environ,
    "GIT_CONFIG_GLOBAL": os.devnull,
    "GIT_CONFIG_NOSYSTEM": "1",
    "GIT_AUTHOR_NAME": "Toy",
    "GIT_AUTHOR_EMAIL": "toy@example.invalid",
    "GIT_COMMITTER_NAME": "Toy",
    "GIT_COMMITTER_EMAIL": "toy@example.invalid",
}


def git(cwd: Path, *args: str, date: str | None = None) -> str:
    env = dict(GIT_ENV)
    if date:
        env["GIT_AUTHOR_DATE"] = env["GIT_COMMITTER_DATE"] = f"{date}T12:00:00+00:00"
    done = subprocess.run(["git", "-C", str(cwd), *args], env=env, capture_output=True, text=True)
    if done.returncode != 0:
        raise RuntimeError(f"git {' '.join(args)} failed: {done.stderr}")
    return done.stdout.strip()


def write(root: Path, rel: str, text: str) -> None:
    target = root / rel
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


@dataclass
class Toy:
    origin: Path
    recipe: Recipe
    settings: Settings
    base: str  # parent of the fix commit: greeting is misspelled
    fix: str  # "Fix greeting typo (#12)": source + a new check + changelog
    docs: str
    feature: str
    merge: str
    side_fix: str


def toy_recipe(origin: Path) -> Recipe:
    return Recipe(
        name="toy",
        repo_url=str(origin),
        language="toy",
        image="toy-image",
        src_globs=("app/**",),
        test_globs=("checks/**",),
        test_all="run-all",
        test_select="run {files}",
        select_globs=("checks/test_*.txt",),
        timeout_s=30,
    )


@pytest.fixture
def toy(tmp_path: Path) -> Toy:
    origin = tmp_path / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    write(origin, "app/settings.txt", "greeting=helo\nfarewell=bye\ncount=3\n")
    write(origin, "checks/test_main.txt", "test_farewell farewell bye\n")
    write(origin, "checks/test_other.txt", "test_count count 3\n")
    write(origin, "README.md", "# toy\n")
    write(origin, "CHANGELOG.md", "# changes\n")
    write(origin, ".gitignore", "build/\n")
    write(origin, ".gitattributes", "CHANGELOG.md export-ignore\n")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "Initial import", date="2026-09-01")

    write(origin, "README.md", "# toy\n\nMore words.\n")
    git(origin, "commit", "-q", "-am", "Update docs", date="2026-10-05")
    docs = git(origin, "rev-parse", "HEAD")

    write(origin, "app/settings.txt", "greeting=hello\nfarewell=bye\ncount=3\n")
    write(origin, "checks/test_main.txt", "test_farewell farewell bye\ntest_greeting greeting hello\n")
    write(origin, "CHANGELOG.md", "# changes\n\n- Fix greeting typo\n")
    git(origin, "commit", "-q", "-am", "Fix greeting typo (#12)", date="2026-10-10")
    fix = git(origin, "rev-parse", "HEAD")

    git(origin, "switch", "-q", "-c", "side")
    write(origin, "app/settings.txt", "greeting=hello\nfarewell=bye\ncount=4\n")
    write(origin, "checks/test_other.txt", "test_count count 4\n")
    git(origin, "commit", "-q", "-am", "fix: count was off by one", date="2026-10-12")
    side_fix = git(origin, "rev-parse", "HEAD")
    git(origin, "switch", "-q", "main")
    git(origin, "merge", "-q", "--no-ff", "-m", "Merge branch 'side'", "side", date="2026-10-13")
    merge = git(origin, "rev-parse", "HEAD")

    write(origin, "app/settings.txt", "greeting=hello\nfarewell=bye\ncount=4\ncolor=blue\n")
    write(origin, "checks/test_other.txt", "test_count count 4\ntest_color color blue\n")
    git(origin, "commit", "-q", "-am", "Add color setting", date="2026-10-20")
    feature = git(origin, "rev-parse", "HEAD")

    settings = load_settings({"TAMIRHANE_HOME": str(tmp_path / "home")})
    return Toy(
        origin=origin,
        recipe=toy_recipe(origin),
        settings=settings,
        base=git(origin, "rev-parse", f"{fix}^"),
        fix=fix,
        docs=docs,
        feature=feature,
        merge=merge,
        side_fix=side_fix,
    )


@pytest.fixture
def ws(toy):
    """A job's workspace on the toy repository at its broken commit, with the fake test runner."""
    from tamirhane.runtime import Runtime
    from tamirhane.testrun import BaselineStore
    from tamirhane.tree import RepoCache, Tree
    from tamirhane.workspace import Workspace
    from tests.fakes import FakeRunner

    cache, runner = RepoCache(toy.settings), FakeRunner()
    rt = Runtime(settings=toy.settings, cache=cache, sandbox=None, envs=None, runner=runner,
                 baselines=BaselineStore(toy.settings, cache, runner), gate=None, scorer=None)
    tree = Tree.create(cache, toy.recipe, toy.base, toy.settings.home / "jobs" / "j1" / "tree")
    return Workspace(tree, toy.recipe, toy.base, rt)
