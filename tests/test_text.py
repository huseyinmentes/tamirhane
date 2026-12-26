import json
from pathlib import Path

import pytest

from tamirhane.bench import last_rows
from tamirhane.text import lines_of, without_home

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


def test_this_machines_data_folder_is_hidden_and_a_path_that_only_looks_like_it_is_kept():
    home = Path("/data")
    seen = {"diff": "+++ b/sqlglot/dialects/databricks.py", "log": "at\n/data/trees/x/a.py:3 and '/data'", "/data/runs": ["/database", "/data.txt", 3, None]}
    assert without_home(seen, home) == {"diff": "+++ b/sqlglot/dialects/databricks.py", "log": "at\n<veri>/trees/x/a.py:3 and '<veri>'",
                                        "<veri>/runs": ["/database", "/data.txt", 3, None]}
    assert without_home("b/data/x.py", home) == "b/data/x.py"  # a folder of the repository
