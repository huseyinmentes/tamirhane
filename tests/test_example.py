"""The report's own example: finding it, playing it step by step, and setting the two answers side by side."""

import json
import shutil
import subprocess
import sys
from dataclasses import replace

import pytest

from tamirhane.example import PLAYERS, before_and_after, example_blocks, in_words, missed, pair, read_steps, stands_out, told_to_a_role, warning
from tamirhane.sandbox import ExecResult
from tests.fakes import example_runtime


def play(tmp_path, language, code):
    player, suffix, command = {"python": ("python.py", ".py", [sys.executable]),
                               "javascript": ("javascript.cjs", ".mjs", ["node", "--expose-internals"])}[language]
    file = tmp_path / f"example{suffix}"
    file.write_text(code, encoding="utf-8")
    done = subprocess.run([*command, str(PLAYERS / player), str(file)], capture_output=True, text=True, encoding="utf-8", timeout=60)
    return read_steps(done.stdout)


# --- finding the example in the report ----------------------------------------------------------------

REPORT = """Sizes cannot be parsed

```python
from calc import mul
mul(2, 3)
```

The output is wrong:

```
4
```

~~~py
mul(3, 3)
~~~
"""


def test_the_example_is_the_reports_code_in_the_repositorys_language():
    assert example_blocks(REPORT, ("python", "py")) == ["from calc import mul\nmul(2, 3)\n", "mul(3, 3)\n"]


def test_a_report_without_such_code_has_no_example():
    assert example_blocks(REPORT, ("js",)) == example_blocks("no code at all", ("python",)) == []


def test_a_fence_inside_the_example_does_not_end_it():
    assert example_blocks("````js\nparse('```');\n```\n````\nafter\n", ("js",)) == ["parse('```');\n```\n"]


def test_an_indented_block_loses_its_indentation():
    assert example_blocks("1. item\n\n   ```js\n   if (x) {\n     y();\n   }\n   ```\n", ("js",)) == ["if (x) {\n  y();\n}\n"]


# --- playing it: Python ---------------------------------------------------------------------------------

def test_python_every_statement_answers_for_itself(tmp_path):
    steps = play(tmp_path, "python", "def twice(x):\n    return 2 * x\n\ntwice(2)  # expected: 5\ntwice('a')\nNone\nx = twice(1)\n")
    assert [(step["code"], step["said"]) for step in steps] == [
        ("def twice(x):\n    return 2 * x", ""), ("twice(2)  # expected: 5", "4\n"), ("twice('a')", "'aa'\n"), ("None", ""), ("x = twice(1)", "")]
    assert not any(step["raised"] for step in steps)


def test_python_an_error_is_an_answer_and_the_next_statement_still_runs(tmp_path):
    steps = play(tmp_path, "python", "int('²')\n# ValueError: what the report saw\nint('2')\nraise SystemExit(3)\n1\n")
    assert steps[0] == {"code": "int('²')\n# ValueError: what the report saw", "raised": True,
                        "said": "ValueError: invalid literal for int() with base 10: '²'\n"}
    assert [(step["said"], step["raised"]) for step in steps[1:]] == [("2\n", False), ("SystemExit: 3\n", True), ("1\n", False)]


def test_python_output_belongs_to_the_statement_that_wrote_it(tmp_path):
    steps = play(tmp_path, "python", "import sys\nout = sys.stderr\nprint('one')\nout.write('\\x1b[1mtwo')\n")
    assert [step["said"] for step in steps] == ["", "", "one\n", "\\x1b[1mtwo\n7\n"]  # control characters are shown, not obeyed


def test_python_a_decorator_is_part_of_its_statement(tmp_path):
    steps = play(tmp_path, "python", "def loud(f):\n    return lambda: f().upper()\n\n@loud\ndef hi():\n    return 'hi'\n\nhi()\n")
    assert steps[1]["code"].startswith("@loud\ndef hi():") and steps[2]["said"] == "'HI'\n"


def test_python_a_traceback_quotes_the_example_and_not_the_player(tmp_path):
    code = "import traceback\n\ndef inner():\n    return 1 / 0\n\ntry:\n    inner()\nexcept ZeroDivisionError:\n    traceback.print_exc()\n"
    said = play(tmp_path, "python", code)[-1]["said"]
    assert "return 1 / 0" in said and "python.py" not in said


def test_python_code_that_is_not_python_is_one_failed_step(tmp_path):
    (step,) = play(tmp_path, "python", "$ pip install x\n")
    assert step["code"] == "$ pip install x" and step["said"].startswith("SyntaxError: ") and step["raised"]


# --- playing it: JavaScript -----------------------------------------------------------------------------

node = pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")


@node
def test_javascript_every_statement_answers_for_itself(tmp_path):
    steps = play(tmp_path, "javascript", "import { inspect } from 'node:util';\n\nconst twice = (x) => x + x;\n"
                                         "twice('a');  // expected: 'aaa'\ntwice(2)\n// expected:\n// 5\nundefined;\nPromise.resolve([1, 'b']);\n")
    assert [(step["code"], step["said"]) for step in steps] == [
        ("import { inspect } from 'node:util';", ""), ("const twice = (x) => x + x;", ""), ("twice('a');  // expected: 'aaa'", "'aa'\n"),
        ("twice(2)\n// expected:\n// 5", "4\n"), ("undefined;", ""), ("Promise.resolve([1, 'b']);", "[ 1, 'b' ]\n")]
    assert not any(step["raised"] for step in steps)


@node
def test_javascript_an_error_is_an_answer_and_the_next_statement_still_runs(tmp_path):
    steps = play(tmp_path, "javascript", "process.stdout.write('one');\nnope();\nconsole.error('two\\u001b[1m');\nconst y = nope();\n1;\n")
    assert [step["said"] for step in steps] == ["one\ntrue\n", "ReferenceError: nope is not defined\n", "two\\x1b[1m\n",
                                                "ReferenceError: nope is not defined\n"]  # a failed declaration ends the example
    assert [step["raised"] for step in steps] == [False, True, False, True]


@node
def test_javascript_code_that_is_not_javascript_is_one_failed_step(tmp_path):
    (step,) = play(tmp_path, "javascript", "$ npm install x\n")
    assert step["code"] == "$ npm install x" and step["said"].startswith("SyntaxError: ") and step["raised"]


# --- the two answers side by side -----------------------------------------------------------------------

def said(code, text, raised=False):
    return {"code": code, "said": text, "raised": raised}


def test_steps_are_paired_and_the_silent_ones_left_out():
    before = [said("import x", ""), said("x.a()", "1\n"), said("x.b()", "2\n")]
    after = [said("import x", ""), said("x.a()", "1\n"), said("x.b()", "3\n")]
    assert pair(before, after) == [{"code": "x.a()", "before": "1\n", "after": "1\n", "changed": False, "broke": False},
                                   {"code": "x.b()", "before": "2\n", "after": "3\n", "changed": True, "broke": False}]


@pytest.mark.parametrize("before, after, changed", [
    ("<f at 0x7f0a>", "<f at 0x7f1b>", False),
    ("2026-12-25 11:46:58.497 | INFO | hi", "2026-12-25 11:46:59.485 | INFO | hi", False),
    ("2026-12-25 11:46:58.497 | INFO | hi", "2026-12-25 11:46:59.485 | INFO | hello", True),
    ("2026-12-25 11:46:58.497", "25.12.2026 11:46", True),
])
def test_a_new_address_or_clock_time_alone_is_no_change(before, after, changed):
    (step,) = pair([said("f()", before)], [said("f()", after)])
    assert (step["changed"], step["before"], step["after"]) == (changed, before, after)  # what was said is shown as it was said


def test_a_statement_that_worked_before_the_fix_and_fails_after_it_is_marked():
    right, wrong = said("f()", "1\n"), said("f()", "ValueError: no\n", raised=True)
    assert [pair([old], [new])[0]["broke"] for old, new in ((right, wrong), (wrong, right), (wrong, wrong), (right, right))] == [True, False, False, False]
    assert pair([said("f()", "")], [wrong])[0]["broke"]  # it said nothing before, which is no complaint


def test_a_step_that_one_side_never_reached_says_so():
    before = [said("a", "1\n")]
    after = [said("a", "1\n"), said("b", "2\n")]
    assert pair(before, after)[1] == {"code": "b", "before": None, "after": "2\n", "changed": True, "broke": False}


# --- what stands out -------------------------------------------------------------------------------------

STRUCK = """marked.parse('a_~~"foo"~~_b');       // expected: <p>a_<del>&quot;foo&quot;</del>_b</p>"""


def answered(code, before, after=None, *, raised=False):
    """One statement's answers; without a second one the first has stayed."""
    (step,) = pair([said(code, before)], [said(code, before if after is None else after, raised)])
    return step


@pytest.mark.parametrize("code, answer, is_missed", [
    (STRUCK, "'<p>a_~~&quot;foo&quot;~~_b</p>\\n'\n", True),  # still the old answer, and the report wants another one
    (STRUCK, "'<p>a_<del>&quot;foo&quot;</del>_b</p>\\n'\n", False),  # it was right before: what must not change is in reports too
    ("marked.parse('a_b');", "'a_b'\n", False),  # the report says nothing about this one
    ('log("{[0]}", [1, 2])  # expected message: "1"', "{[0]}\n", True),
    ('log("{[0]}", [1, 2])  # expected message: "1"', "1\n", False),
    ("parse('x\\u0301_y_');   // x + ACCENT; expected: <p>x\\u0301_y_</p> (no <em>)", "'<p>x\u0301_y_</p>\\n'\n", False),  # escapes and remarks
    ("parse(list);\n// expected:\n// <ol>\n// <li>one</li>\n// </ol>", "'<ol>\\n<li>one</li>\\n</ol>\\n'\n", False),
    ("parse(list);\n// expected:\n// <ol>\n// <li>one</li>\n// </ol>", "'<ul>\\n<li>one</li>\\n</ul>\\n'\n", True),
    ("name()  # expected: 'x'", "''\n", True),
])
def test_an_old_answer_where_the_report_expects_another_one_is_marked(code, answer, is_missed):
    assert missed(answered(code, answer)) is is_missed


def test_an_answer_that_changed_or_never_came_is_not_the_old_one():
    assert not missed(answered(STRUCK, "'a'\n", "'b'\n"))  # whether the new one is right is for the reader to say
    assert not missed(pair([said(STRUCK, "'a'\n")], [])[0])


FINE = answered("f()", "1\n", "2\n")
SAME = answered("g()", "1\n")
BROKEN = answered("h()", "1\n", "ValueError: no\n", raised=True)
MISSED = answered(STRUCK, "'old'\n")


@pytest.mark.parametrize("steps, error, says", [
    ([FINE, SAME], "", ""), ([], "", ""), ([FINE, BROKEN, MISSED], "", "1 satırı onarımdan önce çalışıyordu"),
    ([FINE, MISSED, MISSED], "", "2 satırında kayıt başka bir yanıt bekliyor"), ([SAME, MISSED], "", "hiçbir yanıtı değişmedi"),
    ([SAME], "timeout", ""),  # half an answer is no sign that nothing changed
])
def test_the_strongest_sign_is_named_first(steps, error, says):
    shown = {"steps": steps, "error": error}
    assert says in warning(shown) and bool(warning(shown)) == bool(says) == stands_out(shown)


def test_the_plain_text_marks_the_statement_that_still_gives_the_old_answer():
    told = in_words([FINE, MISSED])
    assert told.count("kayıt burada başka bir yanıt bekliyor") == 1 and told.index("kayıt burada") > told.index(STRUCK)


def test_a_role_reads_every_answer_and_what_stands_out_about_it():
    told = told_to_a_role({"steps": [FINE, SAME, BROKEN, MISSED], "error": ""})
    assert "f()\nbefore: 1\nafter:  2\n" in told and "g()\nbefore: 1\nafter:  the same\n" in told
    assert "ran before the change and raises an error now" in told.split("h()")[1].split(STRUCK)[0]
    assert "still the old answer" in told.split(STRUCK)[1] and told.count("->") == 2
    assert "No answer changed" not in told and "No answer changed" in told_to_a_role({"steps": [SAME], "error": ""})


def test_a_role_is_told_when_the_example_did_not_run_to_its_end():
    assert "timeout" in told_to_a_role({"steps": [FINE], "error": "timeout"})
    assert told_to_a_role({"steps": [], "error": ""}) == told_to_a_role({"steps": [], "error": "build_failed"}) == ""  # nothing to read


def test_a_role_gets_the_beginning_and_the_end_of_a_long_answer():
    told = told_to_a_role({"steps": [answered("f()", "1\n", "START" + "x" * 9000 + "END\n")], "error": ""})
    assert len(told) < 3000 and "START" in told and "END" in told


def test_only_the_players_own_lines_are_read():
    assert read_steps('noise\nTAMIRHANE-STEP {"code": "a", "said": "b"}\nTAMIRHANE-STEP {torn') == [{"code": "a", "said": "b"}]
    assert read_steps('TAMIRHANE-STEP {"code": "a", "said": "b\u2028c"}\n') == [{"code": "a", "said": "b\u2028c"}]  # Node writes it as it is


# --- before the fix and after it --------------------------------------------------------------------------

ASKS = "The greeting is misspelled.\n\n```python\ngreet()\n```\n"
FIX = ("diff --git a/app/settings.txt b/app/settings.txt\n--- a/app/settings.txt\n+++ b/app/settings.txt\n"
       "@@ -1,3 +1,3 @@\n-greeting=helo\n+greeting=hello\n farewell=bye\n count=3\n")


def speaking(toy, **changes):
    return replace(toy.recipe, language="python", example_fences=("python",), example_run="py", **changes)


def test_the_example_is_played_on_the_code_before_the_fix_and_after_it(toy):
    rt, sandbox = example_runtime(toy)
    shown = before_and_after(rt, speaking(toy, build_commands=("make it", "bundle it"), test_env={"A": "1"}), toy.base, ASKS, FIX)
    assert shown == {"steps": [{"code": "greet()", "before": "helo\n", "after": "hello\n", "changed": True, "broke": False}], "error": ""}
    assert [run["image"] for run in sandbox.runs] == ["toy-image"] * 2 and sandbox.runs[0]["env"] == {"A": "1"}
    command = sandbox.runs[0]["command"]
    assert "make it && bundle it" in command and command.endswith("py .tamirhane/python.py .tamirhane/example.py")
    assert not any(run["options"].get("network") for run in sandbox.runs)
    assert not list((toy.settings.home / "trees").iterdir())  # both trees are gone again


def test_a_player_gets_all_blocks_as_one_example(toy):
    rt, sandbox = example_runtime(toy)
    shown = before_and_after(rt, speaking(toy), toy.base, ASKS + "\nThen:\n\n```python\nleave()\n```\n", FIX)
    assert [step["code"] for step in shown["steps"]] == ["greet()\n\nleave()"] and len(sandbox.runs) == 2 and "programs" not in shown


def test_nothing_is_played_without_an_example_or_a_recipe_that_can_play_it(toy):
    rt, sandbox = example_runtime(toy)
    assert before_and_after(rt, speaking(toy), toy.base, "No code here.", FIX) is None
    assert before_and_after(rt, toy.recipe, toy.base, ASKS, FIX) is None  # the recipe does not say how
    assert before_and_after(rt, replace(speaking(toy), language="cobol"), toy.base, ASKS, FIX) is None  # there is no such player
    assert sandbox.runs == []


@pytest.mark.parametrize("ending, error", [
    (ExecResult(124, "", 60.0, True), "timeout"), (ExecResult(97, "src/a.ts: no", 1.0, False), "build_failed"), (ExecResult(1, "boom", 1.0, False), "no_answer"),
])
def test_a_side_that_gave_no_answer_is_named(toy, ending, error):
    rt, _ = example_runtime(toy, ending=ending)
    assert before_and_after(rt, speaking(toy, build_commands=("make it",)), toy.base, ASKS, FIX) == {"steps": [], "error": error}


def test_what_was_said_before_the_time_ran_out_is_kept(toy):
    rt, _ = example_runtime(toy, ending=ExecResult(124, 'TAMIRHANE-STEP {"code": "a()", "said": "1", "raised": false}\n', 60.0, True))
    shown = before_and_after(rt, speaking(toy), toy.base, ASKS, FIX)
    assert shown == {"steps": [{"code": "a()", "before": "1", "after": "1", "changed": False, "broke": False}], "error": "timeout"}


# --- a language without a player: every program of the report is run whole -----------------------------------

PROGRAMS = """The greeting is misspelled.

```toy
main() { greet() }
// expected: hello
```

It comes from here:

```toy
greet() { say(settings.greeting) }
```

The farewell is right:

```toy
main() { leave() }
```
"""


def whole(toy, has="main(", **changes):
    return replace(toy.recipe, language="toylang", example_fences=("toy",), example_run="toy run", example_program="main.toy", example_program_has=has, **changes)


def test_every_program_of_the_report_is_run_whole_and_a_block_that_is_none_is_left_out(toy):
    rt, sandbox = example_runtime(toy, say=lambda folder, settings: settings["greeting" if "greet" in (folder / "main.toy").read_text() else "farewell"] + "\n")
    shown = before_and_after(rt, whole(toy, build_commands=("make it",), test_env={"A": "1"}), toy.base, PROGRAMS, FIX)
    assert shown == {"programs": True, "error": "", "steps": [
        {"code": "main() { greet() }\n// expected: hello", "before": "helo\n", "after": "hello\n", "changed": True, "broke": False},
        {"code": "main() { leave() }", "before": "bye\n", "after": "bye\n", "changed": False, "broke": False}]}
    assert len(sandbox.runs) == 4 and sandbox.runs[0]["env"] == {"A": "1"}
    assert "make it" in sandbox.runs[0]["command"] and sandbox.runs[0]["command"].endswith("toy run .tamirhane/main.toy")
    assert not list((toy.settings.home / "trees").iterdir())


def test_a_report_without_a_whole_program_has_nothing_to_run(toy):
    rt, sandbox = example_runtime(toy, say=lambda folder, settings: settings["greeting"])
    assert before_and_after(rt, whole(toy), toy.base, "```toy\ngreet()\n```\n", FIX) is None and sandbox.runs == []
    assert before_and_after(rt, whole(toy, has=""), toy.base, "```toy\ngreet()\n```\n", FIX)["steps"]  # every block is one, as in a shell


@pytest.mark.parametrize("ending, answer", [
    (ExecResult(1, "panic: no\x1b[0m\n", 1.0, False), "panic: no\\x1b[0m\n"),
    (ExecResult(3, "", 1.0, False), "exit code 3\n"),
    (ExecResult(124, "listening", 60.0, True), "listening\nIt did not end: stopped after 60 s.\n"),
])
def test_a_program_that_fails_or_never_ends_has_answered_too(toy, ending, answer):
    good = ExecResult(0, "fine\n", 1.0, False)
    for sides, broke in (((good, ending), True), ((ending, good), False), ((ending, ending), False)):
        rt, _ = example_runtime(toy, endings=sides)
        shown = before_and_after(rt, whole(toy), toy.base, "```toy\nmain()\n```\n", FIX)
        assert shown["error"] == "" and shown["steps"][0]["broke"] is broke
        assert [shown["steps"][0][side] for side in ("before", "after")] == [answer if end is ending else "fine\n" for end in sides]


def test_a_side_that_cannot_be_built_runs_no_program(toy):
    rt, _ = example_runtime(toy, ending=ExecResult(97, "src/a.toy: no", 1.0, False))
    assert before_and_after(rt, whole(toy, build_commands=("make it",)), toy.base, PROGRAMS, FIX) == {"steps": [], "error": "build_failed", "programs": True}


def test_the_warning_speaks_of_programs_where_programs_were_run():
    assert "1 programı onarımdan önce" in warning({"steps": [BROKEN], "error": "", "programs": True})
    assert "1 programında kayıt başka" in warning({"steps": [FINE, MISSED], "error": "", "programs": True})


def test_the_players_and_this_module_agree_on_the_mark():
    from tamirhane import example
    for player in PLAYERS.iterdir():
        if player.suffix in (".py", ".cjs"):
            assert json.dumps(example.MARK) in player.read_text(encoding="utf-8")
