"""Dependency environments, built once with the network on and mounted read-only afterwards.

The agent never installs anything: a recipe's prepare commands run here, before
any agent-written code exists in the picture, and the result is shared by every
later sandbox run that has the same recipe and the same lock files.
"""

from __future__ import annotations

import fcntl
import hashlib
import json
import shutil
from pathlib import Path

from tamirhane.config import Settings
from tamirhane.recipe import Recipe
from tamirhane.sandbox import Mount, Sandbox
from tamirhane.tree import RepoCache

PREPARE_TIMEOUT_S = 1800


class EnvError(RuntimeError):
    pass


class EnvStore:
    def __init__(self, settings: Settings, sandbox: Sandbox, cache: RepoCache):
        self.root = settings.home / "envs"
        self.sandbox = sandbox
        self.cache = cache

    def key(self, recipe: Recipe, commit: str) -> str:
        files = []
        for name in recipe.env_key_files:
            content = self.cache.file_at(recipe, commit, name)
            files.append([name, hashlib.sha256(content).hexdigest() if content is not None else None])
        material = [recipe.image, list(recipe.prepare_commands), list(recipe.prepare_copy_in), files]
        return hashlib.sha256(json.dumps(material).encode()).hexdigest()[:16]

    def ensure(self, recipe: Recipe, commit: str) -> Path:
        """Return the prepared environment for this recipe and commit, building it if needed."""
        path = self.root / f"{recipe.name}-{self.key(recipe, commit)}"
        ready = path / ".ready"
        if ready.exists():
            return path
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / f"{path.name}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # one builder at a time per environment
            if ready.exists():
                return path
            if path.exists():
                shutil.rmtree(path)  # leftover of a failed build
            path.mkdir(parents=True)
            for name in recipe.prepare_copy_in:
                content = self.cache.file_at(recipe, commit, name)
                if content is not None:
                    target = path / name
                    target.parent.mkdir(parents=True, exist_ok=True)
                    target.write_bytes(content)
            self.sandbox.prepare_dir(path)
            if recipe.prepare_commands:
                result = self.sandbox.run(
                    recipe.image,
                    " && ".join(recipe.prepare_commands),
                    mounts=[Mount(path, "/env")],
                    workdir="/env",
                    timeout_s=PREPARE_TIMEOUT_S,
                    network=True,
                    writable_root=True,
                )
                if result.exit_code != 0:
                    reason = "timed out" if result.timed_out else f"exit code {result.exit_code}"
                    raise EnvError(f"prepare for {recipe.name} failed ({reason}):\n{result.output[-2000:]}")
            ready.write_text(json.dumps({"recipe": recipe.name, "commit": commit}) + "\n")
        return path

    def mounts(self, recipe: Recipe, commit: str) -> list[Mount]:
        if not recipe.env_mounts:
            return []
        path = self.ensure(recipe, commit)
        return [Mount(path / m.subdir if m.subdir else path, m.at, readonly=True) for m in recipe.env_mounts]
