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
    assert ("--mount", "type=volume,src=th_data,dst=/work,volume-subpath=runs/a/tree") in pairs(args)
    assert ("--mount", "type=volume,src=th_data,dst=/env,volume-subpath=envs/x,readonly") in pairs(args)


def test_volume_mode_refuses_paths_outside_the_data_folder(tmp_path):
    sandbox = Sandbox(settings(tmp_path / "home", TAMIRHANE_VOLUME="th_data"))
    with pytest.raises(SandboxError, match="outside"):
        args_for(sandbox, mounts=[Mount(Path("/etc"), "/work")])


def test_environment_and_workdir_are_passed(tmp_path):
    args = args_for(Sandbox(settings(tmp_path)), env={"PYTHONPATH": "/work"}, workdir="/work/sub")
    assert ("-e", "PYTHONPATH=/work") in pairs(args) and ("--workdir", "/work/sub") in pairs(args)
    assert ("-e", "HOME=/tmp") in pairs(args)


def test_limits_follow_settings(tmp_path):
    s = replace(settings(tmp_path), cpus=1.0, memory="512m", pids_limit=64)
    args = args_for(Sandbox(s))
    assert ("--cpus", "1.0") in pairs(args) and ("--memory", "512m") in pairs(args) and ("--pids-limit", "64") in pairs(args)
