from dataclasses import replace
from pathlib import Path

import pytest

from tamirhane.config import load_settings
from tamirhane.sandbox import Mount, Sandbox, SandboxError


def settings(tmp_path, **env):
    return load_settings({"TAMIRHANE_HOME": str(tmp_path), "TAMIRHANE_SANDBOX_USER": "1000:1000", **env})


def args_for(sandbox, **kw):
    kw.setdefault("mounts", ())
    kw.setdefault("env", None)
    kw.setdefault("workdir", "/work")
    kw.setdefault("network", False)
    kw.setdefault("writable_root", False)
    return sandbox.build_args("img:1", "echo hi", name="box", **kw)


def pairs(args):
    return list(zip(args, args[1:]))


def test_default_run_is_locked_down(tmp_path):
    s = settings(tmp_path, HTTPS_PROXY="http://proxy:1", TAMIRHANE_CA_BUNDLE="/ca.crt")
    args = args_for(Sandbox(s))
    assert args[:3] == ["docker", "run", "--rm"]
    assert args[-4:] == ["img:1", "sh", "-c", "echo hi"]
    for expected in [
        ("--network", "none"),
        ("--user", "1000:1000"),
        ("--cap-drop", "ALL"),
        ("--security-opt", "no-new-privileges"),
        ("--pids-limit", "512"),
        ("--cpus", "2.0"),
        ("--memory", "2g"),
        ("--name", "box"),
    ]:
        assert expected in pairs(args)
    assert "--read-only" in args
    assert not any("proxy" in a.lower() or "ca.crt" in a for a in args)  # nothing network related leaks in


def test_prepare_run_gets_network_proxy_and_certificates(tmp_path):
    s = settings(tmp_path, HTTPS_PROXY="http://proxy:1", TAMIRHANE_PREPARE_NETWORK="host", TAMIRHANE_CA_BUNDLE="/ca.crt")
    args = args_for(Sandbox(s), network=True, writable_root=True)
    assert ("--network", "host") in pairs(args)
    assert ("-e", "HTTPS_PROXY=http://proxy:1") in pairs(args)
    assert any(a.startswith("PIP_CERT=") for a in args) and any(a.startswith("NODE_EXTRA_CA_CERTS=") for a in args)
    assert "--read-only" not in args


def test_bind_mounts(tmp_path):
    sandbox = Sandbox(settings(tmp_path))
    args = args_for(sandbox, mounts=[Mount(tmp_path / "t", "/work"), Mount(tmp_path / "e", "/env", readonly=True)])
    assert ("--mount", f"type=bind,src={tmp_path / 't'},dst=/work") in pairs(args)
    assert ("--mount", f"type=bind,src={tmp_path / 'e'},dst=/env,readonly") in pairs(args)


def test_volume_mode_mounts_subpaths_of_the_data_volume(tmp_path):
    sandbox = Sandbox(settings(tmp_path, TAMIRHANE_VOLUME="th_data"))
    args = args_for(sandbox, mounts=[Mount(tmp_path / "runs" / "a" / "tree", "/work"), Mount(tmp_path / "envs" / "x", "/env", True)])
    assert ("--mount", "type=volume,src=th_data,dst=/work,volume-subpath=runs/a/tree,volume-nocopy") in pairs(args)
    assert ("--mount", "type=volume,src=th_data,dst=/env,volume-subpath=envs/x,volume-nocopy,readonly") in pairs(args)


def test_volume_mounts_never_take_files_or_owners_from_the_image(tmp_path):
    """Docker fills an empty volume folder from the image path it is mounted on, owner included. Mounted on the
    working directory, which Docker creates as root, an empty folder would stop being writable for the sandbox user."""
    sandbox = Sandbox(settings(tmp_path, TAMIRHANE_VOLUME="th_data", TAMIRHANE_CA_BUNDLE="/ca.crt"))
    args = args_for(sandbox, mounts=[Mount(tmp_path / "envs" / "x", "/env")], workdir="/env", network=True)
    mounts = [spec for flag, spec in pairs(args) if flag == "--mount"]
    assert len(mounts) == 2  # the environment and the certificates
    assert all("volume-nocopy" in spec.split(",") for spec in mounts)


def test_volume_mode_refuses_paths_outside_the_data_folder(tmp_path):
    sandbox = Sandbox(settings(tmp_path / "home", TAMIRHANE_VOLUME="th_data"))
    with pytest.raises(SandboxError, match="outside"):
        args_for(sandbox, mounts=[Mount(Path("/etc"), "/work")])


def test_environment_and_workdir_are_passed(tmp_path):
    args = args_for(Sandbox(settings(tmp_path)), env={"PYTHONPATH": "/work"}, workdir="/work/sub")
    assert ("-e", "PYTHONPATH=/work") in pairs(args) and ("--workdir", "/work/sub") in pairs(args)
    assert ("-e", "HOME=/tmp") in pairs(args)


def test_a_folder_mounted_on_tmp_takes_the_place_of_the_sandboxs_own(tmp_path):
    sandbox = Sandbox(settings(tmp_path))
    assert "--tmpfs" in args_for(sandbox)
    args = args_for(sandbox, mounts=[Mount(tmp_path / "t", "/work"), Mount(tmp_path / "s", "/tmp")])
    assert ("--mount", f"type=bind,src={tmp_path / 's'},dst=/tmp") in pairs(args)
    assert "--tmpfs" not in args and "--read-only" in args  # Docker refuses two mounts in one place


def test_limits_follow_settings(tmp_path):
    s = replace(settings(tmp_path), cpus=1.0, memory="512m", pids_limit=64)
    args = args_for(Sandbox(s))
    assert ("--cpus", "1.0") in pairs(args) and ("--memory", "512m") in pairs(args) and ("--pids-limit", "64") in pairs(args)


# ---------------------------------------------------------------- when Docker itself fails


def fake_docker(tmp_path, script: str) -> str:
    path = tmp_path / "fake-docker"
    path.write_text("#!/bin/sh\n" + script, encoding="utf-8")
    path.chmod(0o755)
    return str(path)


@pytest.mark.parametrize("said", [
    "docker: Cannot connect to the Docker daemon at unix:///var/run/docker.sock. Is the docker daemon running?",
    'time="2026-12-25T02:14:11Z" level=error msg="error waiting for container: unexpected EOF"',
    "docker: Error response from daemon: No such image: tamirhane-env:1.",
])
def test_a_run_that_docker_could_not_carry_out_is_an_error_not_a_result(tmp_path, said):
    # Seen on 25 December: the daemon stopped in the middle of the exam and 48 decisions read "no test report".
    docker = fake_docker(tmp_path, f"echo '....... [ 67%]'\necho '{said}' >&2\nexit 125\n")
    sandbox = Sandbox(settings(tmp_path, TAMIRHANE_DOCKER=docker))
    with pytest.raises(SandboxError) as caught:
        sandbox.run("img:1", "pytest")
    assert said[:40] in str(caught.value)


def test_a_command_that_exits_125_by_itself_is_still_a_result(tmp_path):
    docker = fake_docker(tmp_path, "echo 'bisect says skip'\nexit 125\n")
    result = Sandbox(settings(tmp_path, TAMIRHANE_DOCKER=docker)).run("img:1", "exit 125")
    assert (result.exit_code, result.timed_out) == (125, False) and "bisect says skip" in result.output


def test_a_failing_command_is_a_result(tmp_path):
    docker = fake_docker(tmp_path, "echo 'docker: is mentioned by a test name'\nexit 1\n")
    result = Sandbox(settings(tmp_path, TAMIRHANE_DOCKER=docker)).run("img:1", "pytest")
    assert result.exit_code == 1
