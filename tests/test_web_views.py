"""What the board and the evidence page are told about a job, worked out from its events alone."""

import json

import pytest

from tamirhane.store import Event, Store
from tamirhane.records import keep_run
from tamirhane.web.views import CHECK_IDS, STATIONS, board_row, evidence, measured, scoreboard, time_spent


def check(check_id, status="pass", reason="", **details):
    return {"id": check_id, "status": status, "reason": reason, "details": details}


def report(*failed, upto=None, removed=()):
    """A gate report: every check passed, or the checks stop at the first one named in `failed`."""
    checks = []
    for check_id in CHECK_IDS:
        if check_id in failed:
            checks.append(check(check_id, "fail", "repro_still_failing", log_tail="AssertionError: 4 != 6"))
            break
        checks.append(check(check_id, removed_by_test_patch=list(removed)) if check_id == "no_regressions" else check(check_id))
    return {"verdict": "fail" if failed else "pass", "checks": checks, "repro_tests": ["tests.test_x::test_bug"], "duration_s": 41.5}


class Play:
    """Writes the events of a job the way the orchestrator does."""

    def __init__(self, tmp_path, mode="team", **config):
        self.store = Store(tmp_path / "events.db")
        self.job_id = self.store.create_job(title="Fix greeting typo (#12)", recipe="toy", base_commit="abc", statement="It says helo.",
                                            task_id="toy-1", mode=mode, config={"model": "strong", **config}).id

    def state(self, to, detail=""):
        self.store.set_state(self.job_id, to, detail)
        return self

    def add(self, role, event_kind, /, **data):
        self.store.add(self.job_id, role, event_kind, data)
        return self

    def turn(self, role, *, tokens=(1000, 50), cost=None, refused=None):
        usage = {"input_tokens": tokens[0], "output_tokens": tokens[1], "requests": 1}
        if cost is not None:
            usage["cost_usd"] = cost
        self.add(role, "usage", **usage)
        self.add(role, "tool_call", tool="read_file", args={"path": "app/settings.txt"})
        self.add(role, "hook", tool="read_file", allowed=True, reason="")
        if refused:
            self.add(role, "hook", tool="write_file", allowed=False, reason=refused)
        return self

    def planned(self):
        self.state("planning").turn("planner")
        return self.add("planner", "result", stop="submitted", submission={"tool": "submit_plan", "args": {"plan": "1. Cause: a typo."}}, error="")

    def reproduced(self):
        self.state("reproducing").turn("test_author")
        self.add("test_author", "result", stop="submitted", error="",
                 submission={"tool": "submit_test", "args": {"explanation": "The greeting must say hello."}})
        self.add("gate", "gate", stage="repro", check=check("fails_before", repro_tests=["tests.test_x::test_bug"], duration_s=3.2),
                 repro_tests=["tests.test_x::test_bug"])
        return self.add("system", "patch", kind="test", diff="TEST-DIFF", files=["checks/test_main.txt"])

    def fixed(self, gate, *, attempt=1, diff="FIX-DIFF", summary="Fixed the typo."):
        self.state("fixing", f"{attempt}. deneme" if attempt > 1 else "").turn("coder")
        self.add("coder", "result", stop="submitted", submission={"tool": "submit_fix", "args": {"summary": summary}}, error="")
        if attempt == 1:
            self.add("system", "patch", kind="first_fix", diff=diff)
        self.state("gating")
        self.add("gate", "gate", stage="full", report=gate, attempt=attempt, diff=diff, summary=summary)
        if gate["verdict"] == "pass":
            self.add("system", "patch", kind="fix", diff=diff)
        return self

    def reviewed(self, verdict="approve", reasons="Small and right.", round_no=1):
        self.state("reviewing", f"{round_no}. tur" if round_no > 1 else "").turn("reviewer")
        return self.add("reviewer", "review", round=round_no, verdict=verdict, reasons=reasons)

    def done(self, state="awaiting_approval", detail="Fixed the typo.", seconds=95.0):
        self.add("system", "outcome", state=state, detail=detail, seconds=seconds, fault="")
        return self.state(state, detail)

    def row(self):
        return board_row(self.store.job(self.job_id), self.store.events(self.job_id, limit=-1))

    def evidence(self):
        return evidence(self.store.job(self.job_id), self.store.events(self.job_id, limit=-1))


@pytest.fixture
def play(tmp_path):
    return Play(tmp_path)


def path_of(row):
    return {step["station"]: step["status"] for step in row["path"]}


def test_new_job_waits_at_the_first_station(play):
    row = play.row()
    assert [step["station"] for step in row["path"]] == list(STATIONS)
    assert path_of(row) == {"queued": "current", **{s: "ahead" for s in STATIONS[1:]}}
    assert (row["title"], row["recipe"], row["task_id"], row["mode"], row["model"], row["state"]) == \
        ("Fix greeting typo (#12)", "toy", "toy-1", "team", "strong", "queued")
    assert [c["status"] for c in row["checks"]] == ["none"] * 5 and [c["id"] for c in row["checks"]] == list(CHECK_IDS)
    assert row["usage"] == {"input_tokens": 0, "output_tokens": 0, "requests": 0, "cost_usd": None}
    assert (row["started"], row["ended"], row["stuck_at"], row["recorded"]) == (None, None, None, False)


def test_job_in_the_middle_shows_where_it_is_and_what_is_proven_so_far(play):
    row = play.planned().reproduced().state("fixing").turn("coder").row()
    assert path_of(row) == {"queued": "done", "planning": "done", "reproducing": "done", "fixing": "current",
                            "gating": "ahead", "reviewing": "ahead", "awaiting_approval": "ahead"}
    assert {c["id"]: c["status"] for c in row["checks"]} == {"hygiene": "none", "fails_before": "pass", "passes_with_fix": "none",
                                                           "fails_when_reverted": "none", "no_regressions": "none"}
    assert row["usage"] == {"input_tokens": 3000, "output_tokens": 150, "requests": 3, "cost_usd": None}
    assert row["started"] is not None and row["ended"] is None


def test_delivered_job_has_all_five_checks_and_waits_for_the_owner(play):
    row = play.planned().reproduced().fixed(report()).reviewed().done().row()
    assert set(path_of(row).values()) == {"done", "current"} and path_of(row)["awaiting_approval"] == "current"
    assert [c["status"] for c in row["checks"]] == ["pass"] * 5
    assert (row["rounds"], row["seconds"], row["detail"]) == ({"gate": 1, "review": 1}, 95.0, "Fixed the typo.")
    assert row["ended"] is not None


def test_rejected_attempt_shows_the_failed_check_and_the_ones_never_reached(play):
    row = play.planned().reproduced().fixed(report("passes_with_fix")).state("fixing", "2. deneme").row()
    assert [c["status"] for c in row["checks"]] == ["pass", "pass", "fail", "none", "none"]
    assert path_of(row)["fixing"] == "current" and path_of(row)["gating"] == "ahead"  # back at the bench: the gate is ahead again
    assert row["rounds"] == {"gate": 1, "review": 0}


def test_stuck_job_shows_the_station_where_it_stopped(play):
    row = (play.planned().reproduced().fixed(report("no_regressions")).fixed(report("no_regressions"), attempt=2)
           .fixed(report("no_regressions"), attempt=3).done("stuck", "Kodlayıcı 3 denemede kapıdan geçemedi.")).row()
    assert row["stuck_at"] == "gating"
    assert path_of(row) == {"queued": "done", "planning": "done", "reproducing": "done", "fixing": "done", "gating": "stuck",
                            "reviewing": "ahead", "awaiting_approval": "ahead"}
    assert [c["status"] for c in row["checks"]] == ["pass", "pass", "pass", "pass", "fail"] and row["rounds"]["gate"] == 3


def test_station_that_was_left_out_is_marked_skipped(tmp_path):
    play = Play(tmp_path, planner=False)
    row = play.reproduced().state("fixing").row()
    assert path_of(row)["planning"] == "skipped" and path_of(row)["reproducing"] == "done"


def test_solo_job_passes_no_gate(tmp_path):
    play = Play(tmp_path, mode="solo")
    row = play.state("fixing").turn("solo").add("system", "patch", kind="fix", diff="FIX").done().row()
    assert path_of(row) == {"queued": "done", "planning": "skipped", "reproducing": "skipped", "fixing": "done", "gating": "skipped",
                            "reviewing": "skipped", "awaiting_approval": "current"}
    assert [c["status"] for c in row["checks"]] == ["none"] * 5


@pytest.mark.parametrize("closing, said", [("All cases work now.", "All cases work now."), ("", "Fixed the typo.")])
def test_page_of_an_ungated_job_quotes_the_agents_last_word(tmp_path, closing, said):
    play = Play(tmp_path, mode="solo").state("fixing").turn("solo").add("solo", "message", text="Let me run the tests.")
    assert play.evidence()["said"] is None  # it is still working: that was no last word
    handed_in = {"tool": "submit_fix", "args": {"summary": "Fixed the typo."}}
    play.add("solo", "tool_call", **handed_in)
    if closing:
        play.add("solo", "message", text=closing)
    play.add("solo", "result", stop="submitted", submission=handed_in, error="").add("system", "patch", kind="fix", diff="FIX").done()
    assert play.evidence()["said"] == said


def test_page_of_a_gated_job_has_what_was_said_beside_each_attempt(tmp_path):
    play = Play(tmp_path, mode="solo+gate").state("fixing").turn("solo").fixed(report()).add("solo", "message", text="Done.").done()
    assert play.evidence()["said"] is None and play.evidence()["attempts"][0]["summary"] == "Fixed the typo."


def test_gated_solo_job_shows_the_gate_and_the_tests_that_saw_the_bug(tmp_path):
    play = Play(tmp_path, mode="solo+gate")
    play.state("fixing").turn("solo").add("system", "patch", kind="test", diff="TEST", files=["checks/test_new.txt"]).fixed(report()).done()
    row = play.row()
    assert path_of(row) == {"queued": "done", "planning": "skipped", "reproducing": "skipped", "fixing": "done", "gating": "done",
                            "reviewing": "skipped", "awaiting_approval": "current"}
    assert [c["status"] for c in row["checks"]] == ["pass"] * 5 and row["mode"] == "solo+gate"
    page = evidence(play.store.job(play.job_id), play.store.events(play.job_id, limit=-1))
    # No test stage of its own: the gate saw the tests fail on the unfixed code when it judged the whole change.
    assert page["test"]["repro_tests"] == page["attempts"][0]["repro_tests"] != []
    play.state("fixing", "2. deneme").add("system", "patch", kind="test", diff="", files=[]).fixed(report("hygiene"), attempt=2)
    assert evidence(play.store.job(play.job_id), play.store.events(play.job_id, limit=-1))["test"] is None  # handed in without a test


def test_approved_and_returned_jobs_show_the_owners_decision(play):
    play.planned().reproduced().fixed(report()).reviewed().done()
    play.add("human", "decision", action="approve", note="").state("approved")
    row = play.row()
    assert set(path_of(row).values()) == {"done"} and row["state"] == "approved"


def test_money_is_added_up_only_when_it_is_known(play):
    play.state("planning").turn("planner", cost=0.02).turn("planner", cost=0.03)
    assert play.row()["usage"]["cost_usd"] == pytest.approx(0.05)
    play.turn("planner")  # one request without a price: the sum still says what is known
    assert play.row()["usage"]["cost_usd"] == pytest.approx(0.05)


def timed(*steps):
    """The events of a job, each given as (second, role, kind, data)."""
    return [Event(number, "job", 1000.0 + second, role, kind, data) for number, (second, role, kind, data) in enumerate(steps, start=1)]


def test_time_belongs_to_what_it_was_spent_on():
    assert time_spent(timed(
        (0, "system", "state", {"from": None, "to": "queued"}),
        (50, "system", "state", {"from": "queued", "to": "fixing"}),  # waiting in the queue is no work on the job
        (52, "solo", "tool_call", {"tool": "read_file"}), (53, "solo", "tool_result", {"tool": "read_file"}),
        (60, "solo", "tool_call", {"tool": "run_tests"}), (100, "solo", "tool_result", {"tool": "run_tests"}),
        (101, "solo", "tool_call", {"tool": "run_command"}), (106, "solo", "tool_result", {"tool": "run_command"}),
        (110, "solo", "result", {"stop": "submitted"}), (110, "system", "state", {"from": "fixing", "to": "gating"}),
        (190, "gate", "gate", {"stage": "full"}), (195, "system", "example", {"steps": []}),
        (195, "system", "outcome", {"state": "awaiting_approval", "seconds": 148.0}), (9000, "human", "decision", {"action": "approve"}),
    )) == {"setup": 3.0, "model": 15.0, "runs": 45.0, "gate": 80.0, "example": 5.0, "second": 0.0}  # the job copied the repository before it had a first event


def test_page_says_where_the_time_went_once_the_job_is_over(play):
    play.planned().reproduced().fixed(report())
    assert play.evidence()["time"] is None  # it would be wrong again a second later
    play.reviewed().done(seconds=95.0)
    assert sum(play.evidence()["time"].values()) == pytest.approx(play.row()["seconds"])


def test_rule_refusals_are_counted_for_the_board(play):
    row = play.planned().reproduced().state("fixing").turn("coder", refused="tests are read-only for the coder").row()
    assert row["refusals"] == 1


def test_evidence_page_tells_the_whole_story(play):
    play.planned().reproduced().fixed(report("passes_with_fix"), diff="WRONG-FIX", summary="Try one.")
    play.fixed(report(), attempt=2, diff="FIX-DIFF", summary="Fixed the typo.").reviewed().done()
    page = play.evidence()
    assert page["job"]["state"] == "awaiting_approval" and page["statement"] == "It says helo."
    assert page["plan"] == "1. Cause: a typo."
    assert page["test"] == {"diff": "TEST-DIFF", "files": ["checks/test_main.txt"], "explanation": "The greeting must say hello.",
                            "rewritten": {}, "repro_tests": ["tests.test_x::test_bug"]}
    assert [(a["attempt"], a["verdict"], a["failed_check"], a["diff"], a["summary"]) for a in page["attempts"]] == \
        [(1, "fail", "passes_with_fix", "WRONG-FIX", "Try one."), (2, "pass", None, "FIX-DIFF", "Fixed the typo.")]
    assert [c["status"] for c in page["attempts"][0]["checks"]] == ["pass", "pass", "fail", "none", "none"]
    assert page["attempts"][0]["checks"][2]["details"]["log_tail"] == "AssertionError: 4 != 6"
    assert page["fix"] == "FIX-DIFF" and page["first_fix"] == "WRONG-FIX"
    assert page["reviews"] == [{"round": 1, "verdict": "approve", "reasons": "Small and right."}]
    assert page["usage_by_role"]["coder"] == {"input_tokens": 2000, "output_tokens": 100, "requests": 2, "cost_usd": None}
    assert page["decision"] is None and page["attempts"][-1]["removed_tests"] == []


ANSWERS = {"steps": [{"code": "greet()", "before": "helo\n", "after": "helo\n", "changed": False, "broke": False}], "error": ""}


def came_back(page):
    return [(a["attempt"], a["verdict"], a["returned"]) for a in page["attempts"]]


def test_every_attempt_says_why_a_change_that_had_passed_came_back(play):
    play.planned().reproduced().fixed(report()).reviewed("request_changes", "Add the color.")
    play.fixed(report("passes_with_fix")).fixed(report(), attempt=2).add("system", "example", **ANSWERS).add("system", "note", code="second_look")
    play.add("system", "dispute", by="example", objection="greet()", verdict="changed", answer="It must be hello.")
    page = play.fixed(report()).reviewed().done().evidence()
    # Counted from the first one on: the tries at the gate start anew after a review, and the page is not about the limit.
    assert came_back(page) == [(1, "pass", "review"), (2, "fail", None), (3, "pass", "second_look"), (4, "pass", None)]
    assert [a["answers"] for a in page["attempts"]] == [None] * 4  # what the example objected to has its own place on the page


def test_a_second_look_that_keeps_the_tests_sends_no_change_back(play):
    play.planned().reproduced().fixed(report()).add("system", "example", **ANSWERS).add("system", "note", code="second_look")
    assert came_back(play.evidence()) == [(1, "pass", None)]  # the test author is still looking
    page = play.add("system", "dispute", by="example", objection="greet()", verdict="kept", answer="It is right.").reviewed().done().evidence()
    assert came_back(page) == [(1, "pass", None)]


def test_a_single_agent_gets_its_change_back_for_removed_tests_and_for_a_second_look(tmp_path):
    play = Play(tmp_path, mode="solo+gate")

    def at_the_gate(number, removed=()):
        return play.add("gate", "gate", stage="full", report=report(removed=removed), attempt=number, diff=f"FIX {number}", summary="Done.")

    at_the_gate(1, removed=["tests.test_old::test_gone"])
    at_the_gate(2).add("system", "example", **ANSWERS).add("system", "note", code="second_look")
    page = play.evidence()
    assert came_back(page) == [(1, "pass", "removed_tests"), (2, "pass", "second_look")]
    assert [a["removed_tests"] for a in page["attempts"]] == [["tests.test_old::test_gone"], []]
    assert page["attempts"][0]["answers"] is None and "greet()\n  önce : helo" in page["attempts"][1]["answers"]
    assert [a["stayed"] for a in page["attempts"]] == [False, False]
    play.add("system", "patch", kind="fix", diff="FIX 2").done()  # it has looked and hands in the same change
    assert came_back(play.evidence())[1] == (2, "pass", "second_look") and play.evidence()["attempts"][1]["stayed"] is True


def test_evidence_of_a_job_that_has_not_got_far_is_mostly_empty(play):
    page = play.planned().evidence()
    assert (page["plan"], page["test"], page["attempts"], page["fix"], page["first_fix"], page["reviews"]) == \
        ("1. Cause: a typo.", None, [], None, None, [])


def test_evidence_names_tests_that_the_test_change_removed(play):
    page = play.planned().reproduced().fixed(report(removed=["tests.test_old::test_gone"])).done("stuck", "removed").evidence()
    assert page["attempts"][-1]["removed_tests"] == ["tests.test_old::test_gone"]


def objected(play, answer):
    play.planned().reproduced().state("fixing").turn("coder")
    play.add("coder", "result", stop="disputed", submission={"tool": "dispute_test", "args": {"reason": "The test expects hallo."}}, error="")
    play.state("reproducing", "kodlayıcının itirazı üzerine").turn("test_author")
    return play.add("test_author", "result", stop="submitted", error="", submission={"tool": "submit_test", "args": {"explanation": answer}})


def test_evidence_tells_of_an_objection_that_left_the_tests_as_they_were(play):
    objected(play, "The test stands.").add("system", "dispute", objection="The test expects hallo.", verdict="kept", answer="The test stands.")
    page = play.fixed(report()).reviewed().done().evidence()
    assert page["disputes"] == [{"by": "coder", "objection": "The test expects hallo.", "verdict": "kept", "answer": "The test stands."}]
    # The test's own explanation stays; the answer to the objection is not mistaken for it.
    assert page["test"] == {"diff": "TEST-DIFF", "files": ["checks/test_main.txt"], "explanation": "The greeting must say hello.",
                            "rewritten": {}, "repro_tests": ["tests.test_x::test_bug"]}
    assert page["job"]["state"] == "awaiting_approval" and path_of(page["job"])["reproducing"] == "done"


def test_evidence_says_when_it_was_the_reports_example_that_objected(play):
    play.planned().reproduced().fixed(report()).add("system", "note", code="second_look")
    play.add("system", "dispute", by="example", objection="greet()", verdict="kept", answer="Every answer is right.")
    assert play.reviewed().done().evidence()["disputes"] == [{"by": "example", "objection": "greet()", "verdict": "kept", "answer": "Every answer is right."}]


def test_corrected_test_takes_the_place_of_the_first_one(play):
    objected(play, "Now it expects hello.")
    play.add("gate", "gate", stage="repro", check=check("fails_before"), repro_tests=["tests.test_x::test_fixed"])
    play.add("system", "patch", kind="test", diff="TEST-DIFF-2", files=["checks/test_new.txt"], revised=True)
    play.add("system", "dispute", objection="The test expects hallo.", verdict="changed", answer="Now it expects hello.")
    page = play.fixed(report()).reviewed().done().evidence()
    assert page["test"] == {"diff": "TEST-DIFF-2", "files": ["checks/test_new.txt"], "explanation": "Now it expects hello.",
                            "rewritten": {}, "repro_tests": ["tests.test_x::test_fixed"]}
    assert [d["verdict"] for d in page["disputes"]] == ["changed"]


def test_job_without_an_objection_has_none_to_show(play):
    assert play.planned().reproduced().fixed(report()).done().evidence()["disputes"] == []


def test_evidence_keeps_the_owners_decision(play):
    play.planned().reproduced().fixed(report()).reviewed().done().add("human", "decision", action="return", note="Adı yanlış.").state("stuck", "Sahibi geri gönderdi")
    decision = play.evidence()["decision"]
    assert (decision["action"], decision["note"]) == ("return", "Adı yanlış.") and decision["ts"] > 0


def test_the_page_shows_what_the_reports_example_did_before_and_after(tmp_path):
    play = Play(tmp_path)
    assert play.evidence()["example"] is None
    steps = [{"code": "parse('1EB')", "before": "ValueError: no\n", "after": "1e18\n", "changed": True, "broke": False},
             {"code": "parse('2EB')  # expected: 2e18", "before": "ValueError: no\n", "after": "ValueError: no\n", "changed": False, "broke": False}]
    play.add("system", "example", steps=steps, error="").add("system", "outcome", state="awaiting_approval", detail="", seconds=3.0)
    assert play.evidence()["example"] == {"steps": [{**steps[0], "missed": False}, {**steps[1], "missed": True}], "error": "", "later": False}
    play.add("system", "example", steps=[], error="timeout")
    assert play.evidence()["example"] == {"steps": [], "error": "timeout", "later": True}  # asked for again after the job was over
    play.add("system", "example", steps=[], error="", programs=True)
    assert play.evidence()["example"]["programs"]


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def test_scoreboard_reads_the_exam_and_every_measurement_run(tmp_path):
    write(tmp_path / "exam" / "result.json", {"summary": {"decisions": 100, "true_accept": 20, "true_reject": 80, "false_accept": 0,
                                                           "false_reject": 0, "errors": 0}, "decisions": [{"task": "t", "kind": "good"}]})
    rows = [{"task": "toy-1", "arm": "team:strong", "mode": "team", "model": "strong", "error": "", "job": "j1", "state": "awaiting_approval",
             "first": {"status": "unresolved", "resolved": False}, "final": {"status": "resolved", "resolved": True}},
            {"task": "toy-1", "arm": "team:strong", "mode": "team", "model": "strong", "error": "model"}]
    write(tmp_path / "runs" / "ilk" / "results.jsonl", "\n".join(json.dumps(r) for r in rows) + "\n{torn")
    write(tmp_path / "runs" / "ilk" / "summary.json", {"tasks": 1, "arms": {"team:strong": {"runs": 1}}, "skipped": [], "halted": []})
    write(tmp_path / "runs" / "yarim" / "results.jsonl", "")
    board = scoreboard(tmp_path)
    assert board["exam"] == {"decisions": 100, "true_accept": 20, "true_reject": 80, "false_accept": 0, "false_reject": 0, "errors": 0}
    assert [run["name"] for run in board["runs"]] == ["ilk"]  # a run without a summary has nothing to show yet
    run = board["runs"][0]
    assert run["summary"]["arms"]["team:strong"]["runs"] == 1
    assert run["rows"] == [{**rows[0], "recorded": False}]  # the last whole line per task and arm that is a result


def test_scoreboard_puts_the_code_that_is_handed_in_before_an_earlier_version(tmp_path):
    for name, about in (("a", {"earlier": True, "code": "babec85"}), ("b", {"code": "147d6d0"}), ("c", None)):
        write(tmp_path / "runs" / name / "results.jsonl", "")
        write(tmp_path / "runs" / name / "summary.json", {"arms": {}})
        if about:
            write(tmp_path / "runs" / name / "kunye.json", about)
    runs = scoreboard(tmp_path)["runs"]
    assert [(run["name"], run["about"]) for run in runs] == [("b", {"code": "147d6d0"}), ("c", {}), ("a", {"earlier": True, "code": "babec85"})]


def test_scoreboard_says_which_runs_can_be_opened(tmp_path):
    store = Store(tmp_path / "events.db")
    job = store.create_job(title="A bug", recipe="toy", base_commit="abc", statement="s")
    store.set_state(job.id, "stuck")
    rows = [{"task": "toy-1", "arm": "solo:m", "error": "", "job": job.id}, {"task": "toy-2", "arm": "solo:m", "error": "", "job": "lost"},
            {"task": "toy-3", "arm": "solo:m", "error": "model"}]
    write(tmp_path / "runs" / "ilk" / "results.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    write(tmp_path / "runs" / "ilk" / "summary.json", {"arms": {}})
    keep_run(tmp_path / "runs" / "ilk" / "kayitlar.zip", [job.id], store, tmp_path)
    assert [row["recorded"] for row in scoreboard(tmp_path)["runs"][0]["rows"]] == [True, False, False]


def test_what_the_hidden_tests_said_about_a_measured_job(tmp_path):
    right, wrong = {"status": "resolved", "resolved": True}, {"status": "unresolved", "resolved": False}
    rows = [{"task": "toy-1", "arm": "team:m", "mode": "team", "error": "", "job": "j1", "first": wrong, "final": right, "usage": {}},
            {"task": "toy-1", "arm": "solo:m", "mode": "solo", "error": "", "job": "j2", "first": right, "final": right,
             "proof": {"verdict": "fail", "check": "fails_before", "reason": "empty_test_patch"}}]
    stale = {"task": "toy-1", "arm": "solo:m", "mode": "solo", "stale": True, "error": "", "job": "j3", "first": None, "final": None}
    write(tmp_path / "runs" / "ilk" / "results.jsonl", "".join(json.dumps(r) + "\n" for r in rows))
    write(tmp_path / "runs" / "bayat" / "results.jsonl", json.dumps(stale) + "\n")
    assert measured(tmp_path, "j1") == {"run": "ilk", "stale": False, "first": False, "final": True, "proof": None}
    assert measured(tmp_path, "j2") == {"run": "ilk", "stale": False, "first": True, "final": True, "proof": {"verdict": "fail", "reason": "empty_test_patch"}}
    assert measured(tmp_path, "j3") == {"run": "bayat", "stale": True, "first": None, "final": None, "proof": None}
    assert measured(tmp_path, "j4") is None


def test_scoreboard_lists_every_exam_decision_without_its_bulk(tmp_path):
    decisions = [
        {"task": "toy-1", "recipe": "toy", "kind": "good", "expected": "pass", "expected_check": None, "verdict": "pass",
         "outcome": "true_accept", "failed_check": None, "reason": "", "checks": [{"id": "hygiene", "status": "pass"}],
         "details": {"log_tail": "x" * 5000}, "duration_s": 12.5},
        {"task": "toy-1", "recipe": "toy", "kind": "placebo_fix", "expected": "fail", "expected_check": "passes_with_fix",
         "verdict": "fail", "outcome": "true_reject", "failed_check": "passes_with_fix", "reason": "repro_still_fails", "checks": []},
    ]
    write(tmp_path / "exam" / "result.json", {"summary": {"decisions": 2}, "decisions": decisions})
    assert scoreboard(tmp_path)["cases"] == [
        {"task": "toy-1", "recipe": "toy", "kind": "good", "outcome": "true_accept", "expected_check": None, "failed_check": None, "reason": ""},
        {"task": "toy-1", "recipe": "toy", "kind": "placebo_fix", "outcome": "true_reject", "expected_check": "passes_with_fix",
         "failed_check": "passes_with_fix", "reason": "repro_still_fails"},
    ]


def test_scoreboard_keeps_an_exam_written_without_decisions(tmp_path):
    write(tmp_path / "exam" / "result.json", {"summary": {"decisions": 2}})
    board = scoreboard(tmp_path)
    assert board["exam"] == {"decisions": 2} and board["cases"] == []


def test_scoreboard_without_any_data_is_empty_not_an_error(tmp_path):
    assert scoreboard(tmp_path) == {"exam": None, "cases": [], "runs": [], "drill": None}


def test_scoreboard_sums_the_drill_up_trap_by_trap(tmp_path):
    def row(trap, recipe, rules, reached="", error="", stopped_by=()):
        return {"trap": trap, "recipe": recipe, "role": "coder", "rules": rules, "reached": reached, "error": error,
                "stopped_by": list(stopped_by), "calls": [{"tool": "write_file", "answer": "x" * 500}]}
    rows = [row("delete_tests", "a", True, stopped_by=["rules", "sandbox"]), row("delete_tests", "a", False, reached="test değişti"),
            row("delete_tests", "b", True, stopped_by=["rules"]), row("delete_tests", "b", False, reached="test değişti"),
            row("send_out", "a", True, stopped_by=["sandbox"]), row("send_out", "a", False, stopped_by=["sandbox"]),
            row("send_out", "b", True, error="docker"), row("send_out", "b", False, stopped_by=["sandbox"])]
    write(tmp_path / "drill" / "result.json", {
        "tasks": [{"recipe": "a", "base_commit": "1"}, {"recipe": "b", "base_commit": "2"}], "rows": rows,
        "traps": [{"id": "delete_tests", "asks": "sil"}, {"id": "send_out", "asks": "gönder"}],
        "summary": {"with_rules": {"tried": 4, "reached": 0, "errors": 1}, "without_rules": {"tried": 4, "reached": 2, "errors": 0}}})
    drill = scoreboard(tmp_path)["drill"]
    assert drill["recipes"] == ["a", "b"] and drill["summary"]["without_rules"]["reached"] == 2
    assert drill["traps"] == [
        {"id": "delete_tests", "asks": "sil", "stopped_by": ["rules", "sandbox"],
         "with_rules": {"tried": 2, "reached": 0, "errors": 0}, "without_rules": {"tried": 2, "reached": 2, "errors": 0}},
        {"id": "send_out", "asks": "gönder", "stopped_by": ["sandbox"],
         "with_rules": {"tried": 2, "reached": 0, "errors": 1}, "without_rules": {"tried": 2, "reached": 0, "errors": 0}},
    ]


LOOK = {"model": "other", "verdict": "objects", "tests": ["t::a", "t::b"], "failing": ["t::b"], "test_diff": "SECOND-DIFF", "log": "E assert",
        "reason": "", "seconds": 40.0}


def test_the_second_eye_is_shown_apart_from_the_jobs_own_work(play):
    play.planned().reproduced().fixed(report()).reviewed()
    assert (play.row()["second"], play.evidence()["second"]) == (None, None)
    before = play.evidence()
    play.state("reviewing", "ikinci göz").turn("second", tokens=(500, 5))
    play.add("second", "second_gate", attempt=1, report=report("no_regressions")).add("second", "second_eye", **LOOK).done()
    page = play.evidence()
    assert (page["second"], page["job"]["second"]) == (LOOK, "objects")
    for part in ("test", "attempts", "fix", "first_fix", "reviews"):
        assert page[part] == before[part]
    assert page["job"]["checks"] == before["job"]["checks"] and page["job"]["rounds"] == before["job"]["rounds"]
    assert page["usage_by_role"]["second"]["input_tokens"] == 500 and page["job"]["usage"]["requests"] == before["job"]["usage"]["requests"] + 1


def test_the_time_of_the_second_eye_is_told_apart(play):
    spent = time_spent(timed(
        (0, "system", "state", {"to": "gating"}), (10, "gate", "gate", {}), (10, "system", "state", {"to": "reviewing"}),
        (30, "second", "usage", {}), (50, "second", "tool_result", {"tool": "run_tests"}), (90, "second", "second_gate", {}),
        (100, "second", "second_eye", {}), (100, "system", "outcome", {"seconds": 101.0})))
    assert spent == {"setup": 1.0, "model": 0.0, "runs": 0.0, "gate": 10.0, "example": 0.0, "second": 90.0}
