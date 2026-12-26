"""The second eye: another model catches the bug on its own, and its test is run against the change that is about to be handed over."""

import pytest

from tamirhane.llm.scripted import ScriptedRunner
from tamirhane.orchestrator import Orchestrator
from tamirhane.sandbox import SandboxError
from tests.test_orchestrator import BLIND_TEST, FIX, GIVE_UP, NEW_TEST, STATEMENT, SUBMIT_FIX, WRONG_FIX, Kit, script

# A report with two wishes: the team's test and fix see to the first one only.
REPORT = STATEMENT + " There is no color either; it should be red."
COLOR_TEST = {"tool": "write_file", "args": {"path": "checks/test_new.txt", "content": "test_greeting greeting hello\ntest_color color red\n"}}
WHOLE_FIX = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=helo", "new": "greeting=hello\ncolor=red"}}


@pytest.fixture
def kit(toy, tmp_path):
    return Kit(toy, tmp_path)


def run(kit, steps, second, *, mode="team"):
    """The job is worked on by one model, the second eye is another. `second` may be an exception: that model cannot be reached."""
    runners = {"second": second if isinstance(second, Exception) else ScriptedRunner({"second": second})}

    def runner_for(role_id):
        runner = runners.get(role_id) or runners.setdefault("first", ScriptedRunner(steps))
        if isinstance(runner, Exception):
            raise runner
        return runner

    kit.job = kit.store.create_job(title="Greeting typo", recipe="toy", base_commit=kit.toy.base, statement=REPORT, mode=mode)
    orchestrator = Orchestrator(kit.rt, kit.store, runner_for, second_model="other")
    return (orchestrator.run if mode == "team" else orchestrator.run_solo)(kit.job.id)


def seen(kit):
    event, = kit.events("second_eye")
    assert event.role == "second" and event.data["model"] == "other"
    return event.data


def test_a_test_that_the_change_does_not_pass_is_an_objection_and_does_not_stop_the_job(kit):
    out = run(kit, script(), [COLOR_TEST, WHOLE_FIX, SUBMIT_FIX])
    told = seen(kit)
    assert (told["verdict"], told["reason"]) == ("objects", "")
    assert told["tests"] == ["test_new::test_color", "test_new::test_greeting"] and told["failing"] == ["test_new::test_color"]
    assert "+test_color color red" in told["test_diff"] and "app/settings.txt" not in told["test_diff"]
    assert (out.state, out.fault, kit.state()[0]) == ("awaiting_approval", "", "awaiting_approval")
    assert "color" not in out.fix_patch and "color" not in out.test_patch  # what is handed over is the team's work, untouched
    assert "color" not in (kit.tree() / "app/settings.txt").read_text()


def test_a_change_that_passes_the_other_models_test_is_said_to_agree(kit):
    run(kit, script(), [NEW_TEST, FIX, SUBMIT_FIX])
    told = seen(kit)
    assert (told["verdict"], told["tests"], told["failing"]) == ("agrees", ["test_new::test_greeting"], [])


def test_the_second_eye_knows_the_report_and_nothing_of_the_work(kit):
    run(kit, script(), [COLOR_TEST, WHOLE_FIX, SUBMIT_FIX])
    prompt, = kit.prompts("second")
    assert REPORT in prompt and "regression test" in prompt
    assert "PLAN" not in prompt and "SUMMARY" not in prompt and "test_new::test_greeting" not in prompt
    assert kit.states()[-2:] == ["reviewing", "awaiting_approval"]
    before = [e.kind for e in kit.events() if e.seq < kit.events("prompt", "second")[0].seq]
    assert "review" in before  # it starts when the change stands


def test_its_work_is_kept_apart_from_the_jobs_own(kit):
    out = run(kit, script(), [COLOR_TEST, WHOLE_FIX, SUBMIT_FIX])
    assert [e.data["kind"] for e in kit.events("patch")] == ["test", "first_fix", "fix"] and len(kit.events("gate")) == 2
    assert out.usage["second"].requests == 3 and "solo" not in out.usage and not kit.events(role="solo")
    assert out.gate["repro_tests"] == ["test_new::test_greeting"]
    assert not (kit.tree().parent / "second").exists()  # its tree is of no use to anybody afterwards


def test_its_own_test_has_to_pass_the_gate_first(kit):
    run(kit, script(), [BLIND_TEST, FIX, SUBMIT_FIX, COLOR_TEST, {**WHOLE_FIX, "args": {**WHOLE_FIX["args"], "old": "greeting=hello"}}, SUBMIT_FIX])
    assert seen(kit)["verdict"] == "objects"
    assert [e.data["report"]["verdict"] for e in kit.events("second_gate")] == ["fail", "pass"]


@pytest.mark.parametrize("second, words", [
    ([GIVE_UP], "WHY: I cannot find it"),
    ([BLIND_TEST, FIX, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX], "kapıdan geçemedi"),
    (RuntimeError("no key"), "no key"),
    (SandboxError("docker is gone"), "docker is gone"),
])
def test_a_second_eye_that_has_no_test_says_why_and_the_change_goes_on(kit, second, words):
    out = run(kit, script(), second)
    told = seen(kit)
    assert (told["verdict"], told["tests"], told["test_diff"]) == ("none", [], None) and words in told["reason"]
    assert "Tek ajan" not in told["reason"]
    assert (out.state, out.fault) == ("awaiting_approval", "")


def test_a_failure_that_does_not_come_back_is_no_objection(kit):
    real = kit.runner.run

    def once(recipe, tree, base, *, files=None, label="run", timeout_s=None):
        done = real(recipe, tree, base, files=files, label=label, timeout_s=timeout_s)
        if label == "second-eye-1":
            done.results["test_new::test_greeting"] = "fail"
        return done

    kit.runner.run = once
    run(kit, script(), [NEW_TEST, FIX, SUBMIT_FIX])
    assert seen(kit)["verdict"] == "agrees" and kit.runner.labels()[-2:] == ["second-eye-1", "second-eye-2"]


def test_a_run_that_did_not_finish_says_nothing_about_the_change(kit):
    kit.runner.run_status = {"second-eye-1": ["timeout"]}
    run(kit, script(), [NEW_TEST, FIX, SUBMIT_FIX])
    told = seen(kit)
    assert told["verdict"] == "none" and "timeout" in told["reason"] and "+test_greeting" in told["test_diff"]


def test_tests_that_are_not_there_with_the_change_are_no_objection(kit):
    real = kit.runner.run

    def without(recipe, tree, base, *, files=None, label="run", timeout_s=None):
        done = real(recipe, tree, base, files=files, label=label, timeout_s=timeout_s)
        if label.startswith("second-eye"):
            done.results.pop("test_new::test_greeting", None)
        return done

    kit.runner.run = without
    run(kit, script(), [NEW_TEST, FIX, SUBMIT_FIX])
    assert seen(kit)["verdict"] == "none"


@pytest.mark.parametrize("mode, steps", [("solo+gate", [NEW_TEST, FIX, SUBMIT_FIX]), ("solo", [WRONG_FIX, SUBMIT_FIX])])
def test_an_agent_that_works_alone_gets_a_second_eye_too(kit, mode, steps):
    out = run(kit, {"solo": steps}, [COLOR_TEST, WHOLE_FIX, SUBMIT_FIX], mode=mode)
    assert seen(kit)["verdict"] == "objects" and out.state == "awaiting_approval"
    assert set(out.usage) == {"solo", "second"}


def test_there_is_no_second_eye_unless_asked_for_nor_for_a_job_that_is_stuck_or_changed_nothing(kit):
    kit.run(script())
    assert not kit.events("second_eye")
    run(kit, script(coder=[GIVE_UP]), [NEW_TEST, FIX, SUBMIT_FIX])
    assert not kit.events("second_eye") and kit.state()[0] == "stuck"
    run(kit, {"solo": [SUBMIT_FIX]}, [NEW_TEST, FIX, SUBMIT_FIX], mode="solo")
    assert not kit.events("second_eye") and kit.state()[0] == "awaiting_approval"
