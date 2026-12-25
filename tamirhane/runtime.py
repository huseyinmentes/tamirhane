"""Wires the parts together from one Settings object."""

from __future__ import annotations

from dataclasses import dataclass

from tamirhane.config import Settings, load_settings
from tamirhane.envs import EnvStore
from tamirhane.gate import Gate
from tamirhane.recipe import Recipe, available_recipes, load_recipe
from tamirhane.sandbox import Sandbox
from tamirhane.scorer import Scorer
from tamirhane.testrun import BaselineStore, TestRunner
from tamirhane.tree import RepoCache


@dataclass(frozen=True)
class Runtime:
    settings: Settings
    cache: RepoCache
    sandbox: Sandbox
    envs: EnvStore
    runner: TestRunner
    baselines: BaselineStore
    gate: Gate
    scorer: Scorer

    def recipe(self, name: str) -> Recipe:
        return load_recipe(name, self.settings.recipes_dir)

    def recipe_names(self) -> list[str]:
        return available_recipes(self.settings.recipes_dir)


def build_runtime(settings: Settings | None = None) -> Runtime:
    settings = settings or load_settings()
    cache = RepoCache(settings)
    sandbox = Sandbox(settings)
    envs = EnvStore(settings, sandbox, cache)
    runner = TestRunner(settings, sandbox, envs)
    baselines = BaselineStore(settings, cache, runner)
    return Runtime(settings=settings, cache=cache, sandbox=sandbox, envs=envs, runner=runner, baselines=baselines,
                   gate=Gate(settings, cache, runner, baselines), scorer=Scorer(settings, cache, runner, baselines))
