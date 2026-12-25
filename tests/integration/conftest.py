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
