"""The rules every tool call has to pass: who may use which tool, and who may write where.

These are the hook rules of the system. They are plain code, checked before a
tool runs, whichever model or runner made the call: the planner and the
reviewer only read, the test author writes only tests, and the coder writes
only source files: no test, and no file beside the source that steers a test
run. A model cannot talk its way past them.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import PurePosixPath

from tamirhane.workspace import Workspace, WorkspaceError

WRITE_TOOLS = ("write_file", "replace_in_file", "delete_file")


@dataclass(frozen=True)
class Decision:
    allowed: bool
    reason: str = ""


class Policy:
    def __init__(self, workspace: Workspace, role, protected: Collection[str] = ()):
        self.workspace = workspace
        self.recipe = workspace.recipe
        self.role = role
        self.protected = frozenset(protected)  # files the coder may not change even if they are not under a test path

    def check(self, tool: str, args: dict) -> Decision:
        if tool not in self.role.tools:
            return Decision(False, f"the {self.role.title} may not use {tool}")
        if tool in WRITE_TOOLS:
            decision = self._check_write(args.get("path"))
            return self._check_delete(args["path"]) if decision.allowed and tool == "delete_file" else decision
        if tool == "run_command":
            return self._check_keep(args.get("keep"))
        return Decision(True)

    def _check_keep(self, keep: object) -> Decision:
        """A file that a command is told to keep is written like any other. What is no list the tool box refuses as an argument."""
        for path in keep if isinstance(keep, list) else ():
            decision = self._check_write(path)
            if not decision.allowed:
                return Decision(False, f"{decision.reason}; the command was not run")
        return Decision(True)

    def _check_delete(self, path: str) -> Decision:
        rel = self.workspace.relative(path)
        if self.workspace.tree.had_at_start(rel):
            return Decision(False, f"{rel} belongs to the repository; delete_file only removes files that were added in this job")
        return Decision(True)

    def _check_write(self, path: object) -> Decision:
        try:
            rel = self.workspace.relative(path)  # where the write would really land, links followed
        except WorkspaceError as exc:
            return Decision(False, str(exc))
        if PurePosixPath(rel).name == ".gitattributes":
            return Decision(False, f"{rel} decides how git shows changes; no role may write a .gitattributes file")
        is_test = self.recipe.is_test_path(rel)
        if self.role.writes == "tests" and not is_test:
            return Decision(False, f"{rel} is not a test file; the {self.role.title} writes only tests "
                                   f"({', '.join(self.recipe.test_globs)})")
        if self.role.writes == "source" and (is_test or rel in self.protected):
            return Decision(False, f"{rel} belongs to the tests, which are read-only for the coder; "
                                   "if a test expects something wrong, call dispute_test and explain instead of changing it")
        if self.role.writes == "source" and not self.recipe.is_src_path(rel):
            # A conftest.py, a pyproject.toml or a build script can make a test pass without fixing anything.
            return Decision(False, f"{rel} is not a source file; the coder changes only source files "
                                   f"({', '.join(self.recipe.src_globs)})")
        if self.role.writes == "none":
            return Decision(False, f"the {self.role.title} may not change files")
        return Decision(True)
