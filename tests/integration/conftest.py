import os
import subprocess

import pytest

from tamirhane.config import load_settings


def docker_available() -> bool:
    try:
        return subprocess.run(["docker", "info"], capture_output=True, timeout=20).returncode == 0
    except (OSError, subprocess.TimeoutExpired):
        return False


def pytest_collection_modifyitems(config, items):
    if docker_available():
        return
    skip = pytest.mark.skip(reason="Docker is not available")
    for item in items:
        if "docker" in item.keywords:
            item.add_marker(skip)


@pytest.fixture
def settings(tmp_path):
    env = {k: v for k, v in os.environ.items() if k.startswith("TAMIRHANE_") or k.lower().endswith("_proxy")}
    env["TAMIRHANE_HOME"] = str(tmp_path / "home")
    env.pop("TAMIRHANE_VOLUME", None)
    return load_settings(env)


# --- a real (tiny) Python project, tested with pytest inside the sandbox -------------------------------

from dataclasses import dataclass  # noqa: E402
from pathlib import Path  # noqa: E402

from tamirhane.config import Settings  # noqa: E402
from tamirhane.recipe import EnvMount, Recipe  # noqa: E402
from tests.conftest import git, write  # noqa: E402

PYTEST = "/env/bin/python -m pytest -q -p no:cacheprovider --junitxml=/out/junit.xml"


@dataclass
class PyRepo:
    origin: Path
    recipe: Recipe
    settings: Settings
    base: str  # mul() is wrong, the existing tests do not notice
    fix: str  # mul() fixed and test_mul added


@pytest.fixture(scope="session")
def pyrepo(tmp_path_factory) -> PyRepo:
    root = tmp_path_factory.mktemp("pyrepo")
    origin = root / "origin"
    origin.mkdir()
    git(origin, "init", "-q", "-b", "main")
    write(origin, "calc/__init__.py", "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * a\n")
    write(origin, "tests/test_calc.py",
          "from calc import add, mul\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\n"
          "def test_mul_identity():\n    assert mul(1, 1) == 1\n")
    write(origin, "tests/test_other.py", "def test_truth():\n    assert True\n")
    git(origin, "add", "-A")
    git(origin, "commit", "-q", "-m", "Initial import", date="2026-10-01")
    base = git(origin, "rev-parse", "HEAD")
    write(origin, "calc/__init__.py", "def add(a, b):\n    return a + b\n\n\ndef mul(a, b):\n    return a * b\n")
    write(origin, "tests/test_calc.py",
          "from calc import add, mul\n\n\ndef test_add():\n    assert add(2, 3) == 5\n\n\n"
          "def test_mul_identity():\n    assert mul(1, 1) == 1\n\n\ndef test_mul():\n    assert mul(2, 3) == 6\n")
    git(origin, "commit", "-q", "-am", "Fix mul() multiplying a by itself", date="2026-10-02")
    fix = git(origin, "rev-parse", "HEAD")

    env = {k: v for k, v in os.environ.items() if k.startswith("TAMIRHANE_") or k.lower().endswith("_proxy")}
    env["TAMIRHANE_HOME"] = str(root / "home")
    env.pop("TAMIRHANE_VOLUME", None)
    recipe = Recipe(
        name="toypy",
        repo_url=str(origin),
        language="python",
        image="python:3.13-slim",
        src_globs=("calc/**",),
        test_globs=("tests/**",),
        prepare_commands=(
            "python -m venv /env",
            "/env/bin/pip install --no-cache-dir --disable-pip-version-check pytest==9.1.1",
        ),
        env_mounts=(EnvMount("", "/env"),),
        test_all=PYTEST,
        test_select=PYTEST + " {files}",
        select_globs=("tests/test_*.py",),
        test_env={"PYTHONPATH": "/work", "PYTHONDONTWRITEBYTECODE": "1"},
        timeout_s=120,
    )
    return PyRepo(origin=origin, recipe=recipe, settings=load_settings(env), base=base, fix=fix)
