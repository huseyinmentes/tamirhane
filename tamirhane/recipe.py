"""A recipe ("tarif") tells Tamirhane how to prepare and test one repository."""

from __future__ import annotations

import tomllib
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath

RECIPE_DIR = Path(__file__).parent / "recipes"


class RecipeError(ValueError):
    pass


@dataclass(frozen=True)
class EnvMount:
    subdir: str  # directory inside the prepared environment ("" = the whole environment)
    at: str  # where the sandbox sees it, read-only


@dataclass(frozen=True)
class Recipe:
    name: str
    repo_url: str
    language: str
    image: str
    src_globs: tuple[str, ...]
    test_globs: tuple[str, ...]
    env_key_files: tuple[str, ...] = ()
    prepare_copy_in: tuple[str, ...] = ()
    prepare_commands: tuple[str, ...] = ()
    env_mounts: tuple[EnvMount, ...] = ()
    build_commands: tuple[str, ...] = ()
    test_all: str = ""
    test_select: str | None = None
    select_globs: tuple[str, ...] = ()
    test_env: dict[str, str] = field(default_factory=dict)
    timeout_s: int = 600
    exam: dict = field(default_factory=dict)

    def is_test_path(self, path: str) -> bool:
        return _matches(path, self.test_globs)

    def is_src_path(self, path: str) -> bool:
        return _matches(path, self.src_globs) and not self.is_test_path(path)

    def select_files(self, changed: Iterable[str]) -> list[str] | None:
        """Test files worth running alone for these changed paths; None means run everything."""
        if not self.test_select:
            return None
        files = [p for p in changed if _matches(p, self.select_globs)]
        return files or None


def _matches(path: str, globs: Iterable[str]) -> bool:
    candidate = PurePosixPath(path)
    return any(candidate.full_match(glob) for glob in globs)


def available_recipes() -> list[str]:
    return sorted(p.stem for p in RECIPE_DIR.glob("*.toml"))


def load_recipe(name_or_path: str | Path) -> Recipe:
    path = Path(name_or_path)
    if not (isinstance(name_or_path, Path) or path.suffix == ".toml"):
        path = RECIPE_DIR / f"{name_or_path}.toml"
        if not path.exists():
            known = ", ".join(available_recipes())
            raise RecipeError(f"unknown recipe {name_or_path!r}; known recipes: {known}")
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise RecipeError(f"cannot read recipe {path}: {exc}") from exc

    def need(table: dict, key: str, where: str = "") -> object:
        if key not in table:
            raise RecipeError(f"recipe {path.name}: missing required key {where}{key}")
        return table[key]

    prepare = data.get("prepare", {})
    test = data.get("test", {})
    return Recipe(
        name=str(need(data, "name")),
        repo_url=str(need(data, "repo_url")),
        language=str(need(data, "language")),
        image=str(need(data, "image")),
        src_globs=tuple(need(data, "src_globs")),
        test_globs=tuple(need(data, "test_globs")),
        env_key_files=tuple(prepare.get("key_files", ())),
        prepare_copy_in=tuple(prepare.get("copy_in", ())),
        prepare_commands=tuple(prepare.get("commands", ())),
        env_mounts=tuple(EnvMount(m.get("subdir", ""), m["at"]) for m in data.get("env_mount", ())),
        build_commands=tuple(test.get("build", ())),
        test_all=str(need(test, "all", "test.")),
        test_select=test.get("select"),
        select_globs=tuple(test.get("select_globs", ())),
        test_env={str(k): str(v) for k, v in test.get("env", {}).items()},
        timeout_s=int(test.get("timeout_s", 600)),
        exam=data.get("exam", {}),
    )
