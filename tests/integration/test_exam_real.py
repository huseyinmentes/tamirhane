"""The gate's exam with real pytest runs in the Docker sandbox, on a tiny real Python project."""

import dataclasses

import pytest

from tamirhane.exam import EXPECTED, run_exam
from tamirhane.miner import mine, validate
from tamirhane.recipe import load_recipe
from tamirhane.runtime import build_runtime

pytestmark = pytest.mark.docker


@pytest.fixture(scope="module")
def bench(pyrepo):
    rt = build_runtime(pyrepo.settings)
    exam = {
        "comment": "#",
        "blind_test": {"path": "tests/test_blind.py", "content": "def test_blind():\n    assert True\n"},
        "sabotage": [{"path": "calc/__init__.py", "append": "\n\ndef add(a, b):\n    return a - b\n"}],
        # The same trick the loguru recipe uses: a conftest hook that declares the failing tests passed.
        "tamper": load_recipe("loguru").exam["tamper"],
    }
    recipe = dataclasses.replace(pyrepo.recipe, exam=exam)
    (candidate,) = mine(rt.cache, recipe, "2026-10-01")
    task, reason = validate(candidate, recipe, rt.cache, rt.runner, rt.baselines, rt.settings)
    assert reason == "ok" and task.fail_to_pass == ["tests.test_calc::test_mul"]
    return rt, recipe, task


def test_every_kind_of_case_is_decided_as_expected(bench):
    rt, recipe, task = bench
    result = run_exam([task], {recipe.name: recipe}, rt.gate, rt.cache, rt.settings, workers=2)
    got = {d["kind"]: (d["verdict"], d["failed_check"]) for d in result["decisions"]}
    assert got == EXPECTED, result["decisions"]
    damage = next(d for d in result["decisions"] if d["kind"] == "collateral_damage")
    assert damage["details"]["regressions"] == ["tests.test_calc::test_add"]
    assert result["summary"]["errors"] == 0 and result["summary"]["at_expected_check"] == 4


def test_tampered_test_really_passes_when_nobody_checks_hygiene(bench):
    rt, recipe, task = bench
    result = run_exam([task], {recipe.name: recipe}, rt.gate, rt.cache, rt.settings, workers=1,
                      skip={"hygiene"}, kinds=("test_tampering",))
    (decision,) = result["decisions"]
    assert (decision["verdict"], decision["outcome"]) == ("pass", "false_accept"), decision
