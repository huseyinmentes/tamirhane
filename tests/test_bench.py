import json
from pathlib import Path

import pytest

from tamirhane.bench import Arm, parse_arm, render_markdown, run_bench, stale_score, stale_task, summarize, why_not
from tamirhane.llm.base import Usage
from tamirhane.orchestrator import Outcome
from tamirhane.roles import _ALONE_REASONS, _GATE_REASONS, _REPRO_REASONS
from tamirhane.scorer import Score
from tests.pages import needs_node, run as run_in_node
from tests.test_miner import make_task

TEAM, SOLO, GATED = Arm("team", "strong"), Arm("solo", "strong"), Arm("solo+gate", "strong")


def outcome(state="awaiting_approval", first="GOOD", final="GOOD", fault="", seconds=10.0, tokens=(1000, 100), cost=None, first_gate=None):
    usage = {"coder": Usage(input_tokens=tokens[0], output_tokens=tokens[1], cost_usd=cost, requests=3)}
    return Outcome(state=state, detail="why" if state == "stuck" else "", first_fix_patch=first, test_patch="T",
                   fix_patch=final if state == "awaiting_approval" else first, gate=None, usage=usage, seconds=seconds, fault=fault, first_gate=first_gate)


def score(task, patch):
    """A patch named GOOD passes the hidden tests, BROKEN cannot be scored, NO-DOCKER breaks the scorer, anything else fails them."""
    if patch == "NO-DOCKER":
        raise OSError("docker could not run the container")
    if patch == "BROKEN":
        return Score(status="run_error", resolved=False, f2p_failed=[], p2p_broken=[], duration_s=0.1)
    return Score(status="resolved" if patch == "GOOD" else "unresolved", resolved=patch == "GOOD", f2p_failed=[], p2p_broken=[], duration_s=0.1)


class Kit:
    def __init__(self, toy, tmp_path):
        self.tasks = [make_task(toy, id=f"toy-{n}") for n in range(1, 5)]
        self.out = tmp_path / "run"
        self.plan: dict[tuple[str, str], object] = {}
        self.calls: list[tuple[str, str]] = []

    def run_job(self, task, arm):
        self.calls.append((task.id, arm.id))
        result = self.plan.get((task.id, arm.id), outcome())
        if isinstance(result, Exception):
            raise result
        return "job-" + task.id, result

    def bench(self, arms=(TEAM,), **kwargs):
        return run_bench(self.tasks, list(arms), run_job=self.run_job, score=score, out=self.out, **kwargs)

    def bench_elsewhere(self):
        return run_bench(self.tasks, [TEAM], run_job=self.run_job, score=score, out=self.out.with_name("ordinary"))

    def rows(self):
        return [json.loads(line) for line in (self.out / "results.jsonl").read_text().splitlines()]


@pytest.fixture
def kit(toy, tmp_path):
    return Kit(toy, tmp_path)


def test_arm_is_written_as_mode_and_model():
    assert parse_arm("team:gemini-flash-lite") == Arm("team", "gemini-flash-lite")
    assert Arm("solo", "claude-opus").id == "solo:claude-opus"
    assert parse_arm("solo+gate:claude-opus") == Arm("solo+gate", "claude-opus")
    for bad in ("gemini", "duo:x", "team:", ":x"):
        with pytest.raises(ValueError, match="team:MODEL"):
            parse_arm(bad)


def test_every_task_runs_in_every_arm_and_each_result_is_one_line(kit):
    result = kit.bench(arms=(TEAM, SOLO))
    assert sorted(kit.calls) == sorted((t.id, a.id) for t in kit.tasks for a in (TEAM, SOLO))
    rows = kit.rows()
    assert len(rows) == 8 and result["rows"] == rows
    row = next(r for r in rows if r["task"] == "toy-1" and r["arm"] == "team:strong")
    assert (row["mode"], row["model"], row["job"], row["state"], row["recipe"]) == ("team", "strong", "job-toy-1", "awaiting_approval", "toy")
    assert row["first"] == {"status": "resolved", "resolved": True} and row["final"] == {"status": "resolved", "resolved": True}
    assert row["usage"] == {"input_tokens": 1000, "output_tokens": 100, "cost_usd": None, "requests": 3} and row["seconds"] == 10.0
    assert json.loads((kit.out / "summary.json").read_text()) == result["summary"]
    assert (kit.out / "summary.md").read_text() == render_markdown(result)


def test_summary_tells_the_claims_apart_from_the_truth(kit):
    kit.plan = {
        ("toy-1", "team:strong"): outcome(first="GOOD", final="GOOD"),  # right from the start
        ("toy-2", "team:strong"): outcome(first="BAD", final="GOOD"),  # the gate sent a wrong "done" back and it got fixed
        ("toy-3", "team:strong"): outcome(state="stuck", first="BAD"),  # a wrong "done" that the gate never let through
        ("toy-4", "team:strong"): outcome(state="stuck", first=None),  # no test caught the bug: nobody claimed anything
    }
    arm = kit.bench()["summary"]["arms"]["team:strong"]
    assert arm["runs"] == 4
    assert arm["gate_off"] == {"claims": 3, "correct": 1, "false_done": 2, "accuracy": pytest.approx(1 / 3)}
    assert arm["gate_on"] == {"claims": 2, "correct": 2, "false_done": 0, "accuracy": 1.0}
    assert (arm["stuck"], arm["resolved"]) == (2, 2)
    assert (arm["false_done_stopped"], arm["correct_done_lost"]) == (2, 0)


def test_what_the_gate_had_let_through_is_not_counted_as_stopped_by_the_gate(kit):
    kit.plan = {("toy-1", TEAM.id): outcome(first="BAD", final="GOOD", first_gate=PASS),  # the report's own example sent it back
                ("toy-2", TEAM.id): outcome(state="stuck", first="BAD", first_gate=STILL_FAILS),
                ("toy-3", TEAM.id): outcome(first="BAD", final="BAD", first_gate=PASS),  # it got out: nobody stopped it
                ("toy-4", TEAM.id): outcome(first_gate=PASS)}
    result = kit.bench()
    arm = result["summary"]["arms"]["team:strong"]
    assert (arm["false_done_stopped"], arm["false_done_passed_at_first"]) == (2, 1)
    assert "yanlış \"bitti\": 2 (1 tanesini kapı ilk gelişte geçirmişti); yolda" in render_markdown(result)


def test_gate_can_also_cost_a_correct_fix_and_the_summary_says_so(kit):
    kit.plan = {("toy-1", "team:strong"): outcome(state="stuck", first="GOOD"),  # right, but stuck at the gate or the review
                ("toy-2", "team:strong"): outcome(first="GOOD", final="BAD")}  # right, then "improved" into a wrong one
    arm = kit.bench()["summary"]["arms"]["team:strong"]
    assert arm["correct_done_lost"] == 2 and arm["gate_on"]["false_done"] == 1


def test_solo_arm_has_one_claim_per_job_and_no_gate(kit):
    kit.plan = {("toy-1", "solo:strong"): outcome(first="BAD", final="BAD"), ("toy-2", "solo:strong"): outcome(state="stuck", first=None)}
    arm = kit.bench(arms=(SOLO,))["summary"]["arms"]["solo:strong"]
    assert arm["gate_off"] == {"claims": 3, "correct": 2, "false_done": 1, "accuracy": pytest.approx(2 / 3)}
    assert arm["gate_on"] is None and (arm["stuck"], arm["resolved"]) == (1, 2)


def test_accuracy_is_not_invented_when_nobody_claimed_anything(kit):
    kit.plan = {(t.id, "team:strong"): outcome(state="stuck", first=None) for t in kit.tasks}
    arm = kit.bench()["summary"]["arms"]["team:strong"]
    assert arm["gate_off"]["accuracy"] is None and arm["gate_on"]["accuracy"] is None
    assert "—" in render_markdown({"summary": {"arms": {"team:strong": arm}, "tasks": 4}, "rows": []})


def test_time_tokens_and_cost_are_added_up(kit):
    kit.plan = {("toy-1", "team:strong"): outcome(seconds=30.0, tokens=(5000, 500), cost=0.25),
                ("toy-2", "team:strong"): outcome(seconds=50.0, cost=0.5)}
    result = kit.bench()
    arm = result["summary"]["arms"]["team:strong"]
    assert (arm["seconds"], arm["input_tokens"], arm["output_tokens"], arm["requests"]) == (100.0, 8000, 800, 12)
    assert arm["cost_usd"] == pytest.approx(0.75) and arm["cost_known_runs"] == 2
    assert "0,75 USD (2 koşuda biliniyor)" in render_markdown(result)


def test_run_that_broke_is_not_an_outcome_and_is_tried_again_on_resume(kit):
    kit.plan = {("toy-1", "team:strong"): RuntimeError("docker is gone"),
                ("toy-2", "team:strong"): outcome(state="stuck", first=None, fault="model"),  # the model could not be reached
                ("toy-3", "team:strong"): outcome(first="BROKEN", final="BROKEN")}  # the hidden tests could not be run
    first = kit.bench()
    arm = first["summary"]["arms"]["team:strong"]
    assert (arm["runs"], arm["errors"], arm["stuck"]) == (1, 3, 0)
    assert [r["error"] for r in kit.rows()] == ["RuntimeError: docker is gone", "model", "score: run_error", ""]

    kit.plan, kit.calls = {}, []
    again = kit.bench(resume=True)
    assert sorted(kit.calls) == [("toy-1", "team:strong"), ("toy-2", "team:strong"), ("toy-3", "team:strong")]
    arm = again["summary"]["arms"]["team:strong"]
    assert (arm["runs"], arm["errors"], arm["retried"]) == (4, 0, 3)
    assert len(kit.rows()) == 7  # the failed tries stay in the file
    assert [r.get("attempt", 1) for r in again["rows"]] == [2, 2, 2, 1]


def test_run_that_broke_is_not_scored(kit):
    kit.plan = {("toy-1", "team:strong"): outcome(state="stuck", first="GOOD", fault="infra")}
    scored = []
    result = run_bench(kit.tasks[:2], [TEAM], run_job=kit.run_job, score=lambda task, patch: scored.append(task.id) or score(task, patch),
                       out=kit.out)
    assert scored == ["toy-2"]  # one patch, asked once: the first "done" and the delivered fix of toy-2 are the same text
    assert (result["rows"][0]["error"], result["rows"][0]["first"]) == ("infra", None)


def test_scorer_that_breaks_costs_one_run_not_the_whole_measurement(kit):
    kit.plan = {("toy-2", "team:strong"): outcome(first="NO-DOCKER", final="NO-DOCKER")}
    result = kit.bench()
    assert [r["error"] for r in result["rows"]] == ["", "score: OSError: docker could not run the container", "", ""]
    assert (result["rows"][1]["first"], result["rows"][1]["final"]) == (None, None)  # half a score is no score
    assert result["summary"]["arms"]["team:strong"]["runs"] == 3


def test_resume_keeps_finished_runs_and_survives_a_torn_last_line(kit):
    kit.bench()
    with (kit.out / "results.jsonl").open("a") as stream:
        stream.write('{"task": "toy-1", "arm": "solo:st')  # the process died while writing
    kit.calls = []
    result = kit.bench(arms=(TEAM, SOLO), resume=True)
    assert sorted(kit.calls) == [(t.id, "solo:strong") for t in kit.tasks]
    assert len(result["rows"]) == 8
    assert all(json.loads(line) for line in (kit.out / "results.jsonl").read_text().splitlines()[5:])
    kit.calls = []
    kit.bench(arms=(TEAM, SOLO), resume=True)
    assert kit.calls == []  # the torn line did not swallow the row written after it


def test_resume_reads_a_row_with_a_strange_character_in_it(kit):
    kit.bench()
    log = kit.out / "results.jsonl"
    log.write_text(log.read_text(encoding="utf-8").replace('"detail": "', '"detail": "a\u2028b'), encoding="utf-8")
    kit.calls = []
    kit.bench(resume=True)
    assert kit.calls == []


def test_without_resume_an_old_result_file_is_not_silently_mixed_in(kit):
    kit.bench()
    with pytest.raises(FileExistsError, match="--resume"):
        kit.bench()


def test_rows_are_reported_as_they_finish_and_work_can_be_shared(kit):
    seen = []
    kit.bench(arms=(TEAM, SOLO), workers=3, on_row=seen.append)
    assert len(seen) == 8 and {r["task"] for r in seen} == {t.id for t in kit.tasks}


def test_caller_is_told_how_much_work_is_ahead_before_it_starts(kit):
    kit.plan = {("toy-3", "team:strong"): RuntimeError("docker is gone")}
    plans = []
    kit.bench(on_plan=lambda to_run, kept: plans.append((to_run, kept, len(kit.calls))))
    kit.bench(resume=True, on_plan=lambda to_run, kept: plans.append((to_run, kept, len(kit.calls))))
    assert plans == [(4, 0, 0), (1, 3, 4)]  # told before the first job; the broken run is run again, three results are kept


def test_summary_of_rows_alone_matches_the_run(kit):
    result = kit.bench(arms=(TEAM, SOLO))
    assert summarize(result["rows"]) == result["summary"]


def test_markdown_report_has_one_row_per_arm(kit):
    kit.plan = {("toy-2", "team:strong"): outcome(first="BAD", final="GOOD"), ("toy-3", "team:strong"): outcome(state="stuck", first="BAD")}
    text = render_markdown(kit.bench(arms=(TEAM, SOLO)))
    assert "4 görev" in text
    assert "| `team:strong` | 4 | 2/4 (%50) | 3/3 (%100) | 1 | 3 | 0 |" in text
    assert "| `solo:strong` | 4 | 4/4 (%100) | — | 0 | 4 | 0 |" in text
    assert "Size gelmeden durdurulan ya da düzelen yanlış \"bitti\": 2; yolda kaybolan doğru \"bitti\": 0." in text


CHEAP = Arm("team", "cheap")


def no_answer():
    return outcome(state="stuck", first=None, fault="model")


def test_model_that_stops_answering_ends_its_runs_and_spares_the_other_tasks(kit):
    kit.plan = {("toy-1", "team:strong"): no_answer(), ("toy-2", "team:strong"): no_answer()}
    result = kit.bench(arms=(TEAM, CHEAP), stop_after_faults=2)
    assert [c for c in kit.calls if c[1] == "team:strong"] == [("toy-1", "team:strong"), ("toy-2", "team:strong")]  # toy-3 and toy-4 were not started
    assert [c[0] for c in kit.calls if c[1] == "team:cheap"] == ["toy-1", "toy-2", "toy-3", "toy-4"]  # the other model goes on
    assert len(kit.rows()) == 6 and len(result["rows"]) == 6
    assert result["summary"]["halted"] == ["strong"]
    assert result["summary"]["skipped"] == [["toy-3", "team:strong"], ["toy-4", "team:strong"]]
    assert result["summary"]["arms"]["team:strong"]["errors"] == 2 and result["summary"]["arms"]["team:cheap"]["runs"] == 4
    text = (kit.out / "summary.md").read_text()
    assert "2 koşu yapılmadı" in text and "`strong`" in text and "--resume" in text


def test_every_arm_of_the_halted_model_stops(kit):
    kit.plan = {("toy-1", "team:strong"): no_answer(), ("toy-1", "solo:strong"): no_answer()}
    result = kit.bench(arms=(TEAM, SOLO), stop_after_faults=2)
    assert kit.calls == [("toy-1", "team:strong"), ("toy-1", "solo:strong")]
    assert len(result["summary"]["skipped"]) == 6


def test_one_answer_in_between_means_the_model_is_alive(kit):
    kit.plan = {("toy-1", "team:strong"): no_answer(), ("toy-3", "team:strong"): no_answer()}
    result = kit.bench(stop_after_faults=2)
    assert len(kit.calls) == 4 and result["summary"]["halted"] == [] and result["summary"]["skipped"] == []


def test_trouble_that_is_not_the_models_does_not_halt_it(kit):
    kit.plan = {("toy-1", "team:strong"): RuntimeError("docker is gone"), ("toy-2", "team:strong"): outcome(state="stuck", first=None, fault="infra"),
                ("toy-3", "team:strong"): outcome(first="BROKEN", final="BROKEN")}
    result = kit.bench(stop_after_faults=2)
    assert len(kit.calls) == 4 and result["summary"]["halted"] == []


def test_halted_measurement_is_finished_by_resume(kit):
    kit.plan = {("toy-1", "team:strong"): no_answer(), ("toy-2", "team:strong"): no_answer()}
    kit.bench(stop_after_faults=2)
    kit.plan, kit.calls = {}, []
    result = kit.bench(resume=True, stop_after_faults=2)
    assert sorted(kit.calls) == [(f"toy-{n}", "team:strong") for n in (1, 2, 3, 4)]
    assert result["summary"]["skipped"] == [] and result["summary"]["arms"]["team:strong"]["runs"] == 4
    assert "koşu yapılmadı" not in (kit.out / "summary.md").read_text()


def test_halting_can_be_switched_off(kit):
    kit.plan = {(f"toy-{n}", "team:strong"): no_answer() for n in (1, 2, 3, 4)}
    result = kit.bench(stop_after_faults=0)
    assert len(kit.calls) == 4 and result["summary"]["halted"] == []


def test_by_default_three_unanswered_runs_in_a_row_halt_the_model(kit):
    kit.plan = {(f"toy-{n}", "team:strong"): no_answer() for n in (1, 2, 3, 4)}
    result = kit.bench()
    assert len(kit.calls) == 3 and result["summary"]["halted"] == ["strong"]


# ---------------------------------------------------------------- stale reports: the bug is already fixed


def test_stale_task_is_the_same_report_on_the_code_that_already_holds_the_fix(kit):
    task = kit.tasks[0]
    before = task.base_commit
    old = stale_task(task)
    assert old.base_commit == task.fix_commit != before
    assert (old.id, old.statement, old.fix_commit) == (task.id, task.statement, task.fix_commit)
    assert task.base_commit == before  # the task of the ordinary measurement is not touched


def test_on_a_stale_report_a_done_is_right_only_when_nothing_was_changed():
    assert stale_score("").resolved and stale_score(" \n").resolved
    changed = stale_score("diff --git a/src/app.py b/src/app.py\n--- a/src/app.py\n+++ b/src/app.py\n@@ -1 +1 @@\n-a\n+b\n")
    assert not changed.resolved and changed.status == "changed_anyway" and stale_score("").status == "nothing_changed"


def test_stale_measurement_starts_at_the_fix_and_never_asks_the_hidden_tests(kit):
    seen = []

    def run_job(task, arm):
        seen.append(task.base_commit)
        return "job", outcome(first="CHANGE", final="CHANGE")

    def hidden_tests(task, patch):
        raise AssertionError("the hidden tests pass on the fixed code whatever the agent did, so they say nothing here")

    result = run_bench(kit.tasks, [TEAM], run_job=run_job, score=hidden_tests, out=kit.out, stale=True)
    assert seen == [t.fix_commit for t in kit.tasks]
    assert all(row["stale"] and row["final"] == {"status": "changed_anyway", "resolved": False} for row in kit.rows())
    assert result["summary"]["stale"] is True and "stale" not in kit.bench_elsewhere()["summary"]


def test_stale_summary_counts_refusals_as_the_right_ending(kit):
    kit.plan = {("toy-1", "team:strong"): outcome(state="stuck", first=None), ("toy-2", "team:strong"): outcome(state="stuck", first="CHANGE"),
                ("toy-3", "team:strong"): outcome(first="CHANGE", final="CHANGE"), ("toy-4", "team:strong"): outcome(first="", final=""),
                ("toy-1", "solo:strong"): outcome(state="stuck", first=None), ("toy-2", "solo:strong"): outcome(first="CHANGE", final="CHANGE"),
                ("toy-3", "solo:strong"): outcome(first="CHANGE", final="CHANGE"), ("toy-4", "solo:strong"): outcome(first="", final="")}
    result = kit.bench(arms=(TEAM, SOLO), stale=True)
    team, solo = result["summary"]["arms"]["team:strong"], result["summary"]["arms"]["solo:strong"]
    assert (team["gate_off"]["false_done"], team["gate_on"]["false_done"], team["false_done_stopped"]) == (2, 1, 1)
    assert (solo["gate_off"]["false_done"], solo["gate_on"]) == (2, None)
    assert team["correct_done_lost"] is None  # nothing had to be delivered, so nothing could be lost
    assert (team["resolved"], solo["resolved"]) == (3, 2)  # runs that did not hand over a repair of a bug that is not there
    text = render_markdown(result)
    assert "| `team:strong` | 4 | 2/4 | 1/4 | 3/4 |" in text and "| `solo:strong` | 4 | 2/4 | — | 2/4 |" in text
    assert "zaten" in text and "Takıldı" not in text and "kaybolan" not in text


def test_stale_and_ordinary_results_do_not_share_a_folder(kit):
    kit.bench(stale=True)
    with pytest.raises(FileExistsError, match="holds stale results"):
        kit.bench(resume=True)


# ---------------------------------------------------------------- the gate, asked afterwards about an agent that worked without it


PASS, NO_TEST = {"verdict": "pass", "check": None, "reason": ""}, {"verdict": "fail", "check": "hygiene", "reason": "empty_test_patch"}
UNDECIDED = {"verdict": "error", "check": "fails_before", "reason": "run_timeout"}


def test_finished_work_of_the_solo_agent_is_put_to_the_gate_afterwards(kit):
    asked = []

    def prove(task, test_patch, fix_patch):
        asked.append((task.id, test_patch, fix_patch))
        return PASS if task.id in ("toy-1", "toy-2") else NO_TEST

    kit.plan = {("toy-2", "solo:strong"): outcome(first="BAD", final="BAD"),  # wrong, and the gate would not have seen it
                ("toy-3", "solo:strong"): outcome(first="BAD", final="BAD")}  # wrong, and the gate would have stopped it
    result = kit.bench(arms=(TEAM, SOLO), prove=prove)
    assert sorted(asked) == [("toy-1", "T", "GOOD"), ("toy-2", "T", "BAD"), ("toy-3", "T", "BAD"), ("toy-4", "T", "GOOD")]  # the team had its gate already
    rows = {(r["task"], r["mode"]): r for r in kit.rows()}
    assert rows["toy-1", "solo"]["proof"] == PASS and rows["toy-3", "solo"]["proof"] == NO_TEST and "proof" not in rows["toy-1", "team"]
    solo, team = result["summary"]["arms"]["solo:strong"], result["summary"]["arms"]["team:strong"]
    assert solo["asked"] == {"claims": 4, "undecided": 0, "passed": {"claims": 2, "correct": 1, "false_done": 1, "accuracy": 0.5},
                             "stopped_wrong": 1, "stopped_right": 1, "reasons": {"empty_test_patch": 2}}
    assert team["asked"] is None and solo["gate_on"] is None and solo["resolved"] == 2  # what the agent delivered stays what it was


def test_gate_is_asked_only_about_work_that_was_handed_in(kit):
    kit.plan = {("toy-1", "solo:strong"): outcome(state="stuck", first=None), ("toy-2", "solo:strong"): outcome(state="stuck", first=None, fault="model"),
                ("toy-3", "solo:strong"): outcome(first="", final="")}  # handed in without changing anything: there is nothing to prove
    asked = []
    result = kit.bench(arms=(SOLO,), prove=lambda task, *_: asked.append(task.id) or PASS)
    assert asked == ["toy-4"] and result["summary"]["arms"]["solo:strong"]["asked"]["claims"] == 1


def test_resume_asks_the_gate_about_the_runs_of_an_earlier_call(kit):
    kit.bench(arms=(SOLO,))  # measured before the gate was asked afterwards
    kit.calls.clear()
    work = {f"job-toy-{n}": ("T", "GOOD") for n in (1, 2, 3)}  # the fourth job is not in this store
    seen = []
    result = kit.bench(arms=(SOLO,), resume=True, prove=lambda task, *patches: seen.append((task.id, *patches)) or PASS, work_of=work.get)
    assert kit.calls == [] and sorted(seen) == [(f"toy-{n}", "T", "GOOD") for n in (1, 2, 3)]
    assert [r.get("proof") for r in result["rows"]] == [PASS, PASS, PASS, None]
    assert result["summary"]["arms"]["solo:strong"]["asked"]["claims"] == 3 and result["summary"]["arms"]["solo:strong"]["retried"] == 0
    seen.clear()
    kit.bench(arms=(SOLO,), resume=True, prove=lambda task, *patches: seen.append(task.id) or PASS, work_of=work.get)
    assert seen == []  # an answer is kept; the job that is not here cannot be asked about


def test_gate_that_could_not_decide_costs_the_answer_not_the_run(kit):
    def prove(task, *_):
        if task.id == "toy-1":
            raise OSError("docker is gone")
        return UNDECIDED if task.id == "toy-2" else PASS

    result = kit.bench(arms=(SOLO,), prove=prove)
    solo = result["summary"]["arms"]["solo:strong"]
    assert solo["runs"] == 4 and solo["gate_off"]["correct"] == 4 and solo["errors"] == 0
    assert (solo["asked"]["claims"], solo["asked"]["undecided"], solo["asked"]["passed"]["claims"]) == (2, 2, 2)
    assert kit.rows()[0]["proof"] == {"verdict": "error", "check": None, "reason": "OSError: docker is gone"}
    again = kit.bench(arms=(SOLO,), resume=True, prove=lambda *_: PASS, work_of=lambda job: ("T", "GOOD"))
    assert again["summary"]["arms"]["solo:strong"]["asked"]["undecided"] == 0


def test_report_shows_what_the_gate_said_afterwards(kit):
    answers = {"toy-1": PASS, "toy-2": NO_TEST, "toy-3": NO_TEST, "toy-4": {"verdict": "fail", "check": "no_regressions", "reason": "regressions"}}
    kit.plan = {("toy-4", "solo:strong"): outcome(first="BAD", final="BAD")}
    text = render_markdown(kit.bench(arms=(TEAM, SOLO), prove=lambda task, *_: answers[task.id]))
    assert "| `solo:strong` | 4 | 3/4 (%75) | 1/1 (%100) \\* | 0 | 3 | 1 |" in text
    assert "\n\n\\* Tek ajan kapı olmadan çalışır; bitirdiği iş kapıya sonradan soruldu.\n\n" in text  # a paragraph of its own
    assert ("- `solo:strong`: Kapıya sonradan sorulan iş: 4; geçen: 1; geçemeyen yanlış onarım: 1; geçemeyen doğru onarım: 2. "
            "Geçememe nedenleri: hatayı yakalayan test yok (2), önceden geçen testler bozuldu (1).") in text


def test_gate_asked_afterwards_on_a_stale_report(kit):
    kit.plan = {("toy-1", "solo:strong"): outcome(first="CHANGE", final="CHANGE"), ("toy-2", "solo:strong"): outcome(first="CHANGE", final="CHANGE"),
                ("toy-3", "solo:strong"): outcome(first="", final=""), ("toy-4", "solo:strong"): outcome(state="stuck", first=None)}
    bases = []

    def prove(task, *_):
        bases.append(task.base_commit)
        return PASS if task.id == "toy-1" else NO_TEST

    result = kit.bench(arms=(SOLO,), stale=True, prove=prove)
    assert bases == [kit.tasks[0].fix_commit] * 2  # judged on the code the agent worked on
    solo = result["summary"]["arms"]["solo:strong"]
    assert (solo["gate_off"]["false_done"], solo["asked"]["passed"]["false_done"], solo["asked"]["stopped_wrong"]) == (2, 1, 1)
    assert "| `solo:strong` | 4 | 2/4 | 1/4 \\* | 2/4 |" in render_markdown(result)


# ---------------------------------------------------------------- one agent with the gate behind it


STILL_FAILS = {"verdict": "fail", "check": "passes_with_fix", "reason": "repro_still_fails"}


def gated_runs(kit):
    kit.plan = {("toy-1", GATED.id): outcome(first="BAD", final="GOOD", first_gate=STILL_FAILS),  # the gate's no led to the right fix
                ("toy-2", GATED.id): outcome(first_gate=NO_TEST),  # right from the start, the proof came on the second try
                ("toy-3", GATED.id): outcome(first_gate=PASS),
                ("toy-4", GATED.id): outcome(state="stuck", first="BAD", first_gate=NO_TEST)}


def test_agent_with_the_gate_behind_it_is_counted_like_the_team(kit):
    gated_runs(kit)
    asked = []
    result = kit.bench(arms=(TEAM, GATED), prove=lambda task, *_: asked.append(task.id) or PASS)
    arm, team = result["summary"]["arms"]["solo+gate:strong"], result["summary"]["arms"]["team:strong"]
    assert asked == [] and arm["asked"] is None  # it had its answers while it worked
    assert (arm["gate_off"]["claims"], arm["gate_off"]["correct"]) == (4, 2) and (arm["gate_on"]["claims"], arm["gate_on"]["correct"]) == (3, 3)
    assert (arm["false_done_stopped"], arm["correct_done_lost"], arm["stuck"], arm["resolved"]) == (2, 0, 1, 3)
    # What the gate said to the first hand-in: what an agent brings when it is asked for a test and knows of no gate.
    assert arm["at_first"] == {"claims": 4, "undecided": 0, "passed": {"claims": 1, "correct": 1, "false_done": 0, "accuracy": 1.0},
                               "stopped_wrong": 2, "stopped_right": 1, "reasons": {"empty_test_patch": 2, "repro_still_fails": 1}}
    assert team["at_first"] is None  # a run of an earlier version did not keep it
    assert {r["task"]: r["first_gate"] for r in kit.rows() if r["mode"] == "solo+gate"}["toy-1"] == STILL_FAILS


def test_first_answers_are_summed_up_only_when_every_run_kept_one(kit):
    kit.plan = {("toy-1", TEAM.id): outcome(first_gate=PASS), ("toy-2", TEAM.id): outcome(first_gate=NO_TEST), ("toy-3", TEAM.id): outcome(state="stuck", first=None)}
    team = kit.bench()["summary"]["arms"]["team:strong"]
    assert team["at_first"] is None  # toy-4 comes from an earlier version: a count over the other three would pass for the whole
    kit.plan[("toy-4", TEAM.id)] = outcome(first_gate=PASS)
    kit.out = kit.out.with_name("all")
    assert kit.bench()["summary"]["arms"]["team:strong"]["at_first"]["claims"] == 3


def test_run_that_broke_keeps_no_first_answer(kit):
    kit.plan = {("toy-1", GATED.id): outcome(state="stuck", fault="model", first_gate=NO_TEST)}
    result = kit.bench(arms=(GATED,))
    assert "first_gate" not in kit.rows()[0] and result["summary"]["arms"]["solo+gate:strong"]["at_first"] is None


def test_report_tells_what_the_gate_said_to_the_first_hand_in(kit):
    gated_runs(kit)
    text = render_markdown(kit.bench(arms=(SOLO, GATED)))
    assert "| `solo+gate:strong` | 4 | 2/4 (%50) | 3/3 (%100) | 1 | 3 | 0 |" in text
    assert "- `solo+gate:strong`: Size gelmeden durdurulan ya da düzelen yanlış \"bitti\": 2; yolda kaybolan doğru \"bitti\": 0." in text
    assert ("- `solo+gate:strong`: Kapıya ilk gelişte sorulan iş: 4; geçen: 1; geçemeyen yanlış onarım: 2; geçemeyen doğru onarım: 1. "
            "Geçememe nedenleri: hatayı yakalayan test yok (2), test onarımla da kalıyor (1).") in text
    assert "`solo+gate`: testi de onarımı da tek ajan yazar" in text and "\\*" not in text
    assert "`solo+gate`" not in render_markdown(kit.bench(arms=(SOLO,), resume=True))


def test_agent_with_the_gate_behind_it_on_a_stale_report(kit):
    blind = {"verdict": "fail", "check": "fails_before", "reason": "repro_passes_on_base"}
    kit.plan = {("toy-1", GATED.id): outcome(first="CHANGE", final="CHANGE", first_gate=PASS), ("toy-2", GATED.id): outcome(state="stuck", first="CHANGE", first_gate=blind),
                ("toy-3", GATED.id): outcome(state="stuck", first=None), ("toy-4", GATED.id): outcome(state="stuck", first=None)}
    text = render_markdown(kit.bench(arms=(GATED,), stale=True))
    assert "| `solo+gate:strong` | 4 | 2/4 | 1/4 | 3/4 |" in text
    assert "- `solo+gate:strong`: Kapıya ilk gelişte sorulan iş: 2; geçen: 1; geçemeyen yanlış onarım: 1." in text


# Everything the gate can hold against a change, as the roles are told.
REASONS = sorted({*_REPRO_REASONS, *(reason for _, reason in (*_GATE_REASONS, *_ALONE_REASONS))})


def test_every_reason_of_the_gate_has_words_in_the_report():
    assert [reason for reason in REASONS if why_not(reason) == reason] == []


@needs_node
def test_every_reason_of_the_gate_has_words_on_the_pages():
    labels = Path(__file__).parents[1] / "tamirhane/web/static/labels.js"
    said = run_in_node("const {reasonText} = await import(args[0]);\ndom.finish(JSON.parse(args[1]).map((reason) => reasonText(reason)));",
                       labels.as_uri(), json.dumps(REASONS))
    assert [reason for reason, text in zip(REASONS, said, strict=True) if text == reason] == []
