import subprocess
import threading
import time
from pathlib import Path

import pytest

from tamirhane import tree as tree_module
from tamirhane.tree import GitError, PatchError, RepoCache, Tree
from tests.conftest import GIT_ENV, git


@pytest.fixture
def cache(toy):
    return RepoCache(toy.settings)


def test_cache_clones_once_and_answers_queries(toy, cache):
    path = cache.ensure(toy.recipe)
    assert path == cache.ensure(toy.recipe) and path.is_relative_to(toy.settings.home)
    assert cache.resolve(toy.recipe, toy.fix[:10]) == toy.fix
    assert cache.changed_files(toy.recipe, toy.base, toy.fix) == ["CHANGELOG.md", "app/settings.txt", "checks/test_main.txt"]
    assert cache.file_at(toy.recipe, toy.base, "app/settings.txt") == b"greeting=helo\nfarewell=bye\ncount=3\n"
    assert cache.file_at(toy.recipe, toy.base, "no/such/file") is None


def test_two_first_uses_at_once_clone_once(toy, cache, monkeypatch):
    """Two jobs that start together on a fresh data folder: one clones, the other waits for it."""
    real_run = subprocess.run
    clones, first_in, release = [], threading.Event(), threading.Event()

    def slow_clone(cmd, *args, **kwargs):
        if "clone" in cmd:
            clones.append(cmd)
            first_in.set()
            release.wait(5)
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(tree_module.subprocess, "run", slow_clone)
    answers = []

    def use():
        try:
            answers.append(cache.resolve(toy.recipe, toy.base))
        except GitError as exc:
            answers.append(exc)

    one = threading.Thread(target=use)
    one.start()
    assert first_in.wait(5)
    two = threading.Thread(target=use)
    two.start()
    time.sleep(0.3)  # by now the second caller is waiting for the first, or (the bug) has started a clone of its own
    release.set()
    one.join(10)
    two.join(10)
    assert answers == [toy.base, toy.base]
    assert len(clones) == 1


def test_a_clone_that_dies_half_way_leaves_nothing_behind(toy, cache, monkeypatch):
    real_run = subprocess.run

    def dying_clone(cmd, *args, **kwargs):
        if "clone" in cmd:
            dest = Path(cmd[-1])
            dest.mkdir(parents=True)
            (dest / "HEAD").write_text("ref: refs/heads/main\n")
            return subprocess.CompletedProcess(cmd, 128, b"", b"fatal: early EOF")
        return real_run(cmd, *args, **kwargs)

    monkeypatch.setattr(tree_module.subprocess, "run", dying_clone)
    with pytest.raises(GitError, match="cannot clone"):
        cache.ensure(toy.recipe)
    monkeypatch.setattr(tree_module.subprocess, "run", real_run)
    assert cache.resolve(toy.recipe, toy.base) == toy.base  # the next use starts a clean clone


def test_cache_diff_can_be_limited_to_paths(toy, cache):
    only_src = cache.diff(toy.recipe, toy.base, toy.fix, ["app/settings.txt"])
    assert "+greeting=hello" in only_src and "test_greeting" not in only_src
    assert cache.diff(toy.recipe, toy.base, toy.fix, []) == ""
    assert "test_greeting" in cache.diff(toy.recipe, toy.base, toy.fix)


def test_log_lists_commits_newest_first_without_merges(toy, cache):
    log = cache.log(toy.recipe, "2026-10-01")
    assert [c.subject for c in log] == [
        "Add color setting",
        "fix: count was off by one",
        "Fix greeting typo (#12)",
        "Update docs",
    ]
    fix = log[2]
    assert (fix.sha, fix.parent, fix.date) == (toy.fix, toy.base, "2026-10-10")
    assert fix.files == ("CHANGELOG.md", "app/settings.txt", "checks/test_main.txt")


def test_tree_holds_the_commit_but_not_upstream_history(toy, cache, tmp_path):
    tree = Tree.create(cache, toy.recipe, toy.fix, tmp_path / "t")
    assert (tree.path / "app" / "settings.txt").read_text() == "greeting=hello\nfarewell=bye\ncount=3\n"
    assert (tree.path / "CHANGELOG.md").exists()  # export-ignore must not drop files
    assert git(tree.path, "rev-list", "--all", "--count") == "1"
    assert tree.diff() == "" and tree.changed_files() == []


def test_apply_then_diff_round_trips(toy, cache, tmp_path):
    patch = cache.diff(toy.recipe, toy.base, toy.fix)
    first = Tree.create(cache, toy.recipe, toy.base, tmp_path / "a")
    base_snapshot = first.snapshot()
    first.apply(patch)
    assert first.snapshot() != base_snapshot
    assert first.changed_files() == ["CHANGELOG.md", "app/settings.txt", "checks/test_main.txt"]
    second = Tree.create(cache, toy.recipe, toy.base, tmp_path / "b")
    second.apply(first.diff())
    assert second.snapshot() == first.snapshot()
    assert "test_greeting" not in first.diff(["app/settings.txt"])


def test_reverse_apply_restores_the_base(toy, cache, tmp_path):
    patch = cache.diff(toy.recipe, toy.base, toy.fix)
    tree = Tree.create(cache, toy.recipe, toy.base, tmp_path / "t")
    before = tree.snapshot()
    tree.apply(patch)
    tree.apply(patch, reverse=True)
    assert tree.snapshot() == before


def test_new_files_are_in_the_diff_but_ignored_ones_are_not(toy, cache, tmp_path):
    tree = Tree.create(cache, toy.recipe, toy.base, tmp_path / "t")
    (tree.path / "app" / "extra.txt").write_text("x\n")
    (tree.path / "build").mkdir()
    (tree.path / "build" / "out.txt").write_text("generated\n")
    assert tree.changed_files() == ["app/extra.txt"]
    assert "build/out.txt" not in tree.diff()


@pytest.mark.parametrize("bad", ["", "   \n", "this is not a patch\n"])
def test_unusable_patches_raise_patch_error(toy, cache, tmp_path, bad):
    tree = Tree.create(cache, toy.recipe, toy.base, tmp_path / "t")
    with pytest.raises(PatchError):
        tree.apply(bad)


def test_patch_that_does_not_fit_raises_and_changes_nothing(toy, cache, tmp_path):
    patch = cache.diff(toy.recipe, toy.base, toy.fix)
    tree = Tree.create(cache, toy.recipe, toy.fix, tmp_path / "t")  # already fixed: context no longer matches
    before = tree.snapshot()
    with pytest.raises(PatchError):
        tree.apply(patch)
    assert tree.snapshot() == before


def test_tree_inside_another_repository_still_takes_patches(toy, cache, tmp_path):
    outer = tmp_path / "outer"
    outer.mkdir()
    subprocess.run(["git", "-C", str(outer), "init", "-q"], env=GIT_ENV, check=True)
    tree = Tree.create(cache, toy.recipe, toy.base, outer / "var" / "t")
    tree.apply(cache.diff(toy.recipe, toy.base, toy.fix))
    assert "greeting=hello" in (tree.path / "app" / "settings.txt").read_text()


def test_open_reattaches_to_an_existing_tree(toy, cache, tmp_path):
    made = Tree.create(cache, toy.recipe, toy.base, tmp_path / "t")
    (made.path / "app" / "extra.txt").write_text("x\n")
    assert Tree.open(made.path).changed_files() == ["app/extra.txt"]


def test_tree_still_works_after_being_handed_to_the_sandbox_user(toy, cache, tmp_path):
    from tamirhane.sandbox import Sandbox

    tree = Tree.create(cache, toy.recipe, toy.base, toy.settings.home / "trees" / "t")
    Sandbox(toy.settings).prepare_dir(tree.path)  # as root this changes the owner of the whole tree
    tree.apply(cache.diff(toy.recipe, toy.base, toy.fix))
    assert tree.changed_files() == ["CHANGELOG.md", "app/settings.txt", "checks/test_main.txt"]


def test_temp_tree_is_removed_afterwards(toy, cache):
    from tamirhane.tree import temp_tree

    with temp_tree(cache, toy.recipe, toy.base, toy.settings) as tree:
        kept = tree.path
        assert (kept / "app" / "settings.txt").exists() and kept.is_relative_to(toy.settings.home)
    assert not kept.exists()


def test_checkpoint_makes_later_diffs_incremental(toy, cache, tmp_path):
    test_patch = cache.diff(toy.recipe, toy.base, toy.fix, ["checks/test_main.txt"])
    tree = Tree.create(cache, toy.recipe, toy.base, tmp_path / "t")
    tree.apply(test_patch)
    tree.checkpoint()
    assert tree.diff() == "" and tree.changed_files() == []
    (tree.path / "app" / "settings.txt").write_text("greeting=hello\nfarewell=bye\ncount=3\n")
    step = tree.diff()
    assert tree.changed_files() == ["app/settings.txt"] and "test_greeting" not in step
    replay = Tree.create(cache, toy.recipe, toy.base, tmp_path / "r")
    replay.apply(test_patch)
    replay.apply(step)
    assert replay.snapshot() == tree.snapshot()


def test_diff_since_the_base_spans_checkpoints(toy, cache, tmp_path):
    tree = Tree.create(cache, toy.recipe, toy.base, tmp_path / "t")
    (tree.path / "checks" / "test_new.txt").write_text("test_one greeting hallo\n")
    tree.checkpoint()
    (tree.path / "checks" / "test_new.txt").write_text("test_one greeting hello\n")
    assert "-test_one greeting hallo" in tree.diff()  # since the checkpoint: a correction
    whole = tree.diff(since_base=True)
    assert "+test_one greeting hello" in whole and "hallo" not in whole  # since the base: one new file
    replay = Tree.create(cache, toy.recipe, toy.base, tmp_path / "r")
    replay.apply(whole)
    assert replay.snapshot() == tree.snapshot()
    assert tree.diff(["app/settings.txt"], since_base=True) == ""
