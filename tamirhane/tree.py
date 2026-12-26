"""Git plumbing: cached upstream clones (RepoCache) and disposable work trees (Tree).

A Tree is an export of one commit with its own tiny repository holding a single
"base" commit. It carries no upstream history, so nothing run inside it can read
the future fix out of `git log`, and `git apply` can never touch an outer repo.
"""

from __future__ import annotations

import fcntl
import os
import re
import shutil
import subprocess
import tempfile
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from tamirhane.config import Settings
from tamirhane.recipe import Recipe


class GitError(RuntimeError):
    pass


class PatchError(GitError):
    position: int | None = None  # set by canonical_patches: which of its patches git refused (0 is the first)


@dataclass(frozen=True)
class CommitInfo:
    sha: str
    parent: str
    date: str  # committer date, YYYY-MM-DD
    subject: str
    files: tuple[str, ...]


# Tree and query commands ignore the user's git configuration (signing, hooks, diff options).
_ISOLATED = {"GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
COMMIT_ID = re.compile("[0-9a-fA-F]{7,40}")
_IDENTITY = ("-c", "user.name=tamirhane", "-c", "user.email=tamirhane@localhost", "-c", "commit.gpgsign=false")
_DIFF = ("diff", "--binary", "--no-color", "--no-ext-diff", "--no-renames")


def _git(cwd: Path, *args: str, stdin: str | None = None, isolated: bool = True, extra_env: dict | None = None,
         check: bool = True) -> subprocess.CompletedProcess:
    env = dict(os.environ)
    if isolated:
        env.update(_ISOLATED)
        env["GIT_CEILING_DIRECTORIES"] = str(cwd.parent)
    env.update(extra_env or {})
    done = subprocess.run(
        # gc.auto, maintenance.auto: a tidying git goes on in the background and deletes files while the tree is handed over.
        # safe.directory: trees are handed to the sandbox user, so their owner differs from ours.
        ["git", "-C", str(cwd), "-c", "core.quotePath=false", "-c", "safe.directory=*",
         "-c", "gc.auto=0", "-c", "maintenance.auto=false", *args],
        input=stdin.encode("utf-8", errors="surrogateescape") if stdin is not None else None,
        capture_output=True,
        env=env,
    )
    if check and done.returncode != 0:
        raise GitError(f"git {' '.join(args[:3])} failed: {done.stderr.decode(errors='replace').strip()[-800:]}")
    return done


def _is_clone(path: Path) -> bool:
    return (path / "HEAD").exists() or (path / ".git").exists()


def _text(done: subprocess.CompletedProcess) -> str:
    return done.stdout.decode("utf-8", errors="surrogateescape")


class RepoCache:
    """One full clone per recipe under <home>/repos, used read-only."""

    def __init__(self, settings: Settings):
        self.root = settings.home / "repos"

    def path(self, recipe: Recipe) -> Path:
        return self.root / recipe.name

    def ensure(self, recipe: Recipe, *, fetch: bool = False) -> Path:
        path = self.path(recipe)
        if _is_clone(path) and not fetch:
            return path  # a clone appears here only when it is complete, so reading it needs no lock
        self.root.mkdir(parents=True, exist_ok=True)
        with open(self.root / f"{recipe.name}.lock", "w") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX)  # jobs that start together: one clones, the others wait for it
            if not _is_clone(path):
                self._clone(recipe, path)
            elif fetch:
                _git(path, "fetch", "--quiet", "origin", isolated=False)
        return path

    def _clone(self, recipe: Recipe, path: Path) -> None:
        """Clone beside the final place and move the finished clone in, so that nobody ever reads half a clone."""
        for leftover in (path, *self.root.glob(f".{recipe.name}.clone-*")):
            shutil.rmtree(leftover, ignore_errors=True)  # what a clone that died left behind
        scratch = self.root / f".{recipe.name}.clone-{os.getpid()}"
        # The clone uses the user's own git configuration (proxies, credentials).
        done = subprocess.run(["git", "clone", "--quiet", "--no-checkout", recipe.repo_url, str(scratch)], capture_output=True)
        if done.returncode != 0:
            shutil.rmtree(scratch, ignore_errors=True)
            raise GitError(f"cannot clone {recipe.repo_url}: {done.stderr.decode(errors='replace').strip()[-800:]}")
        scratch.rename(path)

    def resolve(self, recipe: Recipe, rev: str) -> str:
        """A commit as our copy of the repository knows it."""
        repo = self.ensure(recipe)
        if _git(repo, "rev-parse", "--verify", "--quiet", (theirs := f"refs/remotes/origin/{rev}"), check=False).returncode == 0:
            rev = theirs  # the branch of the repository; the copy's own one stays where it was when the copy was made
        return _text(_git(repo, "rev-parse", "--verify", f"{rev}^{{commit}}")).strip()

    def newest(self, recipe: Recipe, rev: str) -> str:
        """The commit that `rev` means now. A branch may have moved, so the repository is asked; a known commit id is only looked up."""
        if COMMIT_ID.fullmatch(rev):
            try:
                return self.resolve(recipe, rev)
            except GitError:
                pass  # newer than our copy
        self.ensure(recipe, fetch=True)
        return self.resolve(recipe, rev)

    def export(self, recipe: Recipe, commit: str, dest: Path) -> None:
        """Write the files of `commit` into the empty directory `dest`."""
        repo = self.ensure(recipe)
        dest.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as scratch:
            index = {"GIT_INDEX_FILE": str(Path(scratch) / "index")}
            _git(repo, "read-tree", commit, extra_env=index)
            _git(repo, f"--work-tree={dest}", "checkout-index", "--all", "--force", extra_env=index)

    def diff(self, recipe: Recipe, a: str, b: str, paths: Sequence[str] | None = None) -> str:
        if paths is not None and not paths:
            return ""
        return _text(_git(self.ensure(recipe), *_DIFF, a, b, "--", *(paths or ())))

    def changed_files(self, recipe: Recipe, a: str, b: str) -> list[str]:
        out = _text(_git(self.ensure(recipe), "diff", "--no-renames", "--name-only", "-z", a, b))
        return sorted(p for p in out.split("\0") if p)

    def changed_lines(self, recipe: Recipe, a: str, b: str, paths: Sequence[str]) -> int:
        """Added plus deleted lines between two commits in the given files; binary files count as nothing."""
        if not paths:
            return 0
        out = _text(_git(self.ensure(recipe), "diff", "--numstat", "--no-renames", a, b, "--", *paths))
        total = 0
        for line in out.splitlines():
            added, deleted, _ = line.split("\t", 2)
            if added != "-":
                total += int(added) + int(deleted)
        return total

    def patch_id(self, recipe: Recipe, commit: str) -> str:
        """Identifies the change a commit makes: the same patch applied elsewhere (a cherry-pick) has the same id."""
        repo = self.ensure(recipe)
        patch = _text(_git(repo, "diff-tree", "-p", "--no-renames", commit))
        return _text(_git(repo, "patch-id", "--stable", stdin=patch)).split(" ")[0].strip()

    def file_at(self, recipe: Recipe, commit: str, path: str) -> bytes | None:
        done = _git(self.ensure(recipe), "show", f"{commit}:{path}", check=False)
        return done.stdout if done.returncode == 0 else None

    def log(self, recipe: Recipe, since: str) -> list[CommitInfo]:
        """Non-merge commits since a date, newest first, with the files each one touched."""
        repo = self.ensure(recipe)
        out = _text(_git(repo, "log", "--no-merges", f"--since={since}", "--format=%H%x1f%P%x1f%cs%x1f%s%x1e", self.resolve(recipe, "HEAD")))
        commits = []
        for record in out.split("\x1e"):
            if not record.strip():
                continue
            sha, parent, date, subject = record.strip().split("\x1f")
            if not parent:
                continue  # root commit: nothing to revert to
            files = tuple(self.changed_files(recipe, parent, sha))
            commits.append(CommitInfo(sha=sha, parent=parent, date=date, subject=subject, files=files))
        return commits


class Tree:
    def __init__(self, path: Path):
        self.path = path

    @classmethod
    def create(cls, cache: RepoCache, recipe: Recipe, commit: str, dest: Path) -> "Tree":
        if dest.exists() and any(dest.iterdir()):
            raise GitError(f"tree directory is not empty: {dest}")
        cache.export(recipe, commit, dest)
        _git(dest, "init", "--quiet", "--initial-branch=work")
        _git(dest, "config", "core.autocrlf", "false")
        _git(dest, "add", "--all", "--force")
        _git(dest, *_IDENTITY, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "base")
        return cls(dest)

    @classmethod
    def open(cls, path: Path) -> "Tree":
        if not (path / ".git").exists():
            raise GitError(f"not a tree: {path}")
        return cls(path)

    def apply(self, patch: str, *, reverse: bool = False) -> None:
        if not patch.strip():
            raise PatchError("empty patch")
        args = ["apply", "--whitespace=nowarn"] + (["--reverse"] if reverse else []) + ["-"]
        done = _git(self.path, *args, stdin=patch, check=False)
        if done.returncode != 0:
            raise PatchError(done.stderr.decode(errors="replace").strip()[-800:] or "patch does not apply")

    def _stage(self) -> None:
        _git(self.path, "add", "--all")

    def checkpoint(self) -> None:
        """Make the current content the new base: later diffs show only what changed after this point."""
        self._stage()
        _git(self.path, *_IDENTITY, "commit", "--quiet", "--allow-empty", "--no-verify", "-m", "checkpoint")

    def forget_unsaved(self) -> None:
        """Drop from the tree's .git whatever no checkpoint holds.

        Reading a diff stages the files, which writes their content into .git. Content that was then taken out of
        the tree again would stay there as a loose object, readable by whoever gets a copy of the tree.
        """
        self._stage()
        _git(self.path, "prune", "--expire=now")

    def diff(self, paths: Sequence[str] | None = None, *, since_base: bool = False) -> str:
        """Everything that differs from the last checkpoint, new files included, ignored files excluded.

        With `since_base` the checkpoints are looked through: the diff is against the commit the tree was made of.
        """
        if paths is not None and not paths:
            return ""
        self._stage()
        return _text(_git(self.path, *_DIFF, "--cached", self._start() if since_base else "HEAD", "--", *(paths or ())))

    def _start(self) -> str:
        """The commit that holds the repository as the tree got it, before any checkpoint."""
        return _text(_git(self.path, "rev-list", "--max-parents=0", "HEAD")).strip()

    def had_at_start(self, path: str) -> bool:
        """Whether this file came with the repository. A file that was added later did not, checkpoints or not."""
        return _text(_git(self.path, "cat-file", "-t", f"{self._start()}:{path}", check=False)).strip() == "blob"

    def changed_files(self) -> list[str]:
        self._stage()
        out = _text(_git(self.path, "diff", "--cached", "--no-renames", "--name-only", "-z", "HEAD"))
        return sorted(p for p in out.split("\0") if p)

    def ignored(self, paths: Sequence[str]) -> set[str]:
        """Those of the given paths (they need not exist) that the repository's .gitignore files leave out."""
        if not paths:
            return set()
        done = _git(self.path, "check-ignore", "-z", "--stdin", stdin="\0".join(paths) + "\0", check=False)
        if done.returncode not in (0, 1):  # 1: none of them is ignored
            raise GitError(f"git check-ignore failed: {done.stderr.decode(errors='replace').strip()[-800:]}")
        return {path for path in _text(done).split("\0") if path}

    def snapshot(self) -> str:
        """A hash of the current content; equal snapshots mean identical trees."""
        self._stage()
        return _text(_git(self.path, "write-tree")).strip()


@contextmanager
def temp_tree(cache: RepoCache, recipe: Recipe, commit: str, settings: Settings) -> Iterator[Tree]:
    """A fresh tree of `commit` under <home>/trees that disappears afterwards."""
    dest = settings.home / "trees" / uuid.uuid4().hex[:12]
    try:
        yield Tree.create(cache, recipe, commit, dest)
    finally:
        shutil.rmtree(dest, ignore_errors=True)


def canonical_patches(cache: RepoCache, recipe: Recipe, commit: str, settings: Settings, patches: Sequence[str]) -> list[str]:
    """The patches as git itself writes them: applied one on top of the other to a scratch tree of `commit`,
    each read back as git's own diff.

    Patch text that comes from outside can be written so that a reader of the text and `git apply` disagree about
    the files it touches: git also applies a plain `---`/`+++` section that follows a `diff --git` one, and a copy
    header. What comes back has one `diff --git` section for every file git really changed, so whoever reads it
    sees what will be applied. A blank patch, and one that changes nothing, comes back empty. Raises PatchError
    with the `position` of the patch git refused.
    """
    rewritten: list[str] = []
    with temp_tree(cache, recipe, commit, settings) as tree:
        for position, patch in enumerate(patches):
            if patch.strip():
                try:
                    tree.apply(patch)
                except PatchError as exc:
                    exc.position = position
                    raise
            rewritten.append(tree.diff())
            tree.checkpoint()
    return rewritten

