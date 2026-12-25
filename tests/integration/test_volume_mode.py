"""Compose mode with real Docker: the data folder is a Docker volume and sandboxes mount parts of it.

The tests need the volume's files to be reachable from this process. That holds for root on a
Linux host with a local daemon; elsewhere (Docker Desktop) they are skipped.
"""

import os
import subprocess
import uuid
from pathlib import Path

import pytest

from tamirhane.config import load_settings
from tamirhane.envs import EnvStore
from tamirhane.gate import Gate
from tamirhane.runtime import build_runtime
from tamirhane.sandbox import Mount, Sandbox
from tamirhane.testrun import BaselineStore, TestRunner
from tamirhane.tree import RepoCache, Tree
from tamirhane.workspace import Workspace

pytestmark = pytest.mark.docker
IMAGE = "alpine:3"


@pytest.fixture
def volume_settings():
    name = f"tamirhane-test-{uuid.uuid4().hex[:10]}"
    subprocess.run(["docker", "volume", "create", name], check=True, capture_output=True)
    try:
        found = subprocess.run(["docker", "volume", "inspect", "-f", "{{.Mountpoint}}", name], check=True, capture_output=True, text=True)
        mountpoint = Path(found.stdout.strip())
        if not os.access(mountpoint, os.W_OK):
            pytest.skip("the volume's files cannot be reached from this process")
        env = {k: v for k, v in os.environ.items() if k.startswith("TAMIRHANE_") or k.lower().endswith("_proxy")}
        env["TAMIRHANE_HOME"] = str(mountpoint)
        env["TAMIRHANE_VOLUME"] = name
        yield load_settings(env)
    finally:
        subprocess.run(["docker", "volume", "rm", "-f", name], capture_output=True)


def test_an_empty_folder_stays_writable_when_it_is_the_working_directory(volume_settings):
    sandbox = Sandbox(volume_settings)
    folder = volume_settings.home / "envs" / "fresh"
    sandbox.prepare_dir(folder)
    result = sandbox.run(IMAGE, "mkdir include && echo made", mounts=[Mount(folder, "/env")], workdir="/env",
                         timeout_s=60, writable_root=True)
    assert (result.exit_code, result.output.strip()) == (0, "made")
    assert (folder / "include").is_dir()


def test_a_role_keeps_its_scratch_files_on_the_data_volume(volume_settings, pyrepo):
    rt = build_runtime(volume_settings)
    tree = Tree.create(rt.cache, pyrepo.recipe, pyrepo.base, volume_settings.home / "jobs" / "j1" / "tree")
    ws = Workspace(tree, pyrepo.recipe, pyrepo.base, rt, scratch=volume_settings.home / "jobs" / "j1" / "tmp-coder")
    assert ws.run_command("echo kept > /tmp/note.txt").startswith("exit code 0")
    assert ws.run_command("cat /tmp/note.txt && rm /tmp/note.txt").splitlines()[1] == "kept"
    assert "[Kept in the repository: tests/new.txt (1 line).]" in ws.run_command("echo new > tests/new.txt", keep=["tests/new.txt"])
    assert tree.changed_files() == ["tests/new.txt"] and ws.run_command("cat tests/new.txt").splitlines()[1] == "new"


def test_the_gate_runs_on_the_data_volume(volume_settings, pyrepo):
    cache = RepoCache(volume_settings)
    sandbox = Sandbox(volume_settings)
    runner = TestRunner(volume_settings, sandbox, EnvStore(volume_settings, sandbox, cache))
    gate = Gate(volume_settings, cache, runner, BaselineStore(volume_settings, cache, runner))
    test_patch = cache.diff(pyrepo.recipe, pyrepo.base, pyrepo.fix, ["tests/test_calc.py"])
    fix_patch = cache.diff(pyrepo.recipe, pyrepo.base, pyrepo.fix, ["calc/__init__.py"])
    report = gate.evaluate(pyrepo.recipe, pyrepo.base, test_patch, fix_patch)
    assert report.verdict == "pass", report.to_json()
    assert report.repro_tests == ["tests.test_calc::test_mul"]
