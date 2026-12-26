"""Getting Codex and signing in to it, tested with a small made-up package and a made-up program."""

import base64
import hashlib
import io
import json
import sys
import tarfile
from pathlib import Path

import httpx
import pytest

from tamirhane.llm import codex_setup
from tamirhane.llm.codex_setup import SetupError, codex_home, fetch, find_program, login, logout, signed_in

PROGRAM = b"#!/bin/sh\necho codex\n"


def package(members):
    data = io.BytesIO()
    with tarfile.open(fileobj=data, mode="w:gz") as tar:
        for name, content in members.items():
            info = tarfile.TarInfo(name)
            info.size, info.mode = len(content), 0o644
            tar.addfile(info, io.BytesIO(content))
    return data.getvalue()


@pytest.fixture
def env(tmp_path):
    return {"TAMIRHANE_HOME": str(tmp_path / "home")}


@pytest.fixture
def offered(monkeypatch):
    """A package that is known by its fingerprint, and the requests made for it."""
    member = "package/vendor/x86_64-unknown-linux-musl/bin/codex"
    data = package({"package/package.json": b"{}", "../../evil": b"evil", member + "-code-mode-host": b"other", member: PROGRAM})
    known = codex_setup.Package("https://registry.example/codex.tgz", "sha512-" + base64.b64encode(hashlib.sha512(data).digest()).decode(), member)
    monkeypatch.setattr(codex_setup, "PACKAGES", {"x86_64": known})
    monkeypatch.setattr(codex_setup, "_machine", lambda: "x86_64")
    asked = []

    def serve(request):
        asked.append(str(request.url))
        return httpx.Response(200, content=serve.data)

    serve.data = data
    return httpx.MockTransport(serve), asked, serve


def files(folder):
    return sorted(str(path.relative_to(folder)) for path in Path(folder).rglob("*") if path.is_file())


def test_only_the_program_is_taken_out_of_the_package(env, offered):
    transport, asked, _ = offered
    assert find_program(env) is None
    program = fetch(env, transport=transport)
    assert Path(program).read_bytes() == PROGRAM and Path(program).stat().st_mode & 0o111 == 0o111 and find_program(env) == program
    assert files(env["TAMIRHANE_HOME"]) == [f"codex/{codex_setup.VERSION}/codex"]  # no archive, no other tool, nothing outside
    assert asked == ["https://registry.example/codex.tgz"]
    assert fetch(env, transport=transport) == program and len(asked) == 1  # it is fetched once


def test_package_with_another_fingerprint_is_refused(env, offered):
    transport, _, serve = offered
    serve.data = package({"package/vendor/x86_64-unknown-linux-musl/bin/codex": b"something else"})
    with pytest.raises(SetupError, match="parmak izi"):
        fetch(env, transport=transport)
    assert find_program(env) is None and files(env["TAMIRHANE_HOME"]) == []


@pytest.mark.parametrize("answer", [lambda request: httpx.Response(503), lambda request: (_ for _ in ()).throw(httpx.ConnectError("no route"))])
def test_download_that_fails_is_a_clean_error(env, offered, answer):
    with pytest.raises(SetupError, match="indirilemedi"):
        fetch(env, transport=httpx.MockTransport(answer))
    assert files(env["TAMIRHANE_HOME"]) == []


def test_package_can_come_from_a_file(env, offered, tmp_path):
    _, asked, serve = offered
    own = tmp_path / "codex.tgz"
    own.write_bytes(serve.data)
    assert Path(fetch(env, package_file=own)).read_bytes() == PROGRAM and asked == [] and own.exists()
    own.write_bytes(b"not the package")
    Path(find_program(env)).unlink()
    with pytest.raises(SetupError, match="parmak izi"):  # the same check holds
        fetch(env, package_file=own)
    with pytest.raises(SetupError, match="nowhere.tgz"):
        fetch(env, package_file=tmp_path / "nowhere.tgz")


def test_machine_without_a_package_is_told_what_to_do(env, offered, monkeypatch):
    monkeypatch.setattr(codex_setup, "_machine", lambda: "Darwin arm64")
    with pytest.raises(SetupError) as caught:
        fetch(env)
    assert "Darwin arm64" in str(caught.value) and "TAMIRHANE_CODEX" in str(caught.value)


def test_the_real_packages_are_pinned():
    assert set(codex_setup.PACKAGES) == {"x86_64", "aarch64"}
    for known in codex_setup.PACKAGES.values():
        assert known.url.startswith("https://registry.npmjs.org/@openai/codex/-/") and codex_setup.VERSION in known.url
        assert len(base64.b64decode(known.integrity.removeprefix("sha512-"))) == 64


@pytest.fixture
def own_program(env, tmp_path):
    """A program of the user's own that plays the sign-in: it writes down how it was called."""
    program = tmp_path / "codex"
    program.write_text(f"#!{sys.executable} -I\n" + '''
import json, os, sys
from pathlib import Path
home = Path(os.environ["CODEX_HOME"])
Path(sys.argv[0] + ".log").write_text(json.dumps({"args": sys.argv[1:], "env": dict(os.environ), "settings": (home / "config.toml").exists()}))
if (home / "refuse").exists():
    sys.exit(1)
if sys.argv[1] == "login":
    (home / "auth.json").write_text("{}")
if sys.argv[1] == "logout":
    (home / "auth.json").unlink()
''')
    program.chmod(0o755)
    env.update({"TAMIRHANE_CODEX": str(program), "PATH": "/usr/bin:/bin", "OPENAI_API_KEY": "secret", "GEMINI_API_KEY": "secret"})
    return lambda: json.loads(Path(f"{program}.log").read_text())


def test_own_program_is_used_when_it_is_named(env, own_program):
    assert find_program(env) == env["TAMIRHANE_CODEX"] == fetch(env)
    assert find_program({**env, "TAMIRHANE_CODEX": "/no/such/codex"}) is None


def test_sign_in_is_codexs_own_with_a_home_of_its_own(env, own_program):
    assert not signed_in(env)
    assert login(env) is True and signed_in(env)
    called = own_program()
    assert called["args"] == ["login", "--device-auth"] and called["settings"]
    assert called["env"]["CODEX_HOME"] == str(codex_home(env)) and "secret" not in called["env"].values()
    assert codex_home(env).stat().st_mode & 0o077 == 0  # the sign-in is like a password


def test_sign_in_that_does_not_come_about(env, own_program):
    codex_home(env).mkdir(parents=True)
    (codex_home(env) / "refuse").touch()
    assert login(env) is False and not signed_in(env)


def test_sign_out(env, own_program):
    login(env)
    assert logout(env) is True and not signed_in(env) and own_program()["args"] == ["logout"]


def test_sign_in_needs_the_program(env):
    with pytest.raises(SetupError, match="codex-login"):
        login(env)
