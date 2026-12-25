import json

import pytest

from tamirhane.bench import last_rows
from tamirhane.text import lines_of

NOT_LINE_ENDS = ["\r", "\x0b", "\x0c", "\x1c", "\x1d", "\x1e", "\x85", "\u2028", "\u2029"]  # str.splitlines() ends a line at each of them


@pytest.mark.parametrize("inside", NOT_LINE_ENDS, ids=ascii)
def test_only_a_line_feed_ends_a_line(inside):
    assert lines_of(f"a{inside}b\nc\n") == [f"a{inside}b", "c"]


def test_the_lines_of_a_text_are_those_an_editor_counts():
    assert (lines_of(""), lines_of("a"), lines_of("a\n\nb"), lines_of("\n")) == ([], ["a"], ["a", "", "b"], [""])


def test_a_result_row_survives_what_a_model_wrote_into_it(tmp_path):
    row = {"task": "toy-1", "arm": "solo:strong", "error": "", "detail": "Son sözü: a\u2028b\x85c"}
    (tmp_path / "results.jsonl").write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
    assert last_rows(tmp_path / "results.jsonl") == [row]
