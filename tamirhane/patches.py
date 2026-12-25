"""Read facts out of a unified git patch without applying it."""

from __future__ import annotations

import re
from dataclasses import dataclass

_HUNK = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")


@dataclass(frozen=True)
class PatchFile:
    path: str  # path after the change (for a deletion: the deleted path)
    old_path: str | None  # set only for renames
    status: str  # added | modified | deleted | renamed
    binary: bool


def _lines(patch: str) -> list[str]:
    """The lines of a patch where git ends them: at "\\n" and nowhere else.

    str.splitlines() also ends a line at a form feed, a lone "\\r" and seven other characters. A file may hold those, and a
    reader that takes them for line ends miscounts the hunk and can be made to miss the files that come after it.
    """
    lines = patch.split("\n")
    return lines if lines[-1] else lines[:-1]


def _sections(patch: str) -> list[list[str]]:
    """Split a patch into one list of lines per `diff --git` section.

    Hunk bodies are skipped by their declared line counts, so file content
    that happens to look like a header never starts a new section.
    """
    sections: list[list[str]] = []
    current: list[str] | None = None
    old_left = new_left = 0
    for line in _lines(patch):
        if old_left > 0 or new_left > 0:
            if line.startswith("+"):
                new_left -= 1
            elif line.startswith("-"):
                old_left -= 1
            elif not line.startswith("\\"):
                old_left -= 1
                new_left -= 1
            if current is not None:
                current.append(line)
            continue
        if line.startswith("diff --git "):
            current = [line]
            sections.append(current)
            continue
        if current is None:
            continue
        hunk = _HUNK.match(line)
        if hunk:
            old_left = int(hunk.group(1) or 1)
            new_left = int(hunk.group(2) or 1)
        current.append(line)
    return sections


def _strip_prefix(name: str, prefix: str) -> str:
    name = name.strip().strip('"')
    return name[len(prefix):] if name.startswith(prefix) else name


def _path_from_header(header: str) -> str:
    # "diff --git a/X b/X": for anything but a rename both halves are equal.
    rest = header[len("diff --git "):]
    middle = len(rest) // 2
    return _strip_prefix(rest[middle + 1:], "b/")


def patch_files(patch: str) -> list[PatchFile]:
    files = []
    for lines in _sections(patch):
        path = _path_from_header(lines[0])
        old_path = None
        status = "modified"
        binary = False
        in_hunk = False
        for line in lines[1:]:
            if in_hunk:
                continue
            if line.startswith("@@ "):
                in_hunk = True
            elif line.startswith("new file mode"):
                status = "added"
            elif line.startswith("deleted file mode"):
                status = "deleted"
            elif line.startswith("rename from "):
                old_path, status = line[len("rename from "):], "renamed"
            elif line.startswith("rename to "):
                path = line[len("rename to "):]
            elif line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
                path = _strip_prefix(line[4:], "b/")
            elif line.startswith("--- ") and status == "deleted":
                path = _strip_prefix(line[4:], "a/")
            elif line.startswith(("GIT binary patch", "Binary files ")):
                binary = True
        files.append(PatchFile(path=path, old_path=old_path, status=status, binary=binary))
    return files


def added_lines(patch: str) -> dict[str, list[str]]:
    """Lines the patch adds, per file, without the leading '+'."""
    result: dict[str, list[str]] = {}
    for lines, info in zip(_sections(patch), patch_files(patch)):
        in_hunk = False
        added = []
        for line in lines[1:]:
            if not in_hunk:
                in_hunk = line.startswith("@@ ")
            elif line.startswith("@@ "):
                continue
            elif line.startswith("+"):
                added.append(line[1:])
        if added:
            result[info.path] = added
    return result
