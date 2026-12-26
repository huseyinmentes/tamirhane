"""The evidence gate as an MCP server, asked the way a client asks: through the protocol."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import threading
from dataclasses import replace

import pytest

pytest.importorskip("mcp")

from mcp import Client, StdioServerParameters  # noqa: E402

from tamirhane.gate import CHECK_IDS, Gate  # noqa: E402
from tamirhane import mcp_server  # noqa: E402
from tamirhane.mcp_server import build_server  # noqa: E402
from tamirhane.runtime import Runtime  # noqa: E402
from tamirhane.sandbox import SandboxError  # noqa: E402
from tamirhane.scorer import Scorer  # noqa: E402
from tamirhane.testrun import BaselineStore  # noqa: E402
from tamirhane.tree import RepoCache  # noqa: E402
from tests.conftest import git  # noqa: E402
from tests.fakes import FakeRunner, FakeSandbox, NoEnvs  # noqa: E402


class Kit:
    def __init__(self, toy, recipe=None):
        self.toy = toy
        self.cache, self.runner = RepoCache(toy.settings), FakeRunner()
        baselines = BaselineStore(toy.settings, self.cache, self.runner)

        class ToyRuntime(Runtime):
            def recipe(self, name):
                assert name == "toy"
                return recipe or toy.recipe

            def recipe_names(self):
                return ["toy"]

        rt = ToyRuntime(settings=toy.settings, cache=self.cache, sandbox=FakeSandbox(), envs=NoEnvs(), runner=self.runner, baselines=baselines,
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


def test_the_tools_say_what_they_need(kit):
    async def go():
        async with Client(kit.server) as client:
            return (await client.list_tools()).tools, client.instructions

    tools, instructions = asyncio.run(go())
    by_name = {tool.name: tool for tool in tools}
    assert set(by_name) == {"gate_check", "gate_result", "list_recipes"}
    schema = by_name["gate_check"].input_schema
    assert set(schema["required"]) == {"recipe", "base_commit", "test_patch", "fix_patch"}
    assert all(schema["properties"][name].get("description") for name in [*schema["required"], "report"])
    assert all(check_id in by_name["gate_check"].description for check_id in CHECK_IDS)
    assert "gate_result" in by_name["gate_check"].description  # where to go when the verdict is not in yet
    assert by_name["gate_result"].input_schema["required"] == ["check_id"]
    assert "gate_check" in instructions and "gate_result" in instructions and "report_example" in instructions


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
    assert (report["state"], report["verdict"]) == ("done", "pass")
    assert [(check["id"], check["status"]) for check in report["checks"]] == [(check_id, "pass") for check_id in CHECK_IDS]
    assert report["repro_tests"] == ["test_main::test_greeting"]
    assert json.loads(said(answer)) == report  # a client that reads only the text gets the same report


REPORT = "The greeting is misspelled.\n\n```python\ngreet()\n```\n"


@pytest.fixture
def playing(toy):
    """A server whose recipe can play the example of a report."""
    return Kit(toy, replace(toy.recipe, language="python", example_fences=("python", "py"), example_run="py"))


def test_with_the_report_the_answer_also_says_what_its_own_example_does(playing):
    answer = playing.check(report=REPORT).structured_content
    assert answer["verdict"] == "pass"
    assert answer["report_example"] == "greet()\nbefore: helo\nafter:  hello\n"
    assert "report_example" not in playing.check().structured_content


def test_the_example_is_no_part_of_the_verdict(playing):
    answer = playing.check(report=REPORT, fix_patch=playing.fix_patch.replace("+greeting=hello", "+greeting=hullo")).structured_content
    assert answer["verdict"] == "fail" and "after:  hullo" in answer["report_example"]


def test_a_fix_that_rewrites_the_new_test_gets_its_verdict_with_a_report_too(playing):
    new = "--- /dev/null\n+++ b/checks/test_new.txt\n@@ -0,0 +1 @@\n+test_greeting greeting hello\n"
    test_patch = f"diff --git a/checks/test_new.txt b/checks/test_new.txt\nnew file mode 100644\n{new}"
    fix_patch = ("diff --git a/checks/test_new.txt b/checks/test_new.txt\n--- a/checks/test_new.txt\n+++ b/checks/test_new.txt\n"
                 "@@ -1 +1 @@\n-test_greeting greeting hello\n+test_greeting greeting helo\n")
    without = playing.check(test_patch=test_patch, fix_patch=fix_patch).structured_content
    assert (without["verdict"], without["checks"][0]["reason"]) == ("fail", "fix_touches_tests")
    answer = playing.check(test_patch=test_patch, fix_patch=fix_patch, report=REPORT)
    assert not answer.is_error, said(answer)
    assert (answer.structured_content["verdict"], answer.structured_content["checks"]) == ("fail", without["checks"])
    assert "could not" in answer.structured_content["report_example"]


def test_a_report_with_nothing_to_play_says_why(kit, playing):
    assert "python, py" in playing.check(report="It says helo.").structured_content["report_example"]
    assert "recipe" in kit.check(report=REPORT).structured_content["report_example"]  # its recipe does not say how


def test_a_report_whose_code_is_no_whole_program_says_so(toy):
    whole = Kit(toy, replace(toy.recipe, language="toylang", example_fences=("python",), example_run="run it", example_program="main.toy", example_program_has="main("))
    answer = whole.check(report=REPORT).structured_content["report_example"]
    assert "whole program" in answer and "main(" in answer and "python" in answer
    assert "whole program" in whole.check(report="It says helo.").structured_content["report_example"]


def test_a_fix_that_does_not_fix_is_an_answer_not_an_error(kit):
    answer = kit.check(fix_patch=kit.fix_patch.replace("+greeting=hello", "+greeting=hullo"))
    assert not answer.is_error
    report = answer.structured_content
    assert report["verdict"] == "fail"
    failed = next(check for check in report["checks"] if check["status"] == "fail")
    assert (failed["id"], failed["reason"]) == ("passes_with_fix", "repro_still_fails")


# ---------------------------------------------------------------- a check takes longer than a client waits


class SlowRuns:
    """Makes every test run of the kit wait until `go` is set, like a suite that takes minutes."""

    def __init__(self, kit):
        self.go, self.entered, self.inside, self.most_at_once = threading.Event(), threading.Event(), 0, 0
        lock, real_run = threading.Lock(), kit.runner.run

        def slow(*args, **kwargs):
            with lock:
                self.inside += 1
                self.most_at_once = max(self.most_at_once, self.inside)
            self.entered.set()
            try:
                assert self.go.wait(10), "the test never let the run go on"
                return real_run(*args, **kwargs)
            finally:
                with lock:
                    self.inside -= 1

        kit.runner.run = slow


def test_a_long_check_answers_running_and_gate_result_brings_the_verdict(kit):
    slow = SlowRuns(kit)
    first = kit.check(wait_s=0.05)
    assert not first.is_error
    assert first.structured_content["state"] == "running" and "verdict" not in first.structured_content
    check_id = first.structured_content["check_id"]
    again = kit.ask("gate_result", check_id=check_id, wait_s=0.05)
    assert again.structured_content == first.structured_content  # still running, same id
    slow.go.set()
    last = kit.ask("gate_result", check_id=check_id, wait_s=10)
    assert (last.structured_content["state"], last.structured_content["verdict"]) == ("done", "pass")
    assert last.structured_content["check_id"] == check_id
    assert kit.ask("gate_result", check_id=check_id).structured_content == last.structured_content  # a verdict stays


def test_checks_run_one_at_a_time(kit):
    slow = SlowRuns(kit)
    ids = [kit.check(wait_s=0.05).structured_content["check_id"] for _ in range(3)]
    assert len(set(ids)) == 3 and slow.entered.wait(5)
    slow.go.set()
    assert [kit.ask("gate_result", check_id=i, wait_s=10).structured_content["verdict"] for i in ids] == ["pass"] * 3
    assert slow.most_at_once == 1


def test_a_sandbox_that_breaks_during_a_long_check_is_said_by_gate_result(kit):
    release = threading.Event()

    def broken(*args, **kwargs):
        release.wait(10)
        raise SandboxError("docker could not run the container: Cannot connect to the Docker daemon")

    kit.runner.run = broken
    check_id = kit.check(wait_s=0.05).structured_content["check_id"]
    release.set()
    answer = kit.ask("gate_result", check_id=check_id, wait_s=10)
    assert answer.is_error and "Cannot connect to the Docker daemon" in said(answer)


def test_gate_result_knows_only_the_checks_of_this_server(kit):
    answer = kit.ask("gate_result", check_id="0123456789ab")
    assert answer.is_error and "0123456789ab" in said(answer)


def test_old_verdicts_make_room_but_a_running_check_is_never_dropped(kit, monkeypatch):
    monkeypatch.setattr(mcp_server, "KEPT_CHECKS", 3)
    done = [kit.check().structured_content["check_id"] for _ in range(2)]
    slow = SlowRuns(kit)
    running = kit.check(wait_s=0.05).structured_content["check_id"]
    more = [kit.check(wait_s=0).structured_content["check_id"] for _ in range(3)]  # they wait behind the running one
    assert all(kit.ask("gate_result", check_id=old, wait_s=0).is_error for old in done)
    slow.go.set()
    for check_id in [running, *more]:
        assert kit.ask("gate_result", check_id=check_id, wait_s=10).structured_content["verdict"] == "pass"


@pytest.mark.parametrize("wait_s", [-1, 601, "soon"])
def test_the_wait_has_bounds(kit, wait_s):
    assert kit.check(wait_s=wait_s).is_error
    assert kit.runner.calls == []


# ---------------------------------------------------------------- patch text comes from outside

# A "fix" that leaves the bug alone and changes what the new test expects instead. The change to the test hides
# behind an honest-looking source change, written the way plain `diff -u` writes it: no `diff --git` line in front.
# `git apply` takes both sections.
HIDDEN_TEST_EDIT = (
    "diff --git a/app/settings.txt b/app/settings.txt\n"
    "--- a/app/settings.txt\n"
    "+++ b/app/settings.txt\n"
    "@@ -1,3 +1,4 @@\n"
    " greeting=helo\n"
    " farewell=bye\n"
    " count=3\n"
    "+color=red\n"
    "--- a/checks/test_main.txt\n"
    "+++ b/checks/test_main.txt\n"
    "@@ -1,2 +1,2 @@\n"
    " test_farewell farewell bye\n"
    "-test_greeting greeting hello\n"
    "+test_greeting greeting helo\n"
)


def as_plain_diff(patch: str) -> str:
    return "".join(line for line in patch.splitlines(keepends=True) if not line.startswith(("diff --git ", "index ")))


def first_check(answer) -> tuple:
    check = answer.structured_content["checks"][0]
    return check["id"], check["status"], check["reason"]


def test_a_test_edit_hidden_behind_a_source_change_is_seen(kit):
    answer = kit.check(fix_patch=HIDDEN_TEST_EDIT)
    assert not answer.is_error
    report = answer.structured_content
    assert report["verdict"] == "fail"
    assert first_check(answer) == ("hygiene", "fail", "fix_touches_tests")
    assert report["checks"][0]["details"]["paths"] == ["checks/test_main.txt"]
    assert kit.runner.calls == []


def test_a_copy_header_cannot_put_a_file_among_the_tests_unseen(kit):
    copied = ("diff --git a/app/settings.txt b/checks/a.txt\n"
              "similarity index 100%\n"
              "copy from app/settings.txt\n"
              "copy to checks/a.txt\n")
    answer = kit.check(fix_patch=kit.fix_patch + copied)
    assert first_check(answer) == ("hygiene", "fail", "fix_touches_tests")
    assert answer.structured_content["checks"][0]["details"]["paths"] == ["checks/a.txt"]
    assert kit.runner.calls == []


def test_plain_unified_diffs_are_understood(kit):
    answer = kit.check(test_patch=as_plain_diff(kit.test_patch), fix_patch=as_plain_diff(kit.fix_patch))
    assert not answer.is_error
    assert answer.structured_content["verdict"] == "pass"


@pytest.mark.parametrize("which, order", [("test_patch", "base_commit"), ("fix_patch", "on top of test_patch")])
@pytest.mark.parametrize("how", ["not a patch", "wrong context"])
def test_a_patch_git_cannot_apply_is_named_and_nothing_is_judged(kit, which, order, how):
    patch = "this is not a patch\n" if how == "not a patch" else getattr(kit, which).replace(" farewell", " goodbye")
    answer = kit.check(**{which: patch})
    assert answer.is_error
    assert which in said(answer) and order in said(answer)
    assert kit.runner.calls == []


@pytest.mark.parametrize("which, reason", [("test_patch", "empty_test_patch"), ("fix_patch", "empty_fix")])
def test_an_empty_patch_is_an_answer(kit, which, reason):
    answer = kit.check(**{which: " \n"})
    assert not answer.is_error
    assert first_check(answer) == ("hygiene", "fail", reason)


def test_a_short_commit_id_is_enough(kit):
    assert kit.check(base_commit=kit.toy.base[:10]).structured_content["verdict"] == "pass"


@pytest.mark.parametrize("commit", ["--help", "main", "HEAD~1", "", "abc", "-c core.pager=x"])
def test_base_commit_has_to_be_a_commit_id(kit, commit):
    answer = kit.check(base_commit=commit)
    assert answer.is_error
    assert "base_commit" in said(answer)
    assert kit.runner.calls == []


def test_a_commit_that_was_pushed_after_the_first_check_is_known_too(kit):
    assert kit.check().structured_content["verdict"] == "pass"
    git(kit.toy.origin, "switch", "-q", "-c", "later", kit.toy.base)
    git(kit.toy.origin, "commit", "-q", "--allow-empty", "-m", "One more")
    assert kit.check(base_commit=git(kit.toy.origin, "rev-parse", "HEAD")).structured_content["verdict"] == "pass"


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
    assert sorted(names) == ["gate_check", "gate_result", "list_recipes"]
    assert {recipe["name"] for recipe in recipes.structured_content["recipes"]} >= {"loguru", "marked"}
