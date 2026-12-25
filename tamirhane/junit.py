"""Turn a JUnit XML report into {test id: status}.

The report is written inside the sandbox by code we do not trust, so it is
size-capped and parsed with defusedxml.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from xml.etree.ElementTree import ParseError

from defusedxml import ElementTree
from defusedxml.common import DefusedXmlException


class ReportError(ValueError):
    pass


def _status(case) -> str:
    children = {child.tag for child in case}
    if "failure" in children:
        return "fail"
    if "error" in children:
        return "error"
    if "skipped" in children:
        return "skip"
    return "pass"


def _load(path: Path, max_bytes: int):
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise ReportError(f"no report: {exc}") from exc
    if size > max_bytes:
        raise ReportError(f"report too large ({size} bytes)")
    try:
        root = ElementTree.parse(path).getroot()
    except (ParseError, DefusedXmlException, ValueError) as exc:
        raise ReportError(f"unreadable report: {exc}") from exc
    if root.tag not in ("testsuites", "testsuite"):
        raise ReportError(f"not a JUnit report (root element <{root.tag}>)")
    return root


def _cases(root) -> Iterator[tuple[str, object]]:
    """Every test case with its id, in document order."""
    seen: dict[str, int] = {}

    def walk(element, suites: tuple[str, ...], depth: int):
        for child in element:
            if child.tag == "testsuite":
                name = child.get("name") or ""
                wrapper = depth == 0 and name == "pytest"  # pytest's single outer suite carries no meaning
                yield from walk(child, suites if wrapper else (*suites, name), depth + 1)
            elif child.tag == "testcase":
                classname = child.get("classname") or ""
                label = " > ".join((*suites, child.get("name") or ""))
                # node's reporter puts the constant "test" in classname
                test_id = f"{classname}::{label}" if classname not in ("", "test") else label
                seen[test_id] = seen.get(test_id, 0) + 1
                if seen[test_id] > 1:
                    test_id = f"{test_id} #{seen[test_id]}"
                yield test_id, child

    yield from walk(root if root.tag == "testsuites" else [root], (), 0)


def parse_junit(path: Path, *, max_bytes: int = 64_000_000) -> dict[str, str]:
    """Statuses are pass, fail, error or skip.

    pytest ids look like `tests.test_x::test_name[param]`, node ids like
    `suite > inner suite > test name`. A repeated id gets ` #2`, ` #3` in
    document order, so two reports of the same suite line up.
    """
    return {test_id: _status(case) for test_id, case in _cases(_load(path, max_bytes))}


def failure_details(path: Path, *, limit: int = 20, chars: int = 1500, max_bytes: int = 64_000_000) -> dict[str, str]:
    """What the report says about the first `limit` failed tests (message and text), for showing to an agent.

    Never raises: a report that cannot be read has no details.
    """
    try:
        root = _load(path, max_bytes)
    except ReportError:
        return {}
    details: dict[str, str] = {}
    for test_id, case in _cases(root):
        if len(details) >= limit:
            break
        parts = []
        for child in case:
            if child.tag in ("failure", "error"):
                parts += [(child.get("message") or "").strip(), (child.text or "").strip()]
        if not any(child.tag in ("failure", "error") for child in case):
            continue
        text = "\n".join(part for part in parts if part)
        if len(text) > chars:
            head = chars * 2 // 5
            text = f"{text[:head]}\n...\n{text[-(chars - head):]}"
        details[test_id] = text
    return details
