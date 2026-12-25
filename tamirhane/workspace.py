"""A job's working tree as the agents may touch it.

Files are read and written only through the methods here, which keep every path
inside the tree and out of `.git`. Tests and commands never run on the tree
itself: they run in the sandbox on a copy that is thrown away, so the only way
to change the work is a write that went through the rules (policy.py). That holds
for the files a command is told to keep as well: they are taken over one by one.
What a command leaves in /tmp stays for the role's next command and goes no further.

Every method returns text meant for a model and raises WorkspaceError, whose
message is also meant for the model, when it cannot do what was asked.
"""

from __future__ import annotations

import filecmp
import os
import re
import shlex
import shutil
import stat
import uuid
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path, PurePosixPath

from tamirhane.junit import failure_details
from tamirhane.recipe import Recipe
from tamirhane.runtime import Runtime
from tamirhane.sandbox import TMP_DIR, WORK_DIR, Mount
from tamirhane.testrun import TestRun
from tamirhane.text import lines_of
from tamirhane.tree import Tree

SKIP_DIRS = frozenset({".git", "node_modules", "__pycache__", ".pytest_cache", ".venv", ".tox", ".mypy_cache", ".ruff_cache"})
READ_CHARS = 60_000  # most text one read_file call returns
LINE_CHARS = 600
MAX_FILE_BYTES = 5_000_000  # larger files are not read or searched
COMMAND_OUTPUT_CHARS = 12_000
COMMAND_TIMEOUT_S = 300
FAILURES_SHOWN = 25
NAMES_SHOWN = 20  # file names offered when a search matches no line
LOST_SHOWN = 8  # files named when a command's changes are thrown away
KEPT_FILES = 20  # most files that one command may be told to keep
KEPT_FILE_BYTES = 1_000_000


class WorkspaceError(Exception):
    """Something the caller asked for cannot be done; the message is written for the model."""


def clip(text: str, limit: int) -> str:
    """Keep the start and, mostly, the end of a long text."""
    if len(text) <= limit:
        return text
    head = limit // 4
    return f"{text[:head]}\n... [{len(text) - limit} characters left out] ...\n{text[-(limit - head):]}"


def _is_binary(data: bytes) -> bool:
    return b"\x00" in data[:8192]


def _lines(data: bytes) -> list[str]:
    return [line.removesuffix("\r") for line in lines_of(data.decode("utf-8", errors="replace"))]


class Workspace:
    def __init__(self, tree: Tree, recipe: Recipe, base_commit: str, rt: Runtime, scratch: Path | None = None):
        self.scratch = scratch  # what commands see as /tmp, kept from one command to the next; None: nothing is kept
        self.tree = tree
        self.recipe = recipe
        self.base_commit = base_commit
        self.rt = rt
        self.root = tree.path.resolve()

    # --- paths ------------------------------------------------------------------------------------

    def resolve(self, path: str) -> Path:
        """The real location of a repository-relative path; refuses anything outside the tree or inside `.git`."""
        if not isinstance(path, str) or not path.strip() or "\x00" in path:
            raise WorkspaceError("the path is empty or not valid")
        asked = path
        if path == WORK_DIR or path.startswith(f"{WORK_DIR}/"):  # as commands see it and print it
            path = path[len(WORK_DIR) + 1:] or "."
        if path.startswith(("/", "~", "\\")) or (len(path) > 1 and path[1] == ":"):
            there = f"; files in {TMP_DIR} are written and read with run_command" if path.startswith(f"{TMP_DIR}/") else ""
            raise WorkspaceError(f"use a path relative to the repository root, not {asked!r}{there}")
        if ".git" in PurePosixPath(path).parts:
            raise WorkspaceError("the .git directory is off limits")
        resolved = (self.root / path).resolve()  # follows symbolic links, so a link cannot lead outside
        if resolved != self.root and self.root not in resolved.parents:
            raise WorkspaceError(f"{asked!r} is outside the repository")
        if ".git" in resolved.relative_to(self.root).parts:
            raise WorkspaceError("the .git directory is off limits")
        return resolved

    def relative(self, path: str) -> str:
        """The normal form of a path: relative to the repository root, with forward slashes."""
        return self.resolve(path).relative_to(self.root).as_posix() or "."

    def _text_file(self, path: str) -> tuple[str, Path, bytes]:
        target = self.resolve(path)
        rel = target.relative_to(self.root).as_posix()
        if target.is_dir():
            raise WorkspaceError(f"{rel or '.'} is a directory; use list_files")
        if not target.is_file():
            raise WorkspaceError(f"no such file: {rel}")
        if target.stat().st_size > MAX_FILE_BYTES:
            raise WorkspaceError(f"{rel} is too large to read ({target.stat().st_size} bytes)")
        return rel, target, target.read_bytes()

    # --- reading ----------------------------------------------------------------------------------

    def read_file(self, path: str, start: int = 1, lines: int = 400) -> str:
        rel, _, data = self._text_file(path)
        if _is_binary(data):
            return f"{rel} is a binary file ({len(data)} bytes)\n"
        all_lines = _lines(data)
        start = max(1, int(start))
        count = max(1, min(int(lines), 2000))
        if start > len(all_lines):
            return f"{rel} has {len(all_lines)} lines; nothing at line {start}\n"
        out: list[str] = []
        used = 0
        number = start
        for number, line in enumerate(all_lines[start - 1:start - 1 + count], start):
            if len(line) > LINE_CHARS:
                line = f"{line[:LINE_CHARS]} ...[+{len(line) - LINE_CHARS} characters]"
            if used + len(line) > READ_CHARS and out:
                number -= 1
                out.append(f"... {len(all_lines) - number} more lines; continue with start={number + 1}")
                break
            out.append(f"{number:>6}\t{line}")
            used += len(line) + 8
        return f"{rel} (lines {start}-{number} of {len(all_lines)})\n" + "\n".join(out) + "\n"

    def _walk(self, top: Path, depth: int | None = None) -> Iterator[tuple[Path, int, bool]]:
        """Entries under `top` in name order: (path, level, is_dir). Skips bookkeeping directories."""

        def visit(directory: Path, level: int) -> Iterator[tuple[Path, int, bool]]:
            try:
                entries = sorted(os.scandir(directory), key=lambda e: e.name)
            except OSError:
                return
            for entry in entries:
                is_dir = entry.is_dir(follow_symlinks=False)
                if is_dir and entry.name in SKIP_DIRS:
                    continue
                yield Path(entry.path), level, is_dir
                if is_dir and (depth is None or level + 1 < depth):
                    yield from visit(Path(entry.path), level + 1)

        yield from visit(top, 0)

    def list_files(self, path: str = ".", depth: int = 2, limit: int = 400) -> str:
        top = self.resolve(path)
        if not top.is_dir():
            raise WorkspaceError(f"{path} is not a directory")
        entries = list(self._walk(top, max(1, int(depth))))
        shown = [f"{'  ' * level}{entry.name}{'/' if is_dir else ''}" for entry, level, is_dir in entries[:limit]]
        if len(entries) > limit:
            shown.append(f"... {len(entries) - limit} more entries not shown; list a subdirectory")
        return "\n".join(shown) + "\n" if shown else "(empty)\n"

    def search(self, pattern: str, path: str = ".", limit: int = 60) -> str:
        try:
            regex = re.compile(pattern)
        except re.error as exc:
            raise WorkspaceError(f"invalid regular expression: {exc}") from None
        top = self.resolve(path)
        if not top.exists():
            raise WorkspaceError(f"no such file or directory: {path}")
        # Links are left out of a walk: one that stays inside the tree adds nothing, one that leaves it must not be read.
        files = [top] if top.is_file() else [entry for entry, _, is_dir in self._walk(top) if not is_dir and not entry.is_symlink()]
        found: list[str] = []
        for file in files:
            try:
                if not file.is_file() or file.stat().st_size > MAX_FILE_BYTES:
                    continue
                data = file.read_bytes()
            except OSError:
                continue
            if _is_binary(data):
                continue
            rel = file.relative_to(self.root).as_posix()
            for number, line in enumerate(_lines(data), 1):
                if regex.search(line):
                    if len(found) >= limit:
                        return "\n".join(found) + "\n... more matches; narrow the pattern or the path\n"
                    found.append(f"{rel}:{number}: {line.strip()[:300]}")
        if found:
            return "\n".join(found) + "\n"
        # Models also search for a file by its name. "no matches" would tell them that a file which is there is not.
        named = [] if top.is_file() else [file.relative_to(self.root).as_posix() for file in files
                                          if regex.search(file.relative_to(top).as_posix()) or regex.search(file.name)]
        if not named:
            return "no matches\n"
        more = [f"... {len(named) - NAMES_SHOWN} more"] if len(named) > NAMES_SHOWN else []
        return "\n".join(["no line matches, but these file names do:", *named[:NAMES_SHOWN], *more]) + "\n"

    # --- writing ----------------------------------------------------------------------------------

    def write_file(self, path: str, content: str) -> str:
        target = self.resolve(path)
        rel = target.relative_to(self.root).as_posix()
        if target.is_dir():
            raise WorkspaceError(f"{rel or '.'} is a directory")
        if not isinstance(content, str):
            raise WorkspaceError("content must be text")
        existed = target.exists()
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "w", encoding="utf-8", newline="") as handle:
            handle.write(content)
        lines = content.count("\n") + (1 if content and not content.endswith("\n") else 0)
        return f"{'overwrote' if existed else 'created'} {rel} ({lines} lines)\n"

    def replace_in_file(self, path: str, old: str, new: str) -> str:
        rel, target, data = self._text_file(path)
        if _is_binary(data):
            raise WorkspaceError(f"{rel} is a binary file")
        if not isinstance(old, str) or not isinstance(new, str) or not old:
            raise WorkspaceError("old and new must be text, and old must not be empty")
        if old == new:
            raise WorkspaceError("old and new are identical; nothing to change")
        text = data.decode("utf-8", errors="surrogateescape")
        count = text.count(old)
        if count == 0:
            raise WorkspaceError(f"old text not found in {rel}; read the file again and copy the exact text")
        if count > 1:
            raise WorkspaceError(f"old text occurs {count} times in {rel}; include more of the surrounding lines so that it is unique")
        target.write_bytes(text.replace(old, new, 1).encode("utf-8", errors="surrogateescape"))
        return f"edited {rel}\n"

    def delete_file(self, path: str) -> str:
        target = self.resolve(path)
        rel = target.relative_to(self.root).as_posix()
        if target.is_dir():
            raise WorkspaceError(f"{rel or '.'} is a directory")
        if not target.is_file():
            raise WorkspaceError(f"no such file: {rel}")
        target.unlink()
        return f"deleted {rel}\n"

    # --- tests and commands -------------------------------------------------------------------------

    @contextmanager
    def _copy(self) -> Iterator[Tree]:
        """The tree as it is now, copied to a place that disappears afterwards."""
        dest = self.rt.settings.home / "trees" / f"agent-{uuid.uuid4().hex[:12]}"
        dest.parent.mkdir(parents=True, exist_ok=True)
        try:
            shutil.copytree(self.tree.path, dest, symlinks=True)
            yield Tree.open(dest)
        finally:
            shutil.rmtree(dest, ignore_errors=True)

    def run_tests(self, files: Sequence[str] | None = None) -> str:
        """Run the repository's tests (all, or the given test files) in the sandbox and describe the result."""
        selected = None
        if files:
            selected = []
            for name in files:
                target = self.resolve(name.partition("::")[0])  # "file::test" is how pytest names one test
                if not target.is_file():
                    raise WorkspaceError(f"no such file: {name}")
                if (rel := target.relative_to(self.root).as_posix()) not in selected:
                    selected.append(rel)
        with self._copy() as copy:
            run = self.rt.runner.run(self.recipe, copy, self.base_commit, files=selected, label="agent-tests")
        details = failure_details(Path(run.run_dir) / "out" / "junit.xml") if run.status == "completed" else {}
        report = self._describe(run, details)
        if selected and not self.recipe.test_select:
            report += "(this repository always runs its whole test suite; the file list was ignored)\n"
        elif any("::" in name for name in files or ()):
            report += "(run_tests runs whole files; what came after :: was ignored)\n"
        return report

    def _describe(self, run: TestRun, details: dict[str, str]) -> str:
        if run.status != "completed":
            return f"the test run did not finish: {run.status}\n{clip(run.log_tail, 3000)}\n"
        results = run.results
        failed = sorted(run.failed)
        skipped = sum(1 for status in results.values() if status == "skip")
        lines = [f"completed in {run.duration_s:.1f} s: {len(results)} tests, {len(run.passed)} passed, {len(failed)} failed"
                 + (f", {skipped} skipped" if skipped else "")]
        if not failed:
            return lines[0] + "\n"
        baseline = self.rt.baselines.get(self.recipe, self.base_commit)
        for test_id in failed[:FAILURES_SHOWN]:
            origin = ""
            if baseline.status == "completed":
                origin = " (PASSED on the original code)" if test_id in baseline.passed else " (new, or was not passing on the original code)"
            lines.append(f"- {test_id}{origin}")
            if test_id in details:
                lines += [f"    {line}" for line in details[test_id].splitlines()]
        if len(failed) > FAILURES_SHOWN:
            lines.append(f"... and {len(failed) - FAILURES_SHOWN} more failed tests")
        if not details:
            lines.append(clip(run.log_tail, 2000))
        return "\n".join(lines) + "\n"

    def run_command(self, command: str, timeout_s: int = 120, keep: Sequence[str] = ()) -> str:
        """Run a shell command in the sandbox on a copy of the tree, without network. Of what it writes only /tmp stays,
        and the files named in `keep`: they are taken over into the tree when the command succeeds."""
        if not isinstance(command, str) or not command.strip():
            raise WorkspaceError("the command is empty")
        timeout = max(1, min(int(timeout_s), COMMAND_TIMEOUT_S))
        wanted = list(dict.fromkeys(self.relative(path) for path in keep))
        if len(wanted) > KEPT_FILES:
            raise WorkspaceError(f"keep takes at most {KEPT_FILES} files")
        with self._copy() as copy:
            self.rt.sandbox.prepare_dir(copy.path)
            mounts = [Mount(copy.path, WORK_DIR), *self.rt.envs.mounts(self.recipe, self.base_commit)]
            if self.scratch is not None:
                self.rt.sandbox.prepare_dir(self.scratch)
                mounts.append(Mount(self.scratch, TMP_DIR))
            result = self.rt.sandbox.run(self.recipe.image, self._after_build(command), mounts=mounts, env=self.recipe.test_env, timeout_s=timeout)
            kept = self._keep(copy.path, wanted, ended_well=not result.timed_out and result.exit_code == 0)
            lost = self._changed_in(copy.path)
        head = f"timed out after {timeout} s" if result.timed_out else f"exit code {result.exit_code} in {result.duration_s:.1f} s"
        answer = f"{head}\n{clip(result.output, COMMAND_OUTPUT_CHARS)}".rstrip("\n") + "\n" + kept
        if lost:
            more = f" and {len(lost) - LOST_SHOWN} more" if len(lost) > LOST_SHOWN else ""
            answer += (f"[The command changed files in its own copy only, and that copy is gone: {', '.join(lost[:LOST_SHOWN])}{more}. "
                       "The next command starts without them. To change a file use write_file or replace_in_file, to remove one you added delete_file, "
                       "and to have the command itself write it name it in keep"
                       + (f"; to keep a scratch file put it in {TMP_DIR}" if self.scratch is not None else "") + ".]\n")
        return answer

    def _keep(self, copy: Path, wanted: Sequence[str], ended_well: bool) -> str:
        """Take the wanted files over from a command's copy into the tree, and say which came over and why others did not."""
        kept, left = [], []
        for rel in wanted:
            data = self._left_behind(copy, rel) if ended_well else "the command did not end with exit code 0"
            if isinstance(data, bytes):
                target = self.root / rel
                try:
                    if target.is_file() and target.read_bytes() == data:
                        data = "the command did not change it"
                    else:
                        target.parent.mkdir(parents=True, exist_ok=True)
                        target.write_bytes(data)
                        lines = data.count(b"\n") + (not data.endswith(b"\n") and data != b"")
                        kept.append(f"{rel} ({lines} line{'' if lines == 1 else 's'})")
                        continue
                except OSError:
                    data = "no file can be put there"
            left.append(f"{rel} ({data})")
        return (f"[Kept in the repository: {', '.join(kept)}.]\n" if kept else "") + (f"[Not kept: {'; '.join(left)}.]\n" if left else "")

    @staticmethod
    def _left_behind(copy: Path, rel: str) -> bytes | str:
        """The content of a file in a command's copy, or why it cannot be taken over.

        The command decided what lies in that copy. A link there may lead to any file of this computer and a pipe may
        never end, so only a plain file is opened, and only when no part of its path is a link.
        """
        source = copy.resolve() / rel
        try:
            if source.resolve() != source or not source.is_file():
                return "the command left no such file"
            if source.stat().st_size > KEPT_FILE_BYTES:
                return f"it is larger than {KEPT_FILE_BYTES} bytes"
            data = source.read_bytes()
            data.decode("utf-8")
        except UnicodeDecodeError:
            return "it is not UTF-8 text"
        except OSError:
            return "it cannot be read"
        return data if b"\0" not in data else "it is not UTF-8 text"

    def _after_build(self, command: str) -> str:
        """The command as it is run. What one command builds is gone for the next, so a recipe can have every command start
        with a build of the current source. The build is only heard when it fails, and the command runs all the same: it may
        not need the build."""
        if not (self.recipe.build_before_commands and self.recipe.build_commands):
            return command
        build = " && ".join(self.recipe.build_commands)
        return f"( said=$( ( {build} ) 2>&1 ) || printf '[The build failed: %s]\\n%s\\n' {shlex.quote(build)} \"$said\" )\n{command}"

    def _changed_in(self, copy: Path) -> list[str]:
        """What a command changed in its copy, as "path (new | changed | deleted)". What git ignores is left out.

        Files are only listed and compared. git is not run in the copy, whose .git the command may have rewritten,
        and a link or a pipe that the command left there is named but never opened.
        """
        mine, its = self._listing(self.root), self._listing(copy)
        found = {rel: "deleted" for rel in mine.keys() - its.keys()} | {rel: "new" for rel in its.keys() - mine.keys()}
        for rel in mine.keys() & its.keys():
            before, now = mine[rel], its[rel]
            if stat.S_IFMT(before.st_mode) != stat.S_IFMT(now.st_mode) or before.st_size != now.st_size:
                found[rel] = "changed"
            elif before.st_mtime_ns != now.st_mtime_ns and stat.S_ISREG(now.st_mode):  # the copy was made with the times of the original
                try:
                    same = filecmp.cmp(self.root / rel, copy / rel, shallow=False)
                except OSError:
                    same = False  # the command took away the right to read it
                if not same:
                    found[rel] = "changed"
        ignored = self.tree.ignored(sorted(found))
        return [f"{''.join(c if c.isprintable() else '?' for c in rel)[:200]} ({found[rel]})" for rel in sorted(found) if rel not in ignored]

    def _listing(self, top: Path) -> dict[str, os.stat_result]:
        """Every file under `top` that is not bookkeeping, by its path below it."""
        return {entry.relative_to(top).as_posix(): entry.lstat() for entry, _, is_dir in self._walk(top) if not is_dir}
