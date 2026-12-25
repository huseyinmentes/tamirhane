"""Lines as git and editors count them."""

from __future__ import annotations


def lines_of(text: str) -> list[str]:
    """The lines of a text: ended by "\\n" and by nothing else.

    str.splitlines() also ends a line at a form feed, a lone "\\r" and seven other characters. Source files, patches and
    recorded answers may hold those inside a line, and a reader that takes them for line ends counts wrong or loses part of it.
    """
    lines = text.split("\n")
    return lines if lines[-1] else lines[:-1]
