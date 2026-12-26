"""Getting the Codex program and signing in to it, on request (`tamirhane codex-login`).

Codex is not part of Tamirhane's image: it is large and only people with a ChatGPT
plan need it. The command fetches the one version that this code was tried with,
checks its fingerprint and takes the single program out of the package. Its other
tools stay out on purpose: Codex could not run anything of its own even if asked to.

The sign-in is Codex's own. It is kept in a folder of Tamirhane's, apart from any
Codex the owner uses otherwise, and it is like a password: nothing here reads it.
"""

from __future__ import annotations

import base64
import hashlib
import os
import platform
import shutil
import subprocess
import tarfile
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import httpx

from tamirhane.config import load_settings
from tamirhane.llm.codex import environment, prepare_home

VERSION = "0.180.0"
MEGABYTES = 163  # of the package; the program in it is twice as large


@dataclass(frozen=True)
class Package:
    url: str
    integrity: str  # as the registry publishes it: the algorithm and the base64 of the digest
    member: str  # the program inside


def _package(machine: str, triple: str, integrity: str) -> Package:
    return Package(f"https://registry.npmjs.org/@openai/codex/-/codex-{VERSION}-linux-{machine}.tgz", integrity,
                   f"package/vendor/{triple}-unknown-linux-musl/bin/codex")


PACKAGES = {
    "x86_64": _package("x64", "x86_64", "sha512-J4NDVus5omTCK+onN+a8KFUcXmP2ddc3FB/FPikrGQfIU5eJyMZ/5gu5bvp49+9pbbvx2YwO6VDMqmT+arcyQg=="),
    "aarch64": _package("arm64", "aarch64", "sha512-8biBqj5XLrjfB1PKB5/WlZjKUGhQ8koRBVi5CIRwg97ZXlcd039vizJ3gOfr/3z/0sUaI+9Rx8GVEtS+fsQ5sA=="),
}


class SetupError(RuntimeError):
    """Said to the person who runs the command, so in Turkish."""


def _machine() -> str:
    """This machine as PACKAGES names it, or in words when there is no package for it."""
    system, machine = platform.system(), platform.machine()
    return machine if system == "Linux" else f"{system} {machine}"


def _folder(env: Mapping[str, str]) -> Path:
    return load_settings(env).home / "codex"


def codex_home(env: Mapping[str, str] | None = None) -> Path:
    """Where Codex keeps the sign-in and settings that Tamirhane works with."""
    return _folder(os.environ if env is None else env) / "home"


def find_program(env: Mapping[str, str] | None = None) -> str | None:
    """The Codex to work with: the one TAMIRHANE_CODEX names, or else the one that was fetched."""
    env = os.environ if env is None else env
    own = env.get("TAMIRHANE_CODEX", "").strip()
    path = Path(own) if own else _folder(env) / VERSION / "codex"
    return str(path) if path.is_file() else None


def signed_in(env: Mapping[str, str] | None = None) -> bool:
    return (codex_home(env) / "auth.json").is_file()


def fetch(env: Mapping[str, str] | None = None, *, package_file: Path | None = None, transport: httpx.BaseTransport | None = None) -> str:
    """The path of the Codex program; it is downloaded, or taken from a package that was downloaded before, when it is not there yet."""
    env = os.environ if env is None else env
    if program := find_program(env):
        return program
    known = PACKAGES.get(_machine())
    if known is None:
        raise SetupError(f"bu makine için hazır Codex paketi yok ({_machine()}); kendi kurduğunuz Codex'in yolunu TAMIRHANE_CODEX ile verin")
    folder = _folder(env) / VERSION
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as work:
        archive = Path(work) / "package.tgz"
        if package_file is None:
            _download(known.url, archive, transport)
        else:
            try:
                shutil.copyfile(package_file, archive)
            except OSError as exc:
                raise SetupError(f"paket okunamadı ({package_file}): {exc.strerror or exc}") from None
        if _fingerprint(archive) != known.integrity:
            raise SetupError("paketin parmak izi beklenenle aynı değil; hiçbir şey açılmadı")
        fresh = Path(work) / "codex"
        with tarfile.open(archive) as tar, open(fresh, "wb") as out:  # this one file and nothing else: no path in the package is followed
            shutil.copyfileobj(tar.extractfile(known.member), out)
        fresh.chmod(0o755)
        fresh.replace(folder / "codex")
    return str(folder / "codex")


def _download(url: str, target: Path, transport: httpx.BaseTransport | None) -> None:
    try:
        with httpx.Client(transport=transport, timeout=60.0, follow_redirects=True) as client, client.stream("GET", url) as response:
            response.raise_for_status()
            with open(target, "wb") as out:
                for piece in response.iter_bytes():
                    out.write(piece)
    except httpx.HTTPError as exc:
        raise SetupError(f"Codex indirilemedi ({url}): {exc}") from None


def _fingerprint(path: Path) -> str:
    with open(path, "rb") as file:
        return "sha512-" + base64.b64encode(hashlib.file_digest(file, "sha512").digest()).decode()


def _codex(env: Mapping[str, str] | None, *args: str) -> bool:
    """Runs a command of Codex that talks to the person at the terminal."""
    env = os.environ if env is None else env
    program = find_program(env)
    if program is None:
        raise SetupError("Codex burada kurulu değil; önce codex-login komutunu çalıştırın")
    home = codex_home(env)
    prepare_home(home)
    with tempfile.TemporaryDirectory(prefix="tamirhane-codex-") as state:
        return subprocess.run([program, *args], cwd=state, env=environment(env, home, Path(state))).returncode == 0


def login(env: Mapping[str, str] | None = None) -> bool:
    """The person opens a link, signs in to ChatGPT there and types the code that Codex shows. No key and no password comes by here."""
    return _codex(env, "login", "--device-auth")


def logout(env: Mapping[str, str] | None = None) -> bool:
    return _codex(env, "logout")
