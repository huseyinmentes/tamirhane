"""The report's own example, played by the real players in the real sandbox."""

from dataclasses import replace

import pytest

from tamirhane.example import before_and_after
from tamirhane.runtime import build_runtime
from tests.integration.test_volume_mode import volume_settings  # noqa: F401  (a fixture)

pytestmark = pytest.mark.docker

REPORT = """mul() is wrong

```python
from calc import mul
mul(2, 3)
# expected: 6
mul(1, 1)
mul("a", 2)
```
"""
ANSWERS = [
    {"code": "mul(2, 3)\n# expected: 6", "before": "4\n", "after": "6\n", "changed": True, "broke": False},
    {"code": "mul(1, 1)", "before": "1\n", "after": "1\n", "changed": False, "broke": False},
    {"code": 'mul("a", 2)', "before": "TypeError: can't multiply sequence by non-int of type 'str'\n", "after": "'aa'\n", "changed": True, "broke": False},
]


PROGRAM = "import sys\nfrom calc import mul\nprint(mul(2, 3))\nsys.exit(mul(2, 3) - 4)"


def played(pyrepo, settings, statement=REPORT, **recipe):
    rt = build_runtime(settings)
    toypy = replace(pyrepo.recipe, example_fences=("python",), example_run="/env/bin/python", **recipe)
    fix = rt.cache.diff(toypy, pyrepo.base, pyrepo.fix, ["calc/__init__.py"])
    return before_and_after(rt, toypy, pyrepo.base, statement, fix)


def test_the_reports_example_is_played_on_both_sides_of_the_fix(pyrepo):
    assert played(pyrepo, pyrepo.settings) == {"steps": ANSWERS, "error": ""}


def test_it_is_played_on_the_data_volume_too(pyrepo, volume_settings):  # noqa: F811
    assert played(pyrepo, volume_settings) == {"steps": ANSWERS, "error": ""}


def test_the_example_has_no_network_and_cannot_change_the_repository_that_is_kept(pyrepo):
    code = "\n".join(["```python", "import socket", "socket.create_connection(('1.1.1.1', 53), 3)",
                      "open('calc/__init__.py', 'w').write('def mul(a, b): return 0')", "```", REPORT])
    first = played(pyrepo, pyrepo.settings, code)
    assert [step["before"].split(":")[0] for step in first["steps"][:1]] == ["OSError"], first
    assert played(pyrepo, pyrepo.settings) == {"steps": ANSWERS, "error": ""}


def test_code_that_has_to_be_built_is_built_first(pyrepo):
    assert played(pyrepo, pyrepo.settings, build_commands=("test -f calc/__init__.py",))["steps"] == ANSWERS
    assert played(pyrepo, pyrepo.settings, build_commands=("echo no; false",)) == {"steps": [], "error": "build_failed"}


def test_a_whole_program_is_run_as_it_stands_where_the_recipe_says_so(pyrepo):
    shown = played(pyrepo, pyrepo.settings, f"```python\n{PROGRAM}\n```\n{REPORT}", example_program="main.py", example_program_has="sys.exit(")
    assert shown == {"programs": True, "error": "",
                     "steps": [{"code": PROGRAM, "before": "4\n", "after": "6\n", "changed": True, "broke": True}]}  # it ends with an error now
