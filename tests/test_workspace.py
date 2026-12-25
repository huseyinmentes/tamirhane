import dataclasses
import os
from pathlib import Path

import pytest

from tamirhane.sandbox import ExecResult
from tamirhane.workspace import WorkspaceError
from tests.fakes import NoEnvs


# --- paths ---------------------------------------------------------------------------------------------


@pytest.mark.parametrize("path", ["app/settings.txt", "./app/settings.txt", "app/../app/settings.txt", "checks", "."])
def test_paths_inside_the_tree_are_accepted(ws, path):
    assert ws.resolve(path).is_relative_to(ws.root)


@pytest.mark.parametrize("path", ["", "/etc/passwd", "../outside.txt", "app/../../outside.txt", ".git", ".git/config",
                                  "app/.git/config", "~/x", "app/\x00x"])
def test_paths_that_leave_the_tree_or_touch_git_are_refused(ws, path):
    with pytest.raises(WorkspaceError):
        ws.resolve(path)


def test_symlink_that_points_outside_is_refused(ws, tmp_path):
    (tmp_path / "secret.txt").write_text("secret")
    os.symlink(tmp_path, ws.tree.path / "escape")
    os.symlink(ws.tree.path / "app", ws.tree.path / "inside")
    with pytest.raises(WorkspaceError):
        ws.resolve("escape/secret.txt")
    with pytest.raises(WorkspaceError):
        ws.read_file("escape/secret.txt")
    with pytest.raises(WorkspaceError):
        ws.write_file("escape/new.txt", "x")
    assert not (tmp_path / "new.txt").exists()
    assert "greeting=helo" in ws.read_file("inside/settings.txt")


# --- reading -------------------------------------------------------------------------------------------


def test_read_file_numbers_the_lines_and_honours_the_range(ws):
    assert ws.read_file("app/settings.txt") == "app/settings.txt (lines 1-3 of 3)\n     1\tgreeting=helo\n     2\tfarewell=bye\n     3\tcount=3\n"
    assert ws.read_file("app/settings.txt", start=2, lines=1) == "app/settings.txt (lines 2-2 of 3)\n     2\tfarewell=bye\n"
    assert ws.read_file("app/settings.txt", start=9) == "app/settings.txt has 3 lines; nothing at line 9\n"


def test_read_file_caps_what_it_returns(ws):
    ws.write_file("app/big.txt", "".join(f"line {i} " + "x" * 2000 + "\n" for i in range(600)))
    text = ws.read_file("app/big.txt", lines=5000)
    assert len(text) < 70_000 and "line 0 " in text and "line 599 " not in text
    assert "more lines" in text.splitlines()[-1] and "start=" in text.splitlines()[-1]
    assert max(len(line) for line in text.splitlines()) < 700


def test_read_file_explains_what_it_cannot_read(ws):
    (ws.tree.path / "app" / "blob.bin").write_bytes(b"\x00\x01\x02" * 100)
    assert ws.read_file("app/blob.bin") == "app/blob.bin is a binary file (300 bytes)\n"
    for path, word in (("app/missing.txt", "no such file"), ("app", "is a directory")):
        with pytest.raises(WorkspaceError, match=word):
            ws.read_file(path)


def test_list_files_shows_the_tree_without_git(ws):
    assert ws.list_files() == (".gitattributes\n.gitignore\nCHANGELOG.md\nREADME.md\napp/\n  settings.txt\n"
                               "checks/\n  test_main.txt\n  test_other.txt\n")
    assert ws.list_files("checks") == "test_main.txt\ntest_other.txt\n"
    assert ws.list_files(depth=1) == ".gitattributes\n.gitignore\nCHANGELOG.md\nREADME.md\napp/\nchecks/\n"
    with pytest.raises(WorkspaceError, match="not a directory"):
        ws.list_files("README.md")


def test_list_files_stops_at_a_limit(ws):
    for i in range(30):
        ws.write_file(f"many/f{i:02}.txt", "x")
    listing = ws.list_files("many", limit=10)
    assert listing.count("\n") == 11 and listing.splitlines()[-1] == "... 20 more entries not shown; list a subdirectory"


def test_search_finds_lines_by_regex(ws):
    assert ws.search("greet") == "app/settings.txt:1: greeting=helo\n"
    assert ws.search(r"^test_\w+ count", "checks") == "checks/test_other.txt:1: test_count count 3\n"
    assert ws.search("nothing-like-this") == "no matches\n"
    with pytest.raises(WorkspaceError, match="invalid regular expression"):
        ws.search("(")


def test_search_that_matches_no_line_names_the_files_with_such_a_name(ws):
    # A plain "no matches" sent a model that was after a file name on a long search for a file that was there.
    assert ws.search("test_main") == "no line matches, but these file names do:\nchecks/test_main.txt\n"
    assert ws.search("^test_main", "checks") == "no line matches, but these file names do:\nchecks/test_main.txt\n"
    assert ws.search("checks/test_m") == "no line matches, but these file names do:\nchecks/test_main.txt\n"
    assert ws.search("test_main", "app") == "no matches\n"
    for i in range(30):
        ws.write_file(f"many/case{i:02}.txt", "x")
    found = ws.search(r"case\d\d").splitlines()
    assert found[1] == "many/case00.txt" and len(found) == 22 and found[-1] == "... 10 more"


def test_search_over_a_directory_does_not_follow_a_link_out_of_the_tree(ws, tmp_path):
    # A repository can carry such a link in the commit itself; agents cannot make one.
    (tmp_path / "secret.txt").write_text("TOKEN=outside-the-tree\n")
    os.symlink(tmp_path / "secret.txt", ws.tree.path / "app" / "notes.txt")
    os.symlink(ws.tree.path / "app" / "settings.txt", ws.tree.path / "app" / "alias.txt")
    assert ws.search("TOKEN", ".") == "no matches\n" and ws.search("TOKEN", "app") == "no matches\n"
    assert "app/alias.txt" not in ws.search("greeting", "app")  # a link inside the tree adds nothing: its target is found as itself
    assert "app/settings.txt:1:" in ws.search("greeting", "app")


def test_search_skips_git_and_binary_files_and_stops_at_the_limit(ws):
    (ws.tree.path / "app" / "blob.bin").write_bytes(b"\x00greeting\x00")
    ws.write_file("app/many.txt", "greeting\n" * 50)
    found = ws.search("greeting|base", limit=5)
    assert ".git/" not in found and "blob.bin" not in found
    assert found.count("\n") == 6 and found.splitlines()[-1].startswith("... more matches")


# --- writing -------------------------------------------------------------------------------------------


def test_write_file_creates_and_overwrites(ws):
    assert ws.write_file("checks/sub/test_new.txt", "test_x count 3\n") == "created checks/sub/test_new.txt (1 lines)\n"
    assert ws.write_file("checks/sub/test_new.txt", "a\nb\n") == "overwrote checks/sub/test_new.txt (2 lines)\n"
    assert (ws.tree.path / "checks/sub/test_new.txt").read_text() == "a\nb\n"
    with pytest.raises(WorkspaceError, match="is a directory"):
        ws.write_file("app", "x")


def test_replace_in_file_needs_exactly_one_match(ws):
    assert ws.replace_in_file("app/settings.txt", "greeting=helo", "greeting=hello") == "edited app/settings.txt\n"
    assert (ws.tree.path / "app/settings.txt").read_text() == "greeting=hello\nfarewell=bye\ncount=3\n"
    with pytest.raises(WorkspaceError, match="not found"):
        ws.replace_in_file("app/settings.txt", "greeting=helo", "x")
    with pytest.raises(WorkspaceError, match="2 times"):
        ws.replace_in_file("app/settings.txt", "re", "x")
    with pytest.raises(WorkspaceError, match="identical"):
        ws.replace_in_file("app/settings.txt", "count=3", "count=3")
    assert (ws.tree.path / "app/settings.txt").read_text() == "greeting=hello\nfarewell=bye\ncount=3\n"


# --- tests and commands ----------------------------------------------------------------------------------


def test_run_tests_reports_counts_and_failures(ws):
    ws.write_file("checks/test_main.txt", "test_farewell farewell bye\ntest_greeting greeting hello\n")
    ws.replace_in_file("app/settings.txt", "count=3", "count=4")
    report = ws.run_tests()
    assert report.splitlines()[0] == "completed in 0.0 s: 3 tests, 1 passed, 2 failed"
    assert "- test_main::test_greeting (new, or was not passing on the original code)" in report
    assert "- test_other::test_count (PASSED on the original code)" in report
    assert "test_farewell" not in report


def test_run_tests_says_when_everything_passes(ws):
    assert ws.run_tests() == "completed in 0.0 s: 2 tests, 2 passed, 0 failed\n"


def test_run_tests_can_run_chosen_files(ws):
    report = ws.run_tests(["checks/test_other.txt"])
    assert report == "completed in 0.0 s: 1 tests, 1 passed, 0 failed\n"
    assert ws.rt.runner.calls[-1] == ("agent-tests", ("checks/test_other.txt",))
    with pytest.raises(WorkspaceError, match="no such file"):
        ws.run_tests(["checks/test_missing.txt"])
    with pytest.raises(WorkspaceError):
        ws.run_tests(["../outside.txt"])


def test_run_tests_works_on_a_copy_that_is_thrown_away(ws):
    seen = []
    original = ws.rt.runner.run

    def spy(recipe, tree, base, **kwargs):
        seen.append(tree.path)
        (tree.path / "junk.txt").write_text("left behind by a test")
        return original(recipe, tree, base, **kwargs)

    ws.rt.runner.run = spy
    ws.write_file("checks/test_new.txt", "test_new count 3\n")
    ws.run_tests()
    agent_run = seen[-1]
    assert agent_run != ws.tree.path and not agent_run.exists()
    assert ws.tree.changed_files() == ["checks/test_new.txt"]


def test_run_tests_explains_a_run_that_did_not_finish(ws):
    ws.rt.baselines.get(ws.recipe, ws.base_commit)
    ws.rt.runner.run_status["agent-tests"] = ["timeout"]
    report = ws.run_tests()
    assert report.startswith("the test run did not finish: timeout") and "fake run of" in report


class Shell:
    """A sandbox whose command is a Python function on the working copy."""

    def __init__(self, act):
        self.act = act

    def prepare_dir(self, path) -> None:
        pass

    def run(self, image, command, *, mounts=(), **options) -> ExecResult:
        return ExecResult(0, self.act(next(mount.source for mount in mounts if mount.target == "/work")) or "", 0.1, False)


def after(ws, act) -> str:
    """What run_command answers when the command does `act` to its copy of the files."""
    ws.rt = dataclasses.replace(ws.rt, sandbox=Shell(act), envs=NoEnvs())
    return ws.run_command("whatever")


def test_run_command_says_which_files_were_lost_with_its_copy(ws):
    def act(work: Path):
        (work / "try.py").write_text("print(1)\n")
        (work / "app/settings.txt").write_text("greeting=hello\nfarewell=bye\ncount=3\n")
        (work / "README.md").unlink()
        return "done\n"

    answer = after(ws, act)
    assert answer.startswith("exit code 0 in 0.1 s\ndone\n")
    note = answer.splitlines()[-1]
    assert "README.md (deleted), app/settings.txt (changed), try.py (new)" in note
    assert "write_file" in note and "replace_in_file" in note
    assert ws.tree.changed_files() == []


def test_run_command_is_silent_about_what_nobody_would_miss(ws):
    def act(work: Path):
        (work / "build").mkdir()
        (work / "build/out.js").write_text("ignored by git")
        (work / "app/__pycache__").mkdir()
        (work / "app/__pycache__/x.pyc").write_bytes(b"cache")
        settings = work / "app/settings.txt"
        settings.write_text(settings.read_text())  # written again, the same as before
        (work / ".git/scratch").write_text("not a file of the repository")

    assert after(ws, act) == "exit code 0 in 0.1 s\n"


def test_run_command_names_a_few_lost_files_and_counts_the_rest(ws):
    def act(work: Path):
        for i in range(12):
            (work / f"out{i:02}.txt").write_text("x")

    note = after(ws, act).splitlines()[-1]
    assert "out00.txt (new)" in note and "out07.txt (new)" in note and "out08.txt" not in note and "4 more" in note


def test_what_a_command_leaves_in_its_copy_is_looked_at_without_running_or_following_any_of_it(ws, tmp_path):
    (tmp_path / "secret.txt").write_text("outside")
    marker = tmp_path / "marker"

    def act(work: Path):
        (work / ".git/config").write_text(f"[core]\n\tfsmonitor = touch {marker}\n")
        os.symlink(tmp_path, work / "out")
        os.mkfifo(work / "pipe")  # reading it would never end
        (work / "two\nlines.txt").write_text("x")

    answer = after(ws, act)
    assert not marker.exists() and "secret.txt" not in answer
    assert len(answer.splitlines()) == 2 and "pipe (new)" in answer and "out (new)" in answer


def test_a_file_that_the_command_made_unreadable_does_not_cost_the_answer(ws, monkeypatch):
    def refuse(*args, **kwargs):
        raise PermissionError("not readable")

    def act(work: Path):
        settings = work / "app/settings.txt"
        settings.write_text(settings.read_text())  # same size, another time: the contents have to be compared

    monkeypatch.setattr("tamirhane.workspace.filecmp.cmp", refuse)
    assert "app/settings.txt (changed)" in after(ws, act)
