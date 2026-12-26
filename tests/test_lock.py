"""The image installs exactly the versions the tests ran with; the lock has to keep up with pyproject.toml."""
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parent.parent


def _locked():
    return dict(re.findall(r"^([a-z0-9.-]+)==([^ \\;]+)", (ROOT / "requirements.lock").read_text(), re.M))


def test_every_dependency_of_the_image_is_locked_at_an_allowed_version():
    project = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]
    wanted = project["dependencies"] + project["optional-dependencies"]["claude"] + project["optional-dependencies"]["mcp"]
    locked = _locked()
    for line in wanted:
        name, least = line.split(">=")
        assert tuple(map(int, locked[name].split("."))) >= tuple(map(int, least.split("."))), line


def test_every_locked_file_carries_its_hash():
    text = (ROOT / "requirements.lock").read_text()
    packages = re.split(r"^(?=[a-z0-9.-]+==)", text, flags=re.M)[1:]
    assert packages and all("--hash=sha256:" in p for p in packages)


def test_the_image_installs_from_the_lock():
    dockerfile = (ROOT / "Dockerfile").read_text()
    assert "--require-hashes -r /src/requirements.lock" in dockerfile and "--no-deps /src" in dockerfile
    assert "!requirements.lock" in (ROOT / ".dockerignore").read_text().split()
