"""The evidence gate as an MCP server, asked the way a client asks: through the protocol."""

from __future__ import annotations

import asyncio
import json
import os
import sys

import pytest

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters  # noqa: E402

from tamirhane.gate import CHECK_IDS, Gate  # noqa: E402
from tamirhane.mcp_server import build_server  # noqa: E402
from tamirhane.runtime import Runtime  # noqa: E402
from tamirhane.sandbox import SandboxError  # noqa: E402
from tamirhane.scorer import Scorer  # noqa: E402
from tamirhane.testrun import BaselineStore  # noqa: E402
from tamirhane.tree import RepoCache  # noqa: E402
from tests.fakes import FakeRunner  # noqa: E402


class Kit:
    def __init__(self, toy):
        self.toy = toy
        self.cache, self.runner = RepoCache(toy.settings), FakeRunner()
        baselines = BaselineStore(toy.settings, self.cache, self.runner)

        class ToyRuntime(Runtime):
            def recipe(self, name):
                assert name == "toy"
                return toy.recipe

            def recipe_names(self):
                return ["toy"]

        rt = ToyRuntime(settings=toy.settings, cache=self.cache, sandbox=None, envs=None, runner=self.runner, baselines=baselines,
                        gate=Gate(toy.settings, self.cache, self.runner, baselines),
                        scorer=Scorer(toy.settings, self.cache, self.runner, baselines))
        self.server = build_server(rt)
        # what the maintainer did, split the way the gate wants it
        self.test_patch = self.cache.diff(toy.recipe, toy.base, toy.fix, ["checks/test_main.txt"])
        self.fix_patch = self.cache.diff(toy.recipe, toy.base, toy.fix, ["app/settings.txt"])

    def ask(self, tool: str, **arguments):
        async def go():
            async with Client(self.server) as client:
                return await client.call_tool(tool, arguments)

        return asyncio.run(go())

    def check(self, **changed):
        arguments = {"recipe": "toy", "base_commit": self.toy.base, "test_patch": self.test_patch, "fix_patch": self.fix_patch}
        return self.ask("gate_check", **(arguments | changed))


@pytest.fixture
def kit(toy):
    return Kit(toy)


def said(answer) -> str:
    return "\n".join(block.text for block in answer.content)


def test_the_two_tools_say_what_they_need(kit):
    async def go():
        async with Client(kit.server) as client:
            return (await client.list_tools()).tools, client.instructions

    tools, instructions = asyncio.run(go())
    by_name = {tool.name: tool for tool in tools}
    assert set(by_name) == {"gate_check", "list_recipes"}
    schema = by_name["gate_check"].input_schema
    assert set(schema["required"]) == {"recipe", "base_commit", "test_patch", "fix_patch"}
    assert all(schema["properties"][name].get("description") for name in schema["required"])
    assert all(check_id in by_name["gate_check"].description for check_id in CHECK_IDS)
    assert "gate_check" in instructions


def test_recipes_tell_which_paths_are_tests_and_which_are_source(kit):
    answer = kit.ask("list_recipes")
    assert not answer.is_error
    assert answer.structured_content == {
        "recipes": [
            {
                "name": "toy",
                "language": "toy",
                "repository": kit.toy.recipe.repo_url,
                "source_paths": ["app/**"],
                "test_paths": ["checks/**"],
            }
        ]
    }


def test_the_maintainers_fix_passes_all_five_checks(kit):
    answer = kit.check()
    assert not answer.is_error
    report = answer.structured_content
    assert report["verdict"] == "pass"
    assert [(check["id"], check["status"]) for check in report["checks"]] == [(check_id, "pass") for check_id in CHECK_IDS]
    assert report["repro_tests"] == ["test_main::test_greeting"]
    assert json.loads(said(answer)) == report  # a client that reads only the text gets the same report


def test_a_fix_that_does_not_fix_is_an_answer_not_an_error(kit):
    answer = kit.check(fix_patch=kit.fix_patch.replace("+greeting=hello", "+greeting=hullo"))
    assert not answer.is_error
    report = answer.structured_content
    assert report["verdict"] == "fail"
    failed = next(check for check in report["checks"] if check["status"] == "fail")
    assert (failed["id"], failed["reason"]) == ("passes_with_fix", "repro_still_fails")


def test_a_short_commit_id_is_enough(kit):
    assert kit.check(base_commit=kit.toy.base[:10]).structured_content["verdict"] == "pass"


@pytest.mark.parametrize("commit", ["--help", "main", "HEAD~1", "", "abc", "-c core.pager=x"])
def test_base_commit_has_to_be_a_commit_id(kit, commit):
    answer = kit.check(base_commit=commit)
    assert answer.is_error
    assert "base_commit" in said(answer)
    assert kit.runner.calls == []


def test_a_commit_the_repository_does_not_have_is_named(kit):
    answer = kit.check(base_commit="0123456789abcdef0123456789abcdef01234567")
    assert answer.is_error
    assert "0123456789abcdef0123456789abcdef01234567" in said(answer)
    assert "toy" in said(answer)
    assert kit.runner.calls == []


def test_only_known_recipes_are_run(kit, tmp_path):
    own = tmp_path / "mine.toml"
    own.write_text('name = "mine"\n')
    for recipe in ("nope", "../toy", str(own)):
        answer = kit.check(recipe=recipe)
        assert answer.is_error
        assert "known recipes: toy" in said(answer)
    assert kit.runner.calls == []


def test_a_sandbox_that_cannot_run_is_said_plainly(kit):
    def broken(*args, **kwargs):
        raise SandboxError("docker could not run the container: Cannot connect to the Docker daemon")

    kit.runner.run = broken
    answer = kit.check()
    assert answer.is_error
    assert "Cannot connect to the Docker daemon" in said(answer)


def test_the_command_serves_over_stdio(tmp_path):
    server = StdioServerParameters(
        command=sys.executable,
        args=["-m", "tamirhane", "mcp"],
        env={**os.environ, "TAMIRHANE_HOME": str(tmp_path / "home")},
    )

    async def go():
        async with Client(server) as client:
            tools = await client.list_tools()
            return [tool.name for tool in tools.tools], await client.call_tool("list_recipes", {})

    names, recipes = asyncio.run(go())
    assert sorted(names) == ["gate_check", "list_recipes"]
    assert {recipe["name"] for recipe in recipes.structured_content["recipes"]} >= {"loguru", "marked"}
