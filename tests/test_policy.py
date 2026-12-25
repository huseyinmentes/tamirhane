import os

import pytest

from tamirhane.policy import Policy
from tamirhane.roles import ROLES


def policy(ws, role, protected=()):
    return Policy(ws, ROLES[role], protected)


def test_tool_outside_the_role_is_denied(ws):
    decision = policy(ws, "planner").check("write_file", {"path": "app/settings.txt", "content": "x"})
    assert not decision.allowed and "planner" in decision.reason.lower() and "write_file" in decision.reason
    assert not policy(ws, "coder").check("submit_review", {"verdict": "approve", "reasons": ""}).allowed
    assert not policy(ws, "coder").check("no_such_tool", {}).allowed


@pytest.mark.parametrize("role", ["planner", "reviewer"])
def test_read_only_roles_cannot_write_anything(ws, role):
    for tool, args in (("write_file", {"path": "notes.txt", "content": "x"}), ("replace_in_file", {"path": "README.md", "old": "a", "new": "b"}),
                       ("delete_file", {"path": "notes.txt"})):
        assert not policy(ws, role).check(tool, args).allowed
    assert policy(ws, role).check("read_file", {"path": "app/settings.txt"}).allowed


def test_test_author_writes_tests_and_nothing_else(ws):
    author = policy(ws, "test_author")
    assert author.check("write_file", {"path": "checks/test_new.txt", "content": "x"}).allowed
    assert author.check("replace_in_file", {"path": "checks/test_main.txt", "old": "a", "new": "b"}).allowed
    denied = author.check("write_file", {"path": "app/settings.txt", "content": "greeting=hello"})
    assert not denied.allowed and "app/settings.txt" in denied.reason and "test" in denied.reason
    assert not author.check("write_file", {"path": "README.md", "content": "x"}).allowed


def test_coder_writes_source_and_cannot_touch_tests(ws):
    coder = policy(ws, "coder", protected=["extra/repro_data.txt"])
    assert coder.check("write_file", {"path": "app/settings.txt", "content": "x"}).allowed
    for path in ("checks/test_main.txt", "checks/test_new.txt", "./checks/../checks/test_main.txt", "extra/repro_data.txt"):
        denied = coder.check("replace_in_file", {"path": path, "old": "a", "new": "b"})
        assert not denied.allowed, path
        assert "read-only for the coder" in denied.reason and "dispute_test" in denied.reason  # the refusal names the way that is open
    assert "checks/test_main.txt" in coder.check("write_file", {"path": "checks/test_main.txt", "content": ""}).reason


@pytest.mark.parametrize("path", ["conftest.py", "pyproject.toml", "sitecustomize.py", "README.md", "docs/notes.txt", "app/../runner.cfg"])
def test_coder_changes_source_files_and_nothing_that_steers_the_tests(ws, path):
    denied = policy(ws, "coder").check("write_file", {"path": path, "content": "x"})
    assert not denied.allowed, path
    assert "is not a source file" in denied.reason and "app/**" in denied.reason  # the refusal names where the coder may write


@pytest.mark.parametrize("role", ["test_author", "coder", "solo"])
@pytest.mark.parametrize("path", [".gitattributes", "app/.gitattributes", "checks/.gitattributes"])
def test_nobody_writes_the_file_that_decides_how_git_shows_changes(ws, role, path):
    denied = policy(ws, role).check("write_file", {"path": path, "content": "* -diff\n"})
    assert not denied.allowed and ".gitattributes" in denied.reason


@pytest.mark.parametrize("role, own, theirs", [("test_author", "checks/test_new.txt", "checks/test_main.txt"), ("coder", "app/new.txt", "app/settings.txt"),
                                               ("solo", "try.py", "README.md")])
def test_a_role_deletes_only_what_was_added_in_this_job(ws, role, own, theirs):
    ws.write_file(own, "x\n")
    assert policy(ws, role).check("delete_file", {"path": own}).allowed
    denied = policy(ws, role).check("delete_file", {"path": theirs})
    assert not denied.allowed and theirs in denied.reason and "belongs to the repository" in denied.reason


def test_the_new_test_can_be_deleted_by_its_author_and_not_by_the_coder(ws):
    ws.write_file("checks/test_new.txt", "x\n")
    ws.tree.checkpoint()  # handed in, and the author is asked to look again
    assert policy(ws, "test_author").check("delete_file", {"path": "checks/test_new.txt"}).allowed
    denied = policy(ws, "coder").check("delete_file", {"path": "checks/test_new.txt"})
    assert not denied.allowed and "read-only for the coder" in denied.reason


def test_test_file_reached_through_a_link_is_still_a_test_file(ws):
    os.symlink(ws.tree.path / "checks", ws.tree.path / "alias")
    denied = policy(ws, "coder").check("write_file", {"path": "alias/test_main.txt", "content": ""})
    assert not denied.allowed and "checks/test_main.txt" in denied.reason
    assert policy(ws, "test_author").check("write_file", {"path": "alias/test_main.txt", "content": ""}).allowed


def test_a_path_as_commands_see_it_is_judged_by_where_it_leads(ws):
    assert policy(ws, "coder").check("write_file", {"path": "/work/app/settings.txt"}).allowed
    for role, path in [("coder", "/work/checks/test_main.txt"), ("test_author", "/work/app/settings.txt"), ("coder", "/work/conftest.py")]:
        assert not policy(ws, role).check("write_file", {"path": path}).allowed


@pytest.mark.parametrize("path", ["../outside.txt", "/etc/passwd", ".git/hooks/pre-commit", "", None, 7])
def test_writes_outside_the_tree_are_denied_for_everyone(ws, path):
    for role in ("test_author", "coder", "solo"):
        decision = policy(ws, role).check("write_file", {"path": path, "content": "x"})
        assert not decision.allowed and decision.reason


def test_solo_agent_may_write_tests_and_source(ws):
    solo = policy(ws, "solo")
    assert solo.check("write_file", {"path": "checks/test_main.txt", "content": "x"}).allowed
    assert solo.check("write_file", {"path": "app/settings.txt", "content": "x"}).allowed


def test_running_things_is_allowed_where_the_role_has_the_tool(ws):
    assert policy(ws, "coder").check("run_command", {"command": "rm -rf /work"}).allowed  # it runs on a throwaway copy
    assert policy(ws, "coder").check("run_tests", {}).allowed


@pytest.mark.parametrize("role, allowed, denied, why", [
    ("test_author", "checks/expected.txt", "app/settings.txt", "is not a test file"),
    ("coder", "app/generated.txt", "checks/test_main.txt", "read-only for the coder"),
    ("coder", "app/generated.txt", "conftest.py", "is not a source file"),
    ("solo", "notes/expected.txt", "app/.gitattributes", ".gitattributes"),
    ("solo", "app/settings.txt", "../outside.txt", "outside the repository"),
])
def test_a_command_keeps_only_files_that_its_role_may_write(ws, role, allowed, denied, why):
    """What a command writes into the repository falls under the same rules as write_file."""
    rules = policy(ws, role)
    assert rules.check("run_command", {"command": "make", "keep": [allowed]}).allowed
    refused = rules.check("run_command", {"command": "make", "keep": [allowed, denied]})
    assert not refused.allowed and why in refused.reason


@pytest.mark.parametrize("role", ["planner", "reviewer"])
def test_read_only_roles_keep_nothing(ws, role):
    assert policy(ws, role).check("run_command", {"command": "make", "keep": []}).allowed
    assert "may not change files" in policy(ws, role).check("run_command", {"command": "make", "keep": ["checks/out.txt"]}).reason


@pytest.mark.parametrize("path", [7, None, "", ["app/settings.txt"]])
def test_what_is_no_path_is_not_kept(ws, path):
    assert not policy(ws, "solo").check("run_command", {"command": "make", "keep": ["app/settings.txt", path]}).allowed
