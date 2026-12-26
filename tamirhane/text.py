"""Text as others wrote it: lines as git and editors count them, and records without this machine's data folder."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any


def lines_of(text: str) -> list[str]:
    """The lines of a text: ended by "\\n" and by nothing else.

    str.splitlines() also ends a line at a form feed, a lone "\\r" and seven other characters. Source files, patches and
    recorded answers may hold those inside a line, and a reader that takes them for line ends counts wrong or loses part of it.
    """
    lines = text.split("\n")
    return lines if lines[-1] else lines[:-1]


def without_home(value: Any, home: Path) -> Any:
    """`value`, as it would be read from JSON, with this machine's data folder written as `<veri>`.

    Records are kept in the repository and read elsewhere. The folder is recognised as a whole path only: in the container it is
    `/data`, and those five characters also stand inside `dialects/databricks.py`, where a changed letter spoils a patch.
    """
    here = re.compile(rf"(?<![\w.~-]){re.escape(str(home))}(?![\w.-])")

    def walk(one: Any) -> Any:
        if isinstance(one, str):
            return here.sub("<veri>", one)
        if isinstance(one, dict):
            return {walk(key): walk(item) for key, item in one.items()}
        return [walk(item) for item in one] if isinstance(one, (list, tuple)) else one

    return walk(value)
