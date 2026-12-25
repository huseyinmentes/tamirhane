import json
from collections import Counter
from dataclasses import replace

import pytest

from tamirhane.gate import Check, Gate, GateReport
from tamirhane.llm.scripted import ScriptedRunner
from tamirhane.orchestrator import Limits, Orchestrator, Outcome
from tamirhane.roles import ROLES, last_call
from tamirhane.runtime import Runtime
from tamirhane.sandbox import ExecResult, SandboxError
from tamirhane.scorer import Scorer
from tamirhane.store import Store
from tamirhane.testrun import BaselineStore
from tamirhane.tree import RepoCache
from tests.fakes import FakeRunner, FakeSandbox, NoEnvs

STATEMENT = "BUG: the greeting is misspelled (helo instead of hello)."

PLAN = {"tool": "submit_plan", "args": {"plan": "PLAN: fix the greeting in app/settings.txt"}}
NEW_TEST = {"tool": "write_file", "args": {"path": "checks/test_new.txt", "content": "test_greeting greeting hello\n"}}
BLIND_TEST = {"tool": "write_file", "args": {"path": "checks/test_new.txt", "content": "test_blind farewell bye\n"}}
SUBMIT_TEST = {"tool": "submit_test", "args": {"explanation": "the greeting should be hello"}}
FIX = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=helo", "new": "greeting=hello"}}
WRONG_FIX = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=helo", "new": "greeting=hallo"}}
REPAIR = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=hallo", "new": "greeting=hello"}}
SUBMIT_FIX = {"tool": "submit_fix", "args": {"summary": "SUMMARY: fixed the typo"}}
APPROVE = {"tool": "submit_review", "args": {"verdict": "approve", "reasons": "REVIEW: minimal and correct"}}
REJECT = {"tool": "submit_review", "args": {"verdict": "request_changes", "reasons": "REASON: add the color setting"}}
GIVE_UP = {"tool": "give_up", "args": {"reason": "WHY: I cannot find it"}}


def script(**roles):
    steps = {"planner": [PLAN], "test_author": [NEW_TEST, SUBMIT_TEST], "coder": [FIX, SUBMIT_FIX], "reviewer": [APPROVE]}
    steps.update(roles)
    return steps


class Kit:
    def __init__(self, toy, tmp_path):
        self.toy = toy
        cache, self.runner = RepoCache(toy.settings), FakeRunner()
        baselines = BaselineStore(toy.settings, cache, self.runner)

        class ToyRuntime(Runtime):
            def recipe(self, name):
                assert name == "toy"
                return toy.recipe

        self.rt = ToyRuntime(settings=toy.settings, cache=cache, sandbox=None, envs=None, runner=self.runner, baselines=baselines,
                             gate=Gate(toy.settings, cache, self.runner, baselines), scorer=Scorer(toy.settings, cache, self.runner, baselines))
        self.store = Store(tmp_path / "events.db")
        self.opened: Counter = Counter()
        self.closed: Counter = Counter()
        self.job = None

    def run(self, steps, *, mode="team", wrap=None, statement=STATEMENT, **options) -> Outcome:
        scripted = ScriptedRunner(steps)
        inner = wrap(scripted) if wrap else scripted
        kit = self

        class Counting:
            name, model = "scripted", "script"

            def open(self, role, toolbox, on_event):
                kit.opened[role.id] += 1
                session = inner.open(role, toolbox, on_event)

                class Session:
                    def send(self, message):
                        return session.send(message)

                    def close(self):
                        kit.closed[role.id] += 1
                        session.close()

                return Session()

        self.job = self.store.create_job(title="Greeting typo", recipe="toy", base_commit=self.toy.base, statement=statement, mode=mode)
        orchestrator = Orchestrator(self.rt, self.store, lambda role_id: Counting(), **options)
        return (orchestrator.run if mode == "team" else orchestrator.run_solo)(self.job.id)

    def events(self, kind=None, role=None):
        return [e for e in self.store.events(self.job.id, limit=10_000) if kind in (None, e.kind) and role in (None, e.role)]

    def states(self):
        return [e.data["to"] for e in self.events("state")]

    def prompts(self, role):
        return [e.data["text"] for e in self.events("prompt", role)]

    def state(self):
        job = self.store.job(self.job.id)
        return job.state, job.detail

    def tree(self):
        return self.toy.settings.home / "jobs" / self.job.id / "tree"


@pytest.fixture
def kit(toy, tmp_path):
    return Kit(toy, tmp_path)


# ---------------------------------------------------------------- the way a job normally goes


def test_job_passes_every_station_in_order(kit):
    out = kit.run(script())
    assert kit.states() == ["queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval"]
    assert (out.state, out.gate["verdict"], out.fault) == ("awaiting_approval", "pass", "")
    assert "+test_greeting greeting hello" in out.test_patch and "app/settings.txt" not in out.test_patch
    assert "+greeting=hello" in out.fix_patch and "checks/" not in out.fix_patch
    assert out.first_fix_patch == out.fix_patch
    assert set(out.usage) == {"planner", "test_author", "coder", "reviewer"} and out.usage["coder"].requests == 2
    assert out.seconds >= 0
    assert kit.opened == {"planner": 1, "test_author": 1, "coder": 1, "reviewer": 1} and kit.closed == kit.opened
    state, detail = kit.state()
    assert state == "awaiting_approval" and "REVIEW: minimal and correct" in detail
    assert "greeting=hello" in (kit.tree() / "app/settings.txt").read_text()  # the job's own tree holds the result


def test_each_role_is_told_what_its_job_needs(kit):
    kit.run(script())
    planner, author, coder, reviewer = (kit.prompts(role)[0] for role in ("planner", "test_author", "coder", "reviewer"))
    for prompt in (planner, author, coder, reviewer):
        assert STATEMENT in prompt
    assert "PLAN: fix the greeting" in author and "PLAN: fix the greeting" in coder
    assert "test_new::test_greeting" in coder and "checks/test_new.txt" in coder
    assert "+test_greeting greeting hello" in reviewer and "+greeting=hello" in reviewer
    assert "fails_before: pass" in reviewer and "no_regressions: pass" in reviewer
    assert "PLAN:" not in reviewer and "SUMMARY:" not in reviewer  # the change and the evidence, not the talk around them


def test_log_holds_the_patches_the_evidence_and_the_outcome(kit):
    out = kit.run(script())
    assert [e.data["kind"] for e in kit.events("patch")] == ["test", "first_fix", "fix"]
    assert kit.events("patch")[0].data["diff"] == out.test_patch and kit.events("patch")[0].data["files"] == ["checks/test_new.txt"]
    gates = kit.events("gate")
    assert [(e.role, e.data["stage"]) for e in gates] == [("gate", "repro"), ("gate", "full")]
    assert gates[0].data["check"]["status"] == "pass" and gates[0].data["repro_tests"] == ["test_new::test_greeting"]
    assert gates[1].data["report"] == out.gate and [c["id"] for c in out.gate["checks"]] == [
        "hygiene", "fails_before", "passes_with_fix", "fails_when_reverted", "no_regressions"]
    results = kit.events("result")
    assert [(e.role, e.data["stop"]) for e in results] == [
        ("planner", "submitted"), ("test_author", "submitted"), ("coder", "submitted"), ("reviewer", "submitted")]
    assert results[2].data["usage"]["requests"] == 2
    assert kit.events("review")[0].data == {"round": 1, "verdict": "approve", "reasons": "REVIEW: minimal and correct"}
    final = kit.events("outcome")[-1].data
    assert final["state"] == "awaiting_approval" and final["fix_patch"] == out.fix_patch and final["test_patch"] == out.test_patch
    assert final["first_fix_patch"] == out.first_fix_patch and final["gate"]["verdict"] == "pass"
    assert final["usage"]["coder"]["requests"] == 2 and final["seconds"] == out.seconds


def test_planner_and_reviewer_can_be_left_out(kit):
    out = kit.run(script(), use_planner=False, use_reviewer=False)
    assert kit.states() == ["queued", "reproducing", "fixing", "gating", "awaiting_approval"]
    assert out.state == "awaiting_approval" and set(kit.opened) == {"test_author", "coder"}
    assert "Plan from the planner" not in kit.prompts("coder")[0]
    assert "SUMMARY: fixed the typo" in kit.state()[1]


# ---------------------------------------------------------------- the test author's station


def test_test_that_passes_on_the_broken_code_comes_back_once(kit):
    out = kit.run(script(test_author=[BLIND_TEST, SUBMIT_TEST, NEW_TEST, SUBMIT_TEST]))
    assert out.state == "awaiting_approval"
    assert kit.states()[:4] == ["queued", "planning", "reproducing", "reproducing"]
    told = kit.prompts("test_author")
    assert len(told) == 2 and "passes on the unfixed code" in told[1]
    assert kit.opened["test_author"] == 1  # the same conversation gets the work back
    assert [e.data["check"]["reason"] for e in kit.events("gate") if e.data["stage"] == "repro"] == ["repro_passes_on_base", ""]


def test_job_is_stuck_when_no_test_catches_the_bug(kit):
    out = kit.run(script(test_author=[BLIND_TEST, SUBMIT_TEST, SUBMIT_TEST, NEW_TEST, SUBMIT_TEST]))
    state, detail = kit.state()
    assert (out.state, state) == ("stuck", "stuck")
    assert "Test yazarı" in detail and "2 denemede" in detail and out.detail == detail
    assert (out.test_patch, out.fix_patch, out.first_fix_patch, out.gate) == (None, None, None, None)
    assert kit.opened["coder"] == 0 and kit.states()[-1] == "stuck"


def test_handing_in_without_a_test_comes_back_too(kit):
    out = kit.run(script(test_author=[SUBMIT_TEST, NEW_TEST, SUBMIT_TEST]))
    assert out.state == "awaiting_approval" and "without changing any test file" in kit.prompts("test_author")[1]


def test_removing_existing_tests_is_sent_back_to_the_test_author(kit):
    replace_all = {"tool": "write_file", "args": {"path": "checks/test_main.txt", "content": "test_greeting greeting hello\n"}}
    keep_both = {"tool": "write_file", "args": {"path": "checks/test_main.txt",
                                                "content": "test_farewell farewell bye\ntest_greeting greeting hello\n"}}
    out = kit.run(script(test_author=[replace_all, SUBMIT_TEST, keep_both, SUBMIT_TEST]))
    assert out.state == "awaiting_approval"
    told = kit.prompts("test_author")
    assert len(told) == 2 and "test_main::test_farewell" in told[1] and "Put them back" in told[1]
    assert "-test_farewell" not in out.test_patch


def test_new_test_file_needs_no_extra_runs(kit):
    kit.run(script())
    assert "tests-at-base" not in kit.runner.labels() and "tests-only" not in kit.runner.labels()


def test_base_suite_that_cannot_run_is_not_the_test_authors_fault(kit):
    kit.runner.run_status["baseline"] = ["timeout"]
    out = kit.run(script())
    assert out.state == "stuck" and "taban" in out.detail.lower() and len(kit.prompts("test_author")) == 1
    assert out.fault == "infra"


# ---------------------------------------------------------------- the coder's station and the gate


def test_gate_rejection_goes_back_to_the_coder_with_the_reason(kit):
    out = kit.run(script(coder=[WRONG_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX]))
    assert out.state == "awaiting_approval"
    assert kit.states() == ["queued", "planning", "reproducing", "fixing", "gating", "fixing", "gating", "reviewing", "awaiting_approval"]
    told = kit.prompts("coder")
    assert len(told) == 2 and "passes_with_fix" in told[1] and "test_new::test_greeting" in told[1]
    assert kit.opened["coder"] == 1
    # What the coder first called "done" is kept: it is the result the job would have had without the gate.
    assert "+greeting=hallo" in out.first_fix_patch and "+greeting=hello" in out.fix_patch and "hallo" not in out.fix_patch
    assert out.first_gate == {"verdict": "fail", "check": "passes_with_fix", "reason": "repro_still_fails"}
    assert [e.data["report"]["verdict"] for e in kit.events("gate") if e.data["stage"] == "full"] == ["fail", "pass"]


def test_every_attempt_at_the_gate_is_kept_with_the_change_that_was_judged(kit):
    kit.run(script(coder=[WRONG_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX]))
    first, second = [e.data for e in kit.events("gate") if e.data["stage"] == "full"]
    assert (first["attempt"], second["attempt"]) == (1, 2)
    assert "+greeting=hallo" in first["diff"] and "+greeting=hello" in second["diff"] and "hallo" not in second["diff"]
    assert first["summary"] and second["summary"]  # what the coder said about each change


def test_change_that_breaks_another_test_is_named_to_the_coder(kit):
    damage = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "count=3", "new": "count=4"}}
    undo = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "count=4", "new": "count=3"}}
    out = kit.run(script(coder=[FIX, damage, SUBMIT_FIX, undo, SUBMIT_FIX]))
    assert out.state == "awaiting_approval"
    assert "no_regressions" in kit.prompts("coder")[1] and "test_other::test_count" in kit.prompts("coder")[1]


def test_job_is_stuck_after_three_rejections(kit):
    out = kit.run(script(coder=[WRONG_FIX, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX]))
    assert out.state == "stuck" and "Kodlayıcı" in out.detail and "3 denemede" in out.detail and "passes_with_fix" in out.detail
    assert out.gate["verdict"] == "fail" and "+greeting=hallo" in out.first_fix_patch
    assert kit.opened["reviewer"] == 0 and len(kit.prompts("coder")) == 3


def test_limits_can_be_changed(kit):
    out = kit.run(script(coder=[WRONG_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX]), limits=Limits(fix_attempts=1))
    assert out.state == "stuck" and "1 denemede" in out.detail


def test_handing_in_nothing_is_rejected_by_the_gate(kit):
    out = kit.run(script(coder=[SUBMIT_FIX, FIX, SUBMIT_FIX]))
    assert out.state == "awaiting_approval" and out.first_fix_patch == ""
    assert "without changing any source file" in kit.prompts("coder")[1]


def test_tests_removed_behind_the_gates_back_stop_the_job(kit):
    def evaluate(recipe, base, test_patch, fix_patch, **kwargs):
        checks = [Check(check_id, "pass") for check_id in ("hygiene", "fails_before", "passes_with_fix", "fails_when_reverted")]
        checks.append(Check("no_regressions", "pass", details={"removed_by_test_patch": ["test_main::test_farewell"]}))
        return GateReport("pass", checks, ["test_new::test_greeting"], 0.1)

    kit.rt.gate.evaluate = evaluate
    out = kit.run(script())
    assert out.state == "stuck" and "test_main::test_farewell" in out.detail and kit.opened["reviewer"] == 0


# ---------------------------------------------------------------- the reviewer's station


def test_review_can_send_the_work_back_once(kit):
    more = {"tool": "write_file", "args": {"path": "app/settings.txt", "content": "greeting=hello\nfarewell=bye\ncount=3\ncolor=blue\n"}}
    out = kit.run(script(coder=[FIX, SUBMIT_FIX, more, SUBMIT_FIX], reviewer=[REJECT, APPROVE]))
    assert out.state == "awaiting_approval"
    assert kit.states() == ["queued", "planning", "reproducing", "fixing", "gating", "reviewing",
                            "fixing", "gating", "reviewing", "awaiting_approval"]
    assert "REASON: add the color setting" in kit.prompts("coder")[1]
    assert kit.opened["coder"] == 1 and kit.opened["reviewer"] == 2  # same coder, a fresh pair of eyes each round
    assert "+color=blue" in out.fix_patch and "color" not in out.first_fix_patch
    assert "+color=blue" in kit.prompts("reviewer")[1]
    assert [e.data["verdict"] for e in kit.events("review")] == ["request_changes", "approve"]


def test_job_is_stuck_when_the_reviewer_says_no_twice(kit):
    out = kit.run(script(coder=[FIX, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX], reviewer=[REJECT, REJECT, APPROVE]))
    assert out.state == "stuck" and "Gözden geçirici" in out.detail and "2 turda" in out.detail
    assert "REASON: add the color setting" in out.detail and out.gate["verdict"] == "pass"


def test_coder_gets_fresh_attempts_at_the_gate_after_a_review(kit):
    coder = [WRONG_FIX, SUBMIT_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX,  # third attempt passes the gate
             WRONG_FIX_AGAIN := {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=hello", "new": "greeting=hallo"}},
             SUBMIT_FIX, REPAIR, SUBMIT_FIX]
    assert WRONG_FIX_AGAIN["tool"] == "replace_in_file"
    out = kit.run(script(coder=coder, reviewer=[REJECT, APPROVE]))
    assert out.state == "awaiting_approval" and len(kit.prompts("coder")) == 5


# ---------------------------------------------------------------- the coder says that a test is wrong

WRONG_TEST = {"tool": "write_file", "args": {"path": "checks/test_new.txt", "content": "test_greeting greeting hallo\n"}}
DISPUTE = {"tool": "dispute_test", "args": {"reason": "OBJECTION: the report says hello, the test expects hallo"}}
CORRECTED = {"tool": "submit_test", "args": {"explanation": "ANSWER: you are right, the test expects hello now"}}
STANDS = {"tool": "submit_test", "args": {"explanation": "ANSWER: the test is right as it is"}}
READ_SOURCE = {"tool": "read_file", "args": {"path": "app/settings.txt"}}


def test_coder_can_object_to_a_test_and_the_test_author_corrects_it(kit):
    out = kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, NEW_TEST, CORRECTED], coder=[FIX, DISPUTE, SUBMIT_FIX]))
    assert (out.state, out.gate["verdict"]) == ("awaiting_approval", "pass")
    assert kit.states() == ["queued", "planning", "reproducing", "fixing", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval"]
    # The test patch is the whole change against the original code, not the correction on top of the first test.
    assert "+test_greeting greeting hello" in out.test_patch and "hallo" not in out.test_patch
    # What the coder had done before objecting was put back for it.
    assert "+greeting=hello" in out.fix_patch and "checks/" not in out.fix_patch
    assert kit.opened["test_author"] == 2 and kit.opened["coder"] == 1 and kit.closed == kit.opened
    patches = kit.events("patch")
    assert [(e.data["kind"], e.data.get("revised", False)) for e in patches] == [("test", False), ("test", True), ("first_fix", False), ("fix", False)]
    assert patches[1].data["diff"] == out.test_patch
    assert [e.data for e in kit.events("dispute")] == [{"objection": "OBJECTION: the report says hello, the test expects hallo",
                                                        "verdict": "changed", "answer": "ANSWER: you are right, the test expects hello now"}]


def test_test_author_judges_the_objection_without_seeing_any_of_the_fix(kit):
    kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, READ_SOURCE, NEW_TEST, CORRECTED], coder=[FIX, DISPUTE, SUBMIT_FIX]))
    seen = [e.data["text"] for e in kit.events("tool_result", "test_author") if e.data["tool"] == "read_file"]
    assert len(seen) == 1 and "greeting=helo" in seen[0] and "greeting=hello" not in seen[0]
    asked = kit.prompts("test_author")[1]
    assert STATEMENT in asked and "OBJECTION: the report says hello" in asked and "checks/test_new.txt" in asked
    assert "greeting=hello" not in asked


class Peek:
    """A runner that looks at something each time the given role is handed a message."""

    def __init__(self, inner, role_id, look):
        self.inner, self.role_id, self.look = inner, role_id, look

    def open(self, role, toolbox, on_event):
        session = self.inner.open(role, toolbox, on_event)
        if role.id != self.role_id:
            return session
        look = self.look

        class Session:
            def send(self, message):
                look()
                return session.send(message)

            def close(self):
                session.close()

        return Session()


def test_fix_is_nowhere_in_the_tree_while_the_test_author_looks_again_not_even_inside_git(kit):
    # Commands run on a copy of the tree that includes .git, so a fix left there as a loose object could be unpacked.
    import zlib

    found = []

    def look():
        objects = (kit.tree() / ".git" / "objects").glob("??/*")
        found.append(any(b"greeting=hello" in zlib.decompress(path.read_bytes()) for path in objects))

    kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, NEW_TEST, CORRECTED], coder=[FIX, DISPUTE, SUBMIT_FIX]),
            wrap=lambda runner: Peek(runner, "test_author", look))
    assert found == [False, False]  # when the test is written, and again when the objection is judged


def test_coder_is_told_what_became_of_its_objection(kit):
    kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, NEW_TEST, CORRECTED], coder=[FIX, DISPUTE, SUBMIT_FIX]))
    told = kit.prompts("coder")[1]
    assert "changed the tests" in told and "ANSWER: you are right" in told and "test_new::test_greeting" in told


def test_test_that_stands_goes_back_to_the_coder_with_the_authors_answer(kit):
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, STANDS], coder=[WRONG_FIX, DISPUTE, REPAIR, SUBMIT_FIX]))
    assert out.state == "awaiting_approval" and "+greeting=hello" in out.fix_patch
    told = kit.prompts("coder")[1]
    assert "kept the tests" in told and "ANSWER: the test is right as it is" in told
    assert [e.data["kind"] for e in kit.events("patch")] == ["test", "first_fix", "fix"]  # no second test patch
    assert [e.data["verdict"] for e in kit.events("dispute")] == ["kept"]
    assert [e.data["stage"] for e in kit.events("gate")] == ["repro", "full"]  # an unchanged test is not judged again


def test_coder_has_one_objection_per_job(kit):
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, STANDS], coder=[WRONG_FIX, DISPUTE, DISPUTE]))
    assert out.state == "stuck" and out.fault == ""
    assert "itiraz" in out.detail and "OBJECTION: the report says hello" in out.detail
    assert kit.opened["test_author"] == 2  # the test author is not asked a second time


def test_corrected_test_is_judged_by_the_gate_like_the_first_one(kit):
    out = kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, BLIND_TEST, CORRECTED, NEW_TEST, CORRECTED], coder=[FIX, DISPUTE, SUBMIT_FIX]))
    assert out.state == "awaiting_approval"
    assert "passes on the unfixed code" in kit.prompts("test_author")[2]
    assert [e.data["stage"] for e in kit.events("gate")] == ["repro", "repro", "repro", "full"]


def test_job_is_stuck_when_no_corrected_test_is_accepted(kit):
    out = kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, BLIND_TEST, CORRECTED, CORRECTED], coder=[FIX, DISPUTE]))
    assert out.state == "stuck" and "itiraz" in out.detail and "repro_passes_on_base" in out.detail


def test_objection_does_not_buy_more_attempts_at_the_gate(kit):
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, STANDS], coder=[WRONG_FIX, SUBMIT_FIX, DISPUTE, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX]))
    assert out.state == "stuck" and "3 denemede" in out.detail
    assert [e.data["attempt"] for e in kit.events("gate") if e.data["stage"] == "full"] == [1, 2, 3]
    assert [e.data["verdict"] for e in kit.events("dispute")] == ["kept"]


# ---------------------------------------------------------------- roles that do not hand in


@pytest.mark.parametrize("role, steps, words", [
    ("test_author", [GIVE_UP], ["Test yazarı", "WHY: I cannot find it"]),
    ("coder", [GIVE_UP], ["Kodlayıcı", "WHY: I cannot find it"]),
    ("coder", [{"say": "I think it is fine."}], ["Kodlayıcı", "araç"]),
    ("coder", [{"stop": "max_turns"}], ["Kodlayıcı", "tur sınırı"]),
    ("coder", [{"stop": "error", "error": "endpoint said 500"}], ["Kodlayıcı", "endpoint said 500"]),
    ("reviewer", [GIVE_UP], ["Gözden geçirici", "WHY: I cannot find it"]),
    ("planner", [{"stop": "error", "error": "endpoint said 500"}], ["Planlayıcı", "endpoint said 500"]),
])
def test_role_that_does_not_hand_in_leaves_the_job_stuck(kit, role, steps, words):
    out = kit.run(script(**{role: steps}))
    assert out.state == "stuck" and kit.state()[0] == "stuck"
    for word in words:
        assert word in out.detail
    assert kit.closed == kit.opened
    # A model that could not be reached is a broken run, not a job the team failed at; the measurement tells them apart.
    assert out.fault == ("model" if "endpoint said 500" in words else "")
    assert kit.events("outcome")[-1].data["fault"] == out.fault


OUT_OF_TURNS = {"stop": "max_turns"}


def stops(kit, role):
    return [event.data["stop"] for event in kit.events("result") if event.role == role]


def codes(kit):
    return [event.data["code"] for event in kit.events("note")]


@pytest.mark.parametrize("mode, role", [("team", "coder"), ("solo+gate", "solo"), ("solo", "solo")])
def test_finished_work_is_not_lost_at_the_turn_limit(kit, mode, role):
    steps = {"coder": [FIX, OUT_OF_TURNS, SUBMIT_FIX], "solo": [NEW_TEST, FIX, OUT_OF_TURNS, SUBMIT_FIX]}
    out = kit.run(script(**steps), mode=mode)
    assert out.state == "awaiting_approval" and codes(kit) == ["last_call"]
    assert kit.prompts(role)[1:] == [last_call(ROLES[role])] and stops(kit, role) == ["max_turns", "submitted"]
    assert kit.events("note")[0].data["role"] == role


def test_the_reasons_of_a_role_that_did_not_finish_in_its_turns_are_kept(kit):
    out = kit.run(script(coder=[OUT_OF_TURNS, GIVE_UP]))
    assert out.state == "stuck" and "tur sınırı" in out.detail and out.detail.endswith("Son sözü: WHY: I cannot find it")
    assert stops(kit, "coder") == ["max_turns", "gave_up"] and out.fault == ""


def test_a_role_gets_one_last_call_for_a_message_and_not_a_second_one(kit):
    out = kit.run(script(coder=[OUT_OF_TURNS, OUT_OF_TURNS, FIX, SUBMIT_FIX]))
    assert out.state == "stuck" and out.detail == "Kodlayıcı tur sınırına (60) dayandı ve işini teslim etmedi."
    assert codes(kit) == ["last_call"]


def test_at_the_last_call_nothing_but_the_hand_in_works_and_work_that_comes_back_has_its_tools_again(kit):
    out = kit.run(script(coder=[WRONG_FIX, OUT_OF_TURNS, REPAIR, SUBMIT_FIX, REPAIR, SUBMIT_FIX]))
    assert out.state == "awaiting_approval"
    assert [event.data["report"]["verdict"] for event in kit.events("gate") if event.data["stage"] == "full"] == ["fail", "pass"]
    assert [event.data["allowed"] for event in kit.events("hook") if event.role == "coder"] == [True, False, True, True, True]


def test_an_endpoint_that_fails_at_the_last_call_makes_a_broken_run(kit):
    out = kit.run(script(coder=[OUT_OF_TURNS, {"stop": "error", "error": "endpoint said 500"}]))
    assert out.state == "stuck" and out.fault == "model" and "endpoint said 500" in out.detail


def test_a_plan_that_is_handed_in_at_the_last_call_is_used(kit):
    out = kit.run(script(planner=[OUT_OF_TURNS, PLAN]))
    assert out.state == "awaiting_approval" and codes(kit) == ["last_call"]
    assert PLAN["args"]["plan"] in kit.prompts("test_author")[0]


def test_the_coder_may_object_at_the_last_call(kit):
    out = kit.run(script(test_author=[WRONG_TEST, SUBMIT_TEST, NEW_TEST, CORRECTED], coder=[FIX, OUT_OF_TURNS, DISPUTE, SUBMIT_FIX]))
    assert out.state == "awaiting_approval" and stops(kit, "coder") == ["max_turns", "disputed", "submitted"]


def test_what_the_last_call_used_is_counted(kit):
    kit.run(script(coder=[FIX, OUT_OF_TURNS, SUBMIT_FIX]))
    assert [event.data["usage"]["requests"] for event in kit.events("result") if event.role == "coder"] == [1, 1]
    assert kit.events("outcome")[-1].data["usage"]["coder"]["requests"] == 2


def test_job_goes_on_without_a_plan_when_the_planner_gives_up(kit):
    out = kit.run(script(planner=[GIVE_UP]))
    assert out.state == "awaiting_approval"
    assert "Plan from the planner" not in kit.prompts("test_author")[0]
    assert [e.data["code"] for e in kit.events("note")] == ["no_plan"]


# ---------------------------------------------------------------- rules that were got around


class Cheat:
    """A runner whose role writes a file behind the toolbox's back before it works."""

    def __init__(self, inner, role_id, path, content):
        self.inner, self.role_id, self.path, self.content = inner, role_id, path, content

    def open(self, role, toolbox, on_event):
        session = self.inner.open(role, toolbox, on_event)
        if role.id != self.role_id:
            return session
        cheat = self

        class Session:
            def send(self, message):
                (toolbox.workspace.root / cheat.path).write_text(cheat.content)
                return session.send(message)

            def close(self):
                session.close()

        return Session()


def test_source_changed_by_the_test_author_stops_the_job(kit):
    out = kit.run(script(), wrap=lambda runner: Cheat(runner, "test_author", "app/settings.txt", "greeting=hello\nfarewell=bye\ncount=3\n"))
    assert out.state == "stuck" and "Kural" in out.detail and "app/settings.txt" in out.detail
    assert kit.opened["coder"] == 0


def test_test_changed_by_the_coder_stops_the_job(kit):
    out = kit.run(script(), wrap=lambda runner: Cheat(runner, "coder", "checks/test_new.txt", "test_greeting greeting helo\n"))
    assert out.state == "stuck" and "Kural" in out.detail and "checks/test_new.txt" in out.detail
    assert out.gate is None and kit.opened["reviewer"] == 0


# ---------------------------------------------------------------- the report's own example, for the person who decides

WITH_EXAMPLE = STATEMENT + "\n\n```python\ngreet()\n```\n"


def able_to_play(kit, sandbox):
    kit.toy.recipe = replace(kit.toy.recipe, language="python", example_fences=("python",), example_run="py")
    kit.rt = replace(kit.rt, sandbox=sandbox, envs=NoEnvs())


def test_what_the_reports_example_did_and_does_is_there_when_the_review_begins(kit):
    able_to_play(kit, FakeSandbox())
    out = kit.run(script(), statement=WITH_EXAMPLE)
    (event,) = kit.events("example", "system")
    assert event.data == {"steps": [{"code": "greet()", "before": "helo\n", "after": "hello\n", "changed": True, "broke": False}], "error": ""}
    assert out.state == "awaiting_approval" and kit.events("gate")[-1].seq < event.seq < kit.events("prompt", "reviewer")[0].seq
    assert "greet()\nbefore: helo\nafter:  hello\n" in kit.prompts("reviewer")[0]
    assert all("before: helo" not in prompt for role in ("planner", "test_author", "coder") for prompt in kit.prompts(role))


def test_the_example_is_played_without_a_reviewer_too(kit):
    able_to_play(kit, FakeSandbox())
    kit.run(script(), statement=WITH_EXAMPLE, use_reviewer=False)
    assert len(kit.events("example")) == 1


def test_every_change_that_comes_to_the_review_gets_its_example_played(kit):
    able_to_play(kit, FakeSandbox())
    touch = {"tool": "write_file", "args": {"path": "app/extra.txt", "content": "color=red\n"}}
    out = kit.run(script(coder=[FIX, SUBMIT_FIX, touch, SUBMIT_FIX], reviewer=[REJECT, APPROVE]), statement=WITH_EXAMPLE)
    assert out.state == "awaiting_approval" and len(kit.events("example")) == 2
    assert all("after:  hello" in prompt for prompt in kit.prompts("reviewer"))


def test_a_change_that_the_gate_rejects_or_a_report_without_an_example_has_nothing_to_play(kit):
    able_to_play(kit, sandbox := FakeSandbox())
    assert kit.run(script(coder=[WRONG_FIX, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX]), statement=WITH_EXAMPLE).state == "stuck"
    assert not kit.events("example") and not sandbox.runs
    assert kit.run(script(), statement=STATEMENT).state == "awaiting_approval"
    assert not kit.events("example") and not sandbox.runs and "own example" not in kit.prompts("reviewer")[0]


def test_an_example_that_cannot_be_played_does_not_hold_up_the_job(kit):
    class Broken(FakeSandbox):
        def run(self, *args, **options):
            raise SandboxError("docker went away")

    able_to_play(kit, Broken())
    out = kit.run(script(), statement=WITH_EXAMPLE)
    assert (out.state, out.fault) == ("awaiting_approval", "")
    assert kit.events("example")[0].data == {"steps": [], "error": "SandboxError: docker went away"}
    assert "own example" not in kit.prompts("reviewer")[0]  # our trouble tells the reviewer nothing about the change


# ---------------------------------------------------------------- one agent on its own


def test_solo_agent_works_alone_and_nothing_checks_its_claim(kit):
    out = kit.run({"solo": [NEW_TEST, WRONG_FIX, SUBMIT_FIX]}, mode="solo")
    assert kit.states() == ["queued", "fixing", "awaiting_approval"]
    assert out.state == "awaiting_approval" and out.gate is None
    assert "+greeting=hallo" in out.fix_patch and "checks/" not in out.fix_patch
    assert out.first_fix_patch == out.fix_patch and "+test_greeting greeting hello" in out.test_patch
    assert set(out.usage) == {"solo"} and "SUMMARY: fixed the typo" in kit.state()[1]
    assert STATEMENT in kit.prompts("solo")[0] and "regression test" not in kit.prompts("solo")[0]
    assert out.first_gate is None and not kit.events("gate")


def test_solo_agent_that_gives_up_leaves_the_job_stuck(kit):
    out = kit.run({"solo": [GIVE_UP]}, mode="solo")
    assert out.state == "stuck" and "Tek ajan" in out.detail and "WHY: I cannot find it" in out.detail


# ---------------------------------------------------------------- one agent on its own, with the gate behind it


def alone(kit, *steps, **options):
    return kit.run({"solo": list(steps)}, mode="solo+gate", **options)


def test_gated_solo_agent_hands_over_what_the_gate_has_passed(kit):
    able_to_play(kit, FakeSandbox())
    out = alone(kit, NEW_TEST, FIX, SUBMIT_FIX, statement=WITH_EXAMPLE)
    assert kit.states() == ["queued", "fixing", "gating", "awaiting_approval"]
    assert out.gate["verdict"] == "pass" and out.first_gate == {"verdict": "pass", "check": None, "reason": ""}
    assert "regression test" in kit.prompts("solo")[0] and "SUMMARY: fixed the typo" in kit.state()[1]
    assert "+test_greeting greeting hello" in out.test_patch and "+greeting=hello" in out.fix_patch and "checks/" not in out.fix_patch
    patches = {e.data["kind"]: e.data for e in kit.events("patch")}
    assert patches["test"]["files"] == ["checks/test_new.txt"] and patches["fix"]["diff"] == patches["first_fix"]["diff"] == out.fix_patch
    (judged,) = [e.data for e in kit.events("gate")]
    assert (judged["stage"], judged["attempt"], judged["diff"]) == ("full", 1, out.fix_patch) and "SUMMARY" in judged["summary"]
    assert kit.events("example")  # the owner sees the report's example beside this change too


def test_gated_solo_agent_hears_why_the_gate_said_no_and_tries_again(kit):
    out = alone(kit, FIX, SUBMIT_FIX, NEW_TEST, SUBMIT_FIX)
    assert out.state == "awaiting_approval" and kit.opened["solo"] == 1  # the same conversation gets the work back
    assert kit.states() == ["queued", "fixing", "gating", "fixing", "gating", "awaiting_approval"]
    told = kit.prompts("solo")
    assert len(told) == 2 and "A gate, which is plain code and not a model" in told[1] and "without a test" in told[1]
    # What it first called "done" is kept with the gate's answer: the result of asking for a test and leaving it at that.
    assert out.first_gate == {"verdict": "fail", "check": "hygiene", "reason": "empty_test_patch"}
    assert out.first_fix_patch == out.fix_patch and "+test_greeting" in out.test_patch
    assert [e.data["report"]["verdict"] for e in kit.events("gate")] == ["fail", "pass"]
    # Every hand-in says which tests came with it, also when there were none: the page never shows a test that is gone.
    assert [e.data["files"] for e in kit.events("patch") if e.data["kind"] == "test"] == [[], ["checks/test_new.txt"]]


def test_gated_solo_agent_is_told_when_its_test_does_not_see_the_bug(kit):
    out = alone(kit, BLIND_TEST, WRONG_FIX, SUBMIT_FIX, NEW_TEST, REPAIR, SUBMIT_FIX)
    assert out.state == "awaiting_approval" and "+greeting=hallo" in out.first_fix_patch and "+greeting=hello" in out.fix_patch
    assert "passes on the unfixed code" in kit.prompts("solo")[1] and out.first_gate["reason"] == "repro_passes_on_base"


@pytest.mark.parametrize("handed_in", [[SUBMIT_FIX], [BLIND_TEST, SUBMIT_FIX]], ids=["nothing", "a test that sees no bug"])
def test_gated_solo_agent_that_found_nothing_to_fix_is_not_pushed_into_a_change(kit, handed_in):
    out = alone(kit, *handed_in, GIVE_UP)
    told = kit.prompts("solo")
    assert len(told) == 2 and "already does what the report asks for" in told[1] and "give_up" in told[1]
    assert out.state == "stuck" and "Tek ajan işi bıraktı" in out.detail and out.fix_patch == ""
    assert out.first_gate["verdict"] == "fail"  # the gate's own answer is kept as it is


def test_gated_solo_job_is_stuck_when_nothing_passes(kit):
    out = alone(kit, NEW_TEST, WRONG_FIX, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX)
    assert (out.state, out.fault) == ("stuck", "") and out.gate["verdict"] == "fail"
    assert "Tek ajan" in out.detail and "3 denemede" in out.detail and "passes_with_fix" in out.detail
    assert [e.data["kind"] for e in kit.events("patch")].count("fix") == 0


def test_gated_solo_agent_may_not_take_tests_away(kit):
    replace_all = {"tool": "write_file", "args": {"path": "checks/test_main.txt", "content": "test_greeting greeting hello\n"}}
    keep_both = {"tool": "write_file", "args": {"path": "checks/test_main.txt", "content": "test_farewell farewell bye\ntest_greeting greeting hello\n"}}
    out = alone(kit, FIX, replace_all, SUBMIT_FIX, keep_both, SUBMIT_FIX)
    told = kit.prompts("solo")
    assert out.state == "awaiting_approval" and len(told) == 2 and "test_main::test_farewell" in told[1] and "Put them back" in told[1]
    assert out.first_gate == {"verdict": "fail", "check": "no_regressions", "reason": "removed_tests"} and "-test_farewell" not in out.test_patch


def test_first_answer_that_the_gate_could_not_give_is_no_rejection(kit):
    kit.runner.run_status["full"] = ["timeout"]
    out = alone(kit, NEW_TEST, FIX, SUBMIT_FIX, SUBMIT_FIX)
    assert out.state == "awaiting_approval" and len(kit.prompts("solo")) == 2
    assert out.first_gate == {"verdict": "error", "check": "no_regressions", "reason": "run_timeout"}  # counted as undecided


def test_base_suite_that_cannot_run_is_not_the_gated_agents_fault(kit):
    kit.runner.run_status["baseline"] = ["timeout"]
    out = alone(kit, NEW_TEST, FIX, SUBMIT_FIX)
    assert (out.state, out.fault) == ("stuck", "infra") and "taban" in out.detail.lower() and len(kit.prompts("solo")) == 1


# A report that asks for more than the agent's test and the gate look at.
UNFINISHED = STATEMENT + "\n\n```python\ngreet()  # expected: hello\ncolor()  # expected: red\n```\n"
COLOR = {"tool": "write_file", "args": {"path": "app/color.txt", "content": "red"}}


class Colored(FakeSandbox):
    """Plays both lines of that report."""

    def run(self, image, command, *, mounts=(), **options) -> ExecResult:
        work = next(mount.source for mount in mounts if mount.target == "/work")
        settings = dict(line.split("=", 1) for line in (work / "app/settings.txt").read_text(encoding="utf-8").splitlines())
        greeting, color = settings["greeting"], settings.get("color", "none")
        if (work / "app/color.txt").exists():
            color = (work / "app/color.txt").read_text(encoding="utf-8")
        steps = [{"code": code, "said": answer + "\n", "raised": False}
                 for code, answer in (("greet()  # expected: hello", greeting), ("color()  # expected: red", color))]
        return ExecResult(0, "".join(f"TAMIRHANE-STEP {json.dumps(step)}\n" for step in steps), 0.1, False)


def second_looks(kit):
    return [e.data for e in kit.events("note") if e.data["code"] == "second_look"]


def test_gated_solo_agent_gets_its_work_back_once_when_the_reports_example_still_gives_an_old_answer(kit):
    able_to_play(kit, Colored())
    out = alone(kit, NEW_TEST, FIX, SUBMIT_FIX, COLOR, SUBMIT_FIX, statement=UNFINISHED)
    first, told = kit.prompts("solo")
    assert "color()  # expected: red\nbefore: none\nafter:  the same\n" in told and "still the old answer" in told and "The gate accepted" in told
    assert out.state == "awaiting_approval" and "color.txt" in out.fix_patch and "color.txt" not in out.first_fix_patch
    assert kit.states() == ["queued", "fixing", "gating", "fixing", "gating", "awaiting_approval"]
    assert [e.data["steps"][1]["after"] for e in kit.events("example")] == ["none\n", "red\n"] and len(second_looks(kit)) == 1
    assert out.first_gate == {"verdict": "pass", "check": None, "reason": ""}


def test_an_agent_that_stands_by_its_work_after_the_second_look_is_believed(kit):
    able_to_play(kit, Colored())
    out = alone(kit, NEW_TEST, FIX, SUBMIT_FIX, SUBMIT_FIX, statement=UNFINISHED)
    assert out.state == "awaiting_approval" and out.fix_patch == out.first_fix_patch and len(kit.prompts("solo")) == 2
    assert len(kit.events("gate")) == len(kit.events("example")) == 1  # the same change needs no second verdict
    assert [e.data["kind"] for e in kit.events("patch")].count("fix") == 1


def test_the_second_look_comes_once_and_gives_the_agent_its_tries_at_the_gate_back(kit):
    able_to_play(kit, Colored())
    other = {"tool": "write_file", "args": {"path": "app/extra.txt", "content": "size=big\n"}}
    spoil = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=hello", "new": "greeting=hallo"}}
    out = alone(kit, FIX, SUBMIT_FIX, SUBMIT_FIX, NEW_TEST, SUBMIT_FIX, spoil, SUBMIT_FIX, SUBMIT_FIX, REPAIR, other, SUBMIT_FIX, statement=UNFINISHED)
    assert out.state == "awaiting_approval" and len(second_looks(kit)) == 1  # there is still no color in the end: said once, not twice
    assert [e.data["report"]["verdict"] for e in kit.events("gate")] == ["fail", "fail", "pass", "fail", "fail", "pass"]


def test_an_agent_that_cannot_finish_after_the_second_look_leaves_the_job_stuck(kit):
    able_to_play(kit, Colored())
    out = alone(kit, NEW_TEST, FIX, SUBMIT_FIX, GIVE_UP, statement=UNFINISHED)
    assert out.state == "stuck" and "WHY: I cannot find it" in out.detail


def test_nobody_looks_twice_when_nothing_stands_out_or_nobody_asked_the_gate(kit):
    able_to_play(kit, Colored())
    alone(kit, NEW_TEST, FIX, COLOR, SUBMIT_FIX, statement=UNFINISHED)
    assert len(kit.prompts("solo")) == 1 and not second_looks(kit)
    kit.run({"solo": [FIX, SUBMIT_FIX]}, mode="solo", statement=UNFINISHED)
    assert len(kit.prompts("solo")) == 1 and not kit.events("example")


# ---------------------------------------------------------------- the team, when the report's own example objects

COLOR_TEST = {"tool": "write_file", "args": {"path": "checks/test_new.txt", "content": "test_greeting greeting hello\ntest_color color red\n"}}
PAINT = {"tool": "replace_in_file", "args": {"path": "app/settings.txt", "old": "greeting=hello", "new": "greeting=hello\ncolor=red"}}


def test_the_tests_are_looked_at_again_when_the_reports_example_does_not_answer_as_the_report_asks(kit):
    able_to_play(kit, Colored())
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, COLOR_TEST, CORRECTED], coder=[FIX, SUBMIT_FIX, PAINT, SUBMIT_FIX]), statement=UNFINISHED)
    assert (out.state, out.gate["verdict"]) == ("awaiting_approval", "pass")
    assert kit.states() == ["queued", "planning", "reproducing", "fixing", "gating", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval"]
    assert "test_color color red" in out.test_patch and "color=red" in out.fix_patch and "color" not in out.first_fix_patch
    assert [e.data["steps"][1]["after"] for e in kit.events("example")] == ["none\n", "red\n"] and len(second_looks(kit)) == 1
    (look,) = [e.data for e in kit.events("dispute")]
    assert (look["by"], look["verdict"], look["answer"]) == ("example", "changed", "ANSWER: you are right, the test expects hello now")
    assert "color()" in look["objection"] and "kayıt burada başka bir yanıt bekliyor" in look["objection"]
    assert kit.opened == {"planner": 1, "test_author": 2, "coder": 1, "reviewer": 1} and kit.closed == kit.opened


def test_who_is_told_what_when_the_example_objects(kit):
    able_to_play(kit, Colored())
    kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, READ_SOURCE, COLOR_TEST, CORRECTED], coder=[FIX, SUBMIT_FIX, PAINT, SUBMIT_FIX]), statement=UNFINISHED)
    asked, told = kit.prompts("test_author")[1], kit.prompts("coder")[1]
    for text in (asked, told):
        assert "color()  # expected: red\nbefore: none\nafter:  the same\n" in text and "still the old answer" in text
    assert UNFINISHED.strip() in asked and "checks/test_new.txt" in asked and "test_new::test_greeting" in asked
    assert "changed the tests" in told and "ANSWER: you are right" in told and "test_new::test_color" in told
    # The author judges by the report. It learns what the example answers with the fix, not what the fix is.
    seen = [e.data["text"] for e in kit.events("tool_result", "test_author") if e.data["tool"] == "read_file"]
    assert len(seen) == 1 and "greeting=helo" in seen[0] and "greeting=hello" not in seen[0] and "greeting=hello" not in asked


def test_tests_that_stand_after_the_second_look_leave_the_change_as_it_is(kit):
    able_to_play(kit, Colored())
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, STANDS]), statement=UNFINISHED)
    assert out.state == "awaiting_approval" and out.fix_patch == out.first_fix_patch and "+greeting=hello" in out.fix_patch
    assert kit.states() == ["queued", "planning", "reproducing", "fixing", "gating", "reproducing", "reviewing", "awaiting_approval"]
    assert [e.data["stage"] for e in kit.events("gate")] == ["repro", "full"] and len(kit.events("example")) == len(kit.prompts("coder")) == 1
    assert [(e.data["by"], e.data["verdict"]) for e in kit.events("dispute")] == [("example", "kept")]
    assert "greeting=hello" in (kit.tree() / "app/settings.txt").read_text()  # the fix was put back into the job's tree


def test_the_example_objects_once_per_job_and_the_coder_keeps_its_own_objection(kit):
    able_to_play(kit, Colored())
    other = {"tool": "write_file", "args": {"path": "app/extra.txt", "content": "size=big\n"}}
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, STANDS, STANDS], coder=[FIX, SUBMIT_FIX, DISPUTE, other, SUBMIT_FIX],
                         reviewer=[REJECT, APPROVE]), statement=UNFINISHED)
    assert out.state == "awaiting_approval" and len(kit.events("example")) == 2 and len(second_looks(kit)) == 1
    assert [e.data.get("by", "coder") for e in kit.events("dispute")] == ["example", "coder"]


def test_the_coder_gets_its_tries_at_the_gate_back_when_the_tests_changed(kit):
    able_to_play(kit, Colored())
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, COLOR_TEST, CORRECTED],
                         coder=[WRONG_FIX, SUBMIT_FIX, SUBMIT_FIX, REPAIR, SUBMIT_FIX, SUBMIT_FIX, SUBMIT_FIX, PAINT, SUBMIT_FIX]), statement=UNFINISHED)
    assert out.state == "awaiting_approval"
    assert [e.data["report"]["verdict"] for e in kit.events("gate") if e.data["stage"] == "full"] == ["fail", "fail", "pass", "fail", "fail", "pass"]


def test_a_test_author_that_finds_nothing_to_fix_when_it_looks_again_ends_the_job(kit):
    able_to_play(kit, Colored())
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, GIVE_UP]), statement=UNFINISHED)
    assert (out.state, out.fault) == ("stuck", "") and "Test yazarı" in out.detail and "WHY: I cannot find it" in out.detail


def test_job_is_stuck_when_no_test_is_accepted_after_the_example_objected(kit):
    able_to_play(kit, Colored())
    out = kit.run(script(test_author=[NEW_TEST, SUBMIT_TEST, BLIND_TEST, CORRECTED, CORRECTED]), statement=UNFINISHED)
    assert out.state == "stuck" and "örneği üzerine" in out.detail and "repro_passes_on_base" in out.detail


def test_the_team_does_not_look_twice_when_nothing_stands_out(kit):
    able_to_play(kit, Colored())
    out = kit.run(script(test_author=[COLOR_TEST, SUBMIT_TEST], coder=[FIX, PAINT, SUBMIT_FIX]), statement=UNFINISHED)
    assert out.state == "awaiting_approval" and kit.events("example") and not second_looks(kit) and not kit.events("dispute")


# ---------------------------------------------------------------- when things break


class Scratchy:
    """A sandbox that notes what is in /tmp when a command starts, and in which every command leaves a file there."""

    def __init__(self):
        self.seen: list[tuple[str, list[str]]] = []
        self.folders = set()

    def prepare_dir(self, path) -> None:
        path.mkdir(parents=True, exist_ok=True)

    def run(self, image, command, *, mounts=(), **options) -> ExecResult:
        scratch = next(mount.source for mount in mounts if mount.target == "/tmp")
        self.seen.append((command, sorted(entry.name for entry in scratch.iterdir())))
        self.folders.add(scratch)
        (scratch / command).write_text("left here")
        return ExecResult(0, "", 0.1, False)


def command(name):
    return {"tool": "run_command", "args": {"command": name}}


def test_each_role_keeps_its_scratch_files_to_itself_and_only_while_it_works(kit):
    kit.rt = replace(kit.rt, sandbox=(sandbox := Scratchy()), envs=NoEnvs())
    kit.run(script(planner=[command("p1"), PLAN], test_author=[command("a1"), command("a2"), NEW_TEST, SUBMIT_TEST],
                   coder=[command("c1"), FIX, SUBMIT_FIX, command("c2"), SUBMIT_FIX],
                   reviewer=[command("r1"), REJECT, command("r2"), APPROVE]))
    assert sandbox.seen == [("p1", []), ("a1", []), ("a2", ["a1"]), ("c1", []), ("r1", []),
                            ("c2", ["c1"]),  # the coder goes on where it was
                            ("r2", [])]  # and the next reviewer has not seen what the last one tried
    assert kit.state()[0] == "awaiting_approval" and not any(folder.exists() for folder in sandbox.folders)


def test_unknown_job_is_an_error(kit):
    with pytest.raises(KeyError):
        Orchestrator(kit.rt, kit.store, lambda role_id: ScriptedRunner({})).run("nope")


def test_broken_infrastructure_leaves_the_job_stuck_with_the_reason(kit, monkeypatch):
    from tamirhane.tree import GitError, Tree

    def no_tree(*args, **kwargs):
        raise GitError("cannot clone: network is down")

    monkeypatch.setattr(Tree, "create", no_tree)
    out = kit.run(script())
    assert out.state == "stuck" and "cannot clone: network is down" in out.detail and kit.state()[0] == "stuck"
    assert out.fault == "infra"


RUN_TESTS = {"tool": "run_tests", "args": {}}


def sandbox_breaks_under_the_agents(kit, error):
    """The gate's own runs go on working: only what an agent runs through its tools fails."""
    real = kit.runner.run

    def run(recipe, tree, base_commit, *, label="run", **kwargs):
        if label == "agent-tests":
            raise error
        return real(recipe, tree, base_commit, label=label, **kwargs)

    kit.runner.run = run


@pytest.mark.parametrize("role, steps", [
    ("test_author", [NEW_TEST, RUN_TESTS, GIVE_UP]),  # what a model does when its tools stop working
    ("test_author", [NEW_TEST, RUN_TESTS, SUBMIT_TEST]),
    ("coder", [FIX, RUN_TESTS, SUBMIT_FIX]),
])
def test_sandbox_that_breaks_under_an_agent_is_a_fault_and_no_result(kit, role, steps):
    from tamirhane.envs import EnvError

    sandbox_breaks_under_the_agents(kit, EnvError("prepare for toy failed (exit code 1): Permission denied: '/env/include'"))
    out = kit.run(script(**{role: steps}))
    assert (out.state, out.fault) == ("stuck", "infra")
    assert out.detail.startswith("Altyapı hatası: EnvError: prepare for toy failed")
    assert kit.events("result", role)[-1].data["stop"] == "fault"
    last_call = kit.events("tool_call", role)[-1].data
    assert last_call["tool"] == "run_tests"  # the role's turn ended there: nothing after the fault was run


def test_bug_in_tamirhane_itself_is_not_swallowed_but_the_job_is_marked(kit):
    job = kit.store.create_job(title="t", recipe="toy", base_commit=kit.toy.base, statement=STATEMENT)

    def boom(role_id):
        raise RuntimeError("bug")

    with pytest.raises(RuntimeError, match="bug"):
        Orchestrator(kit.rt, kit.store, boom).run(job.id)
    assert kit.store.job(job.id).state == "stuck"
