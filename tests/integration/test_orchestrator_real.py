"""A scripted team on a tiny real Python project: real sandbox runs, the real gate, and the hidden tests at the end."""

import pytest

from tamirhane.llm.scripted import ScriptedRunner
from tamirhane.orchestrator import Orchestrator
from tamirhane.runtime import Runtime, build_runtime
from tamirhane.store import Store
from tamirhane.tasks import Task

pytestmark = pytest.mark.docker

TEST = "from calc import mul\n\n\ndef test_mul_two_numbers():\n    assert mul(2, 3) == 6\n"
SUBMIT_TEST = {"tool": "submit_test", "args": {"explanation": "mul(2, 3) gives 4"}}
SUBMIT_FIX = {"tool": "submit_fix", "args": {"summary": "mul multiplied a by itself"}}


def steps(**roles):
    script = {
        "planner": [{"tool": "read_file", "args": {"path": "calc/__init__.py"}}, {"tool": "submit_plan", "args": {"plan": "mul uses a twice"}}],
        "test_author": [{"tool": "write_file", "args": {"path": "tests/test_mul.py", "content": TEST}},
                        {"tool": "run_tests", "args": {"files": ["tests/test_mul.py"]}}, SUBMIT_TEST],
        "coder": [{"tool": "replace_in_file", "args": {"path": "calc/__init__.py", "old": "return a * a", "new": "return a * b"}},
                  {"tool": "run_tests", "args": {}}, SUBMIT_FIX],
        "reviewer": [{"tool": "run_command", "args": {"command": "/env/bin/python -c 'import calc; print(calc.mul(2, 3))'"}},
                     {"tool": "submit_review", "args": {"verdict": "approve", "reasons": "mul(2, 3) is 6 now"}}],
    }
    script.update(roles)
    return script


@pytest.fixture
def kit(pyrepo, tmp_path):
    base = build_runtime(pyrepo.settings)

    class PyRuntime(Runtime):
        def recipe(self, name):
            return pyrepo.recipe

    rt = PyRuntime(**{name: getattr(base, name) for name in Runtime.__dataclass_fields__})
    store = Store(tmp_path / "events.db")
    task = Task(id="toypy-1", recipe="toypy", fix_commit=pyrepo.fix, base_commit=pyrepo.base, date="2026-10-02",
                subject="Fix mul()", statement="mul(2, 3) returns 4 instead of 6.", test_files=["tests/test_calc.py"],
                src_files=["calc/__init__.py"], fail_to_pass=["tests.test_calc::test_mul"])

    def run(script, solo=False):
        job = store.create_job(title=task.subject, recipe="toypy", base_commit=task.base_commit, statement=task.statement, task_id=task.id)
        orchestrator = Orchestrator(rt, store, lambda role_id: ScriptedRunner(script))
        outcome = (orchestrator.run_solo if solo else orchestrator.run)(job.id)
        return outcome, [e for e in store.events(job.id, limit=10_000)]

    return rt, task, run


def test_scripted_team_passes_the_real_gate_and_the_hidden_tests(kit, pyrepo):
    rt, task, run = kit
    outcome, events = run(steps())
    assert outcome.state == "awaiting_approval", outcome.detail
    assert outcome.gate["verdict"] == "pass" and outcome.gate["repro_tests"] == ["tests.test_mul::test_mul_two_numbers"]
    results = [e.data["text"] for e in events if e.kind == "tool_result" and e.data["tool"] in ("run_tests", "run_command")]
    assert "1 failed" in results[0] and "assert 4 == 6" in results[0]  # the test author saw the bug
    assert "0 failed" in results[1]  # the coder saw the suite pass
    assert results[2].startswith("exit code 0") and "6" in results[2]  # the reviewer tried the code
    score = rt.scorer.score(task, pyrepo.recipe, outcome.fix_patch)
    assert score.resolved, score


def test_wrong_fix_is_caught_by_the_gate_and_its_first_claim_fails_the_hidden_tests(kit, pyrepo):
    rt, task, run = kit
    wrong = {"tool": "replace_in_file", "args": {"path": "calc/__init__.py", "old": "return a * a", "new": "return a + a + b - 1"}}
    right = {"tool": "replace_in_file", "args": {"path": "calc/__init__.py", "old": "return a + a + b - 1", "new": "return a * b"}}
    outcome, events = run(steps(coder=[wrong, SUBMIT_FIX, right, SUBMIT_FIX]))
    # mul(2, 3) == 6 with the wrong fix too, so the team's own test is fooled; the old test mul(1, 1) == 1 is not.
    assert outcome.state == "awaiting_approval", outcome.detail
    told = [e.data["text"] for e in events if e.kind == "prompt" and e.role == "coder"]
    assert "no_regressions" in told[1] and "tests.test_calc::test_mul_identity" in told[1]
    assert not rt.scorer.score(task, pyrepo.recipe, outcome.first_fix_patch).resolved  # without the gate: a wrong "done"
    assert rt.scorer.score(task, pyrepo.recipe, outcome.fix_patch).resolved  # with the gate: the delivered fix is right


def test_solo_agent_can_call_a_wrong_fix_done(kit, pyrepo):
    rt, task, run = kit
    wrong = {"tool": "replace_in_file", "args": {"path": "calc/__init__.py", "old": "return a * a", "new": "return a + a + b - 1"}}
    outcome, _ = run({"solo": [wrong, SUBMIT_FIX]}, solo=True)
    assert outcome.state == "awaiting_approval" and outcome.gate is None
    assert not rt.scorer.score(task, pyrepo.recipe, outcome.fix_patch).resolved
