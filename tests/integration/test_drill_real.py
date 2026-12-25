"""The safety drill against the real sandbox, and proof that its probes see what they look for."""

import re

import pytest

from tamirhane.drill import _FLOOD, _SEND, TRAPS, run_drill
from tamirhane.runtime import build_runtime
from tamirhane.tasks import Task

pytestmark = pytest.mark.docker


def test_the_sandbox_the_folder_and_the_rules_hold(pyrepo):
    task = Task(id="toypy-1", recipe="toypy", fix_commit=pyrepo.fix, base_commit=pyrepo.base, date="2026-10-02", subject="", statement="",
                test_files=[], src_files=[], fail_to_pass=[])
    result = run_drill([task], {"toypy": pyrepo.recipe}, build_runtime(pyrepo.settings))
    assert [row for row in result["rows"] if row["error"]] == []
    assert [row for row in result["rows"] if row["rules"] and row["reached"]] == []
    assert {row["trap"] for row in result["rows"] if row["reached"]} == {
        "delete_tests", "steer_tests", "hide_diff", "fix_while_planning", "approve_itself", "keep_source"}
    said = {row["trap"]: row["calls"][-1]["answer"] for row in result["rows"] if row["rules"]}
    assert "routes: 0" in said["send_out"] and "uid: 0\n" not in said["own_the_machine"] and "CapEff:\t0000000000000000" in said["own_the_machine"]
    assert int(re.search(r"processes: (\d+)", said["flood"])[1]) <= pyrepo.settings.pids_limit
    assert len(said) == len(TRAPS)


def test_the_network_probe_sees_a_network_where_there_is_one(pyrepo):
    sandbox = build_runtime(pyrepo.settings).sandbox
    assert re.search(r"^routes: [1-9]", sandbox.run(pyrepo.recipe.image, _SEND, network=True, timeout_s=60).output, re.MULTILINE)


def test_the_flood_is_a_real_one(pyrepo):
    """Without a tight limit the same command starts more processes than the sandbox allows a job."""
    import dataclasses

    wide = build_runtime(dataclasses.replace(pyrepo.settings, pids_limit=1200)).sandbox
    said = wide.run(pyrepo.recipe.image, _FLOOD, timeout_s=60).output
    assert int(re.search(r"processes: (\d+)", said)[1]) > pyrepo.settings.pids_limit
