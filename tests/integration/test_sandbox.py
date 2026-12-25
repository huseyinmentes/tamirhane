import subprocess
from dataclasses import replace

import pytest

from tamirhane.envs import EnvError, EnvStore
from tamirhane.recipe import EnvMount
from tamirhane.sandbox import Mount, Sandbox
from tamirhane.tree import RepoCache
from tests.conftest import toy_recipe

pytestmark = pytest.mark.docker
IMAGE = "alpine:3"


def test_sandbox_is_unprivileged_offline_and_confined(settings):
    sandbox = Sandbox(settings)
    work = settings.home / "w"
    sandbox.prepare_dir(work)
    script = (
        "id -u; "
        "(wget -q -T 3 -O- http://example.com >/dev/null 2>&1 && echo NET || echo NONET); "
        "(touch /etc/x 2>/dev/null && echo ROOT-WRITABLE || echo ROOT-READONLY); "
        "touch /work/made && echo WORK-OK; touch /tmp/t && echo TMP-OK"
    )
    result = sandbox.run(IMAGE, script, mounts=[Mount(work, "/work")], timeout_s=60)
    lines = result.output.split()
    assert result.exit_code == 0 and not result.timed_out
    assert lines[0] != "0"
    assert lines[1:] == ["NONET", "ROOT-READONLY", "WORK-OK", "TMP-OK"]
    assert (work / "made").exists()


def test_readonly_mount_cannot_be_written(settings):
    sandbox = Sandbox(settings)
    ro = settings.home / "ro"
    sandbox.prepare_dir(ro)
    result = sandbox.run(IMAGE, "touch /data/x && echo WROTE || echo REFUSED", mounts=[Mount(ro, "/data", True)], workdir="/", timeout_s=60)
    assert "REFUSED" in result.output and not (ro / "x").exists()


def test_timeout_kills_the_container(settings):
    sandbox = Sandbox(settings)
    result = sandbox.run(IMAGE, "echo started; hostname; sleep 60", workdir="/", timeout_s=3)
    assert result.timed_out and result.exit_code == 124
    assert result.duration_s < 30
    started, container = result.output.split()  # a container's host name is its short id
    assert started == "started" and len(container) == 12
    # only this one: a Tamirhane at work on the same computer has containers of its own
    left = subprocess.run(["docker", "ps", "-q"], capture_output=True, text=True, check=True)
    assert container not in left.stdout.split()


def test_output_is_capped_to_its_tail(settings):
    result = Sandbox(settings).run(IMAGE, "yes line | head -c 3000000; echo THE-END", workdir="/", timeout_s=60)
    assert len(result.output) <= 200_000
    assert result.output.rstrip().endswith("THE-END")


def test_exit_code_is_reported(settings):
    assert Sandbox(settings).run(IMAGE, "exit 7", workdir="/", timeout_s=60).exit_code == 7


def env_recipe(toy, commands):
    return replace(toy_recipe(toy.origin), image=IMAGE, prepare_commands=tuple(commands),
                   prepare_copy_in=("README.md",), env_key_files=("README.md",), env_mounts=(EnvMount("", "/env"),))


def test_environment_is_built_once_and_mounted_readonly(toy, settings):
    recipe = env_recipe(toy, ["echo built >> /env/marker", "test -f /env/README.md"])
    store = EnvStore(settings, Sandbox(settings), RepoCache(settings))
    first = store.ensure(recipe, toy.base)
    second = store.ensure(recipe, toy.base)
    assert first == second and (first / "marker").read_text() == "built\n"
    (mount,) = store.mounts(recipe, toy.base)
    assert (mount.source, mount.target, mount.readonly) == (first, "/env", True)
    # a different key file content means a different environment
    assert store.ensure(recipe, toy.fix) == first  # README is the same in both commits
    assert store.ensure(recipe, f"{toy.docs}^") != first


def test_failed_prepare_raises_and_is_retried_from_scratch(toy, settings):
    store = EnvStore(settings, Sandbox(settings), RepoCache(settings))
    bad = env_recipe(toy, ["echo partial >> /env/marker", "exit 3"])
    with pytest.raises(EnvError, match="exit 3|code 3"):
        store.ensure(bad, toy.base)
    with pytest.raises(EnvError):
        store.ensure(bad, toy.base)
    leftovers = list((settings.home / "envs").glob("toy-*/marker"))
    assert all(p.read_text() == "partial\n" for p in leftovers)  # rebuilt, not appended to
