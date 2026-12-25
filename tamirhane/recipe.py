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
    build_before_commands: bool = False  # an agent's commands start with a fresh build too, not only the tests
    test_all: str = ""
    test_select: str | None = None
    select_globs: tuple[str, ...] = ()
    test_env: dict[str, str] = field(default_factory=dict)
    timeout_s: int = 600
    exam: dict = field(default_factory=dict)
    notes: str = ""  # what an agent should know about working in this repository
    example_fences: tuple[str, ...] = ()  # the code blocks of a bug report that can be played (example.py)
    example_run: str = ""  # the program that plays them
    example_program: str = ""  # their file name when each of them is a program of its own, run whole and not by a player
    example_program_has: str = ""  # what such a block contains; one without it is only a piece of code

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


def available_recipes(extra_dir: Path | None = None) -> list[str]:
    """Names of the built-in recipes and of those in the user's own directory."""
    folders = [RECIPE_DIR] + ([Path(extra_dir)] if extra_dir else [])
    return sorted({p.stem for folder in folders for p in folder.glob("*.toml")})


def load_recipe(name_or_path: str | Path, extra_dir: Path | None = None) -> Recipe:
    """Load a recipe by name (the user's own directory wins over the built-in ones) or from a .toml path."""
    path = Path(name_or_path)
    if not (isinstance(name_or_path, Path) or path.suffix == ".toml"):
        folders = ([Path(extra_dir)] if extra_dir else []) + [RECIPE_DIR]
        found = next((f / f"{name_or_path}.toml" for f in folders if (f / f"{name_or_path}.toml").exists()), None)
        if found is None:
            known = ", ".join(available_recipes(extra_dir))
            raise RecipeError(f"unknown recipe {name_or_path!r}; known recipes: {known}")
        path = found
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
    example = data.get("example", {})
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
        build_before_commands=bool(test.get("build_before_commands", False)),
        test_all=str(need(test, "all", "test.")),
        test_select=test.get("select"),
        select_globs=tuple(test.get("select_globs", ())),
        test_env={str(k): str(v) for k, v in test.get("env", {}).items()},
        timeout_s=int(test.get("timeout_s", 600)),
        exam=data.get("exam", {}),
        notes=str(data.get("notes", "")).strip(),
        example_fences=tuple(example.get("fences", ())),
        example_run=str(example.get("run", "")),
        example_program=str(example.get("program", "")),
        example_program_has=str(example.get("program_has", "")),
    )
