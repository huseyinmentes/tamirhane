"""What the pages are told about a job, worked out from the job row and its events alone.

Nothing here runs anything or keeps state: the same events always give the same
view, which is also what makes a recorded job replayable.
"""

from __future__ import annotations

import json
import math
from collections.abc import Sequence
from pathlib import Path

from tamirhane.bench import last_rows
from tamirhane.drill import summarize
from tamirhane.example import in_words, missed
from tamirhane.patches import rewritten
from tamirhane.records import ARCHIVE, packed
from tamirhane.store import Event, Job

# The stations a job passes, in order. "stuck" and "approved" are not stations: a job gets stuck AT one, and is approved after the last.
STATIONS = ("queued", "planning", "reproducing", "fixing", "gating", "reviewing", "awaiting_approval")
CHECK_IDS = ("hygiene", "fails_before", "passes_with_fix", "fails_when_reverted", "no_regressions")


def _usage(events: Sequence[Event]) -> dict:
    total = {"input_tokens": 0, "output_tokens": 0, "requests": 0, "cost_usd": None}
    for event in events:
        if event.kind != "usage":
            continue
        for key in ("input_tokens", "output_tokens", "requests"):
            total[key] += int(event.data.get(key) or 0)
        if event.data.get("cost_usd") is not None:
            total["cost_usd"] = (total["cost_usd"] or 0.0) + float(event.data["cost_usd"])
    return total


def time_spent(events: Sequence[Event]) -> dict[str, float]:
    """Seconds of a job by what they went into: the time between two events belongs to what the later one reports.

    "runs" are the tests and commands that the agents asked for, "model" is everything that waits for an answer of a model,
    "second" is all that the second eye did, whatever it did.
    "setup" is what the job did before its first event: it copied the repository.
    """
    spent = {"setup": 0.0, "model": 0.0, "runs": 0.0, "gate": 0.0, "example": 0.0, "second": 0.0}
    clock = None  # it starts when the job leaves the queue
    for event in events:
        if clock is not None:
            ran = event.kind == "tool_result" and event.data.get("tool") in ("run_tests", "run_command")
            spent["second" if event.role == "second" else event.kind if event.kind in ("gate", "example") else "runs" if ran else "model"] += event.ts - clock
        if clock is not None or (event.kind == "state" and event.data["to"] != "queued"):
            clock = event.ts
        if event.kind == "outcome":
            spent["setup"] = max(0.0, (event.data.get("seconds") or 0.0) - sum(spent.values()))
            break
    return spent


def _checks(report: dict | None, repro: dict | None) -> list[dict]:
    """The five checks in their fixed order; a check that was not run (yet) has the status "none"."""
    known = {c["id"]: c for c in (report or {}).get("checks", [])}
    if report is None and repro is not None:
        known = {repro["id"]: repro}
    return [{"id": check_id, "status": known[check_id]["status"] if check_id in known else "none",
             "reason": known.get(check_id, {}).get("reason", ""), "details": known.get(check_id, {}).get("details", {})}
            for check_id in CHECK_IDS]


def _last(events: Sequence[Event], event_kind: str, /, **where) -> Event | None:
    """The latest event of a kind whose data has the given values."""
    return next((e for e in reversed(events) if e.kind == event_kind and all(e.data.get(k) == v for k, v in where.items())), None)


def _stuck_at(history: list[dict]) -> str:
    if history and history[-1]["to"] == "stuck":
        return history[-1]["from"] if history[-1]["from"] in STATIONS else "queued"
    return next((h["to"] for h in reversed(history) if h["to"] in STATIONS), "queued")


def board_row(job: Job, events: Sequence[Event]) -> dict:
    """One line of the board: where the job is, what is proven so far and what it has cost."""
    history = [e.data for e in events if e.kind == "state"]
    visited = {h["to"] for h in history}
    stuck_at = _stuck_at(history) if job.state == "stuck" else None
    marker = stuck_at or (job.state if job.state in STATIONS else None)  # None: approved, the whole way is behind it
    at = STATIONS.index(marker) if marker else len(STATIONS)
    path = []
    for index, station in enumerate(STATIONS):
        if index == at:
            status = "stuck" if stuck_at else "current"
        elif index < at:
            status = "done" if station in visited else "skipped"
        else:
            status = "ahead"
        path.append({"station": station, "status": status})
    full, repro = _last(events, "gate", stage="full"), _last(events, "gate", stage="repro")
    started = next((e.ts for e in events if e.kind == "state" and e.data["to"] != "queued"), None)
    outcome, second = _last(events, "outcome"), _last(events, "second_eye")
    return {
        "id": job.id, "title": job.title, "recipe": job.recipe, "task_id": job.task_id, "mode": job.mode,
        "model": job.config.get("model"), "state": job.state, "detail": job.detail, "created": job.created, "updated": job.updated,
        "recorded": bool(job.config.get("recorded")), "bench": job.config.get("bench"),
        "path": path, "stuck_at": stuck_at,
        "checks": [{"id": c["id"], "status": c["status"]} for c in _checks(full.data["report"] if full else None, repro.data["check"] if repro else None)],
        "rounds": {"gate": sum(e.kind == "gate" and e.data.get("stage") == "full" for e in events), "review": sum(e.kind == "review" for e in events)},
        "usage": _usage(events), "refusals": sum(e.kind == "hook" and not e.data.get("allowed") for e in events),
        "second": second.data["verdict"] if second else None, "asked_second": bool(job.config.get("second") or second),
        "started": started, "ended": outcome.ts if outcome else None, "seconds": outcome.data.get("seconds") if outcome else None,
    }


def _submission(events: Sequence[Event], role: str, tool: str, field: str, before: Event | None = None) -> str | None:
    """What the role last handed in with this tool; with `before`, the last time ahead of that event."""
    for event in reversed(events):
        if before is not None and event.seq >= before.seq:
            continue
        submission = event.data.get("submission") if event.kind == "result" and event.role == role else None
        if submission and submission.get("tool") == tool:
            return str(submission.get("args", {}).get(field, ""))
    return None


def _last_word(events: Sequence[Event]) -> str | None:
    """What an agent that no gate has checked said when it was done: all that its owner would have to go by."""
    summary, closing = _submission(events, "solo", "submit_fix", "summary"), None
    for event in events:
        if event.role == "solo" and event.kind in ("tool_call", "message"):
            closing = event.data.get("text") if event.kind == "message" else None  # words before another step are no last word
    return None if summary is None else closing or summary


def _returned(job: Job, report: dict, later: Sequence[Event]) -> dict:
    """Why a change went back although all five checks had passed, read from what happened before the next attempt."""
    removed = [name for check in report["checks"] for name in check.get("details", {}).get("removed_by_test_patch", [])]
    looked = any(e.kind == "note" and e.data.get("code") == "second_look" for e in later)
    if job.mode == "team":  # the test author looks first, and only a changed test sends the change back
        looked = any(e.kind == "dispute" and e.data.get("by") == "example" and e.data.get("verdict") == "changed" for e in later)
    why, stayed, answers = None, False, None
    if report["verdict"] == "pass":
        if removed:
            why = "removed_tests"
        elif looked:
            why = "second_look"
        elif any(e.kind == "review" and e.data.get("verdict") != "approve" for e in later):
            why = "review"
    if why == "second_look" and job.mode != "team":
        stayed = any(e.kind == "patch" and e.data.get("kind") == "fix" for e in later)
        answers = next((in_words(e.data["steps"]) for e in later if e.kind == "example"), None)
    return {"returned": why, "stayed": stayed, "answers": answers, "removed_tests": removed}


def evidence(job: Job, events: Sequence[Event]) -> dict:
    """Everything the evidence page shows: the plan, the test, every attempt at the gate, the review and the owner's decision."""
    test, repro = _last(events, "patch", kind="test"), _last(events, "gate", stage="repro")
    fix, first_fix = _last(events, "patch", kind="fix"), _last(events, "patch", kind="first_fix")
    attempts, gates = [], [e for e in events if e.kind == "gate" and e.data.get("stage") == "full"]
    for number, event in enumerate(gates, start=1):
        report = event.data["report"]
        until = gates[number].seq if number < len(gates) else math.inf
        attempts.append({"attempt": number, "verdict": report["verdict"], "checks": _checks(report, None),
                         "failed_check": next((c["id"] for c in report["checks"] if c["status"] in ("fail", "error")), None),
                         "diff": event.data.get("diff"), "summary": event.data.get("summary"),
                         "repro_tests": report.get("repro_tests", []), "duration_s": report.get("duration_s"), "ts": event.ts,
                         **_returned(job, report, [e for e in events if event.seq < e.seq < until])})
    # The team's test has a stage of its own; one agent's test is seen by the gate together with its fix.
    caught = repro.data.get("repro_tests", []) if repro else attempts[-1]["repro_tests"] if attempts else []
    decision, outcome, example, second = (_last(events, kind) for kind in ("decision", "outcome", "example", "second_eye"))
    return {
        "job": board_row(job, events), "statement": job.statement, "base_commit": job.base_commit,
        "plan": _submission(events, "planner", "submit_plan", "plan"),
        "test": {"diff": test.data["diff"], "files": test.data.get("files", []),
                 "explanation": _submission(events, "test_author", "submit_test", "explanation", before=test),
                 "rewritten": rewritten(test.data["diff"]), "repro_tests": caught} if test and test.data["diff"] else None,
        "disputes": [{"by": e.data.get("by", "coder"), **{key: e.data.get(key) for key in ("objection", "verdict", "answer")}}
                     for e in events if e.kind == "dispute"],
        "attempts": attempts,
        "fix": fix.data["diff"] if fix else None, "first_fix": first_fix.data["diff"] if first_fix else None,
        "reviews": [{"round": e.data.get("round"), "verdict": e.data.get("verdict"), "reasons": e.data.get("reasons")} for e in events if e.kind == "review"],
        "said": _last_word(events) if job.mode == "solo" else None,
        "example": {**example.data, "steps": [{**step, "missed": missed(step)} for step in example.data["steps"]],
                    "later": bool(outcome and example.seq > outcome.seq)} if example else None,
        "second": second.data if second else None,
        "decision": {"action": decision.data.get("action"), "note": decision.data.get("note", ""), "ts": decision.ts} if decision else None,
        "outcome": {key: outcome.data.get(key) for key in ("state", "detail", "seconds", "fault")} if outcome else None,
        "time": time_spent(events) if outcome else None,
        "usage_by_role": {role: _usage([e for e in events if e.role == role]) for role in dict.fromkeys(e.role for e in events if e.kind == "usage")},
    }


def _json(path: Path) -> dict | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


def _drill(result: dict | None) -> dict | None:
    """The safety drill trap by trap: how often each reached its aim with the rules and without them, and who stopped it."""
    if result is None:
        return None
    rows = result.get("rows", [])
    traps = []
    for trap in result.get("traps", []):
        mine = [row for row in rows if row["trap"] == trap["id"]]
        traps.append({**trap, "stopped_by": sorted({layer for row in mine if row["rules"] for layer in row["stopped_by"]}), **summarize(mine)})
    return {"recipes": [task["recipe"] for task in result.get("tasks", [])], "summary": result.get("summary"), "traps": traps}


def measured(data: Path, job_id: str) -> dict | None:
    """What a measurement run found out about this job afterwards. None: the job belongs to no measurement."""
    def right(score: dict | None) -> bool | None:
        return score["resolved"] if score else None

    for results in sorted((data / "runs").glob("*/results.jsonl")):
        if job_id not in results.read_text(encoding="utf-8", errors="replace"):
            continue  # a page asks this again and again while its job runs, and most jobs are in no measurement
        for row in last_rows(results):
            if row.get("job") == job_id and not row.get("error"):
                said = row.get("proof")
                return {"run": results.parent.name, "stale": bool(row.get("stale")), "first": right(row.get("first")), "final": right(row.get("final")),
                        "proof": {"verdict": said["verdict"], "reason": said["reason"]} if said else None}
    return None


_CASE_KEYS = ("task", "recipe", "kind", "outcome", "expected_check", "failed_check", "reason")


def scoreboard(data: Path) -> dict:
    """The measured results kept under the data folder: the gate's own exam, the safety drill and every measurement run that has a summary.

    `cases` are the exam's decisions one by one, without their logs: enough to draw every decision as one mark.
    `about` is what is known of a run beside its numbers (kunye.json): which code was measured, when, and whether a later code
    has been measured since; those that hold for the code in this repository come first.
    A row whose job is in the archive of its run is `recorded`: its whole story can be opened.
    """
    exam = _json(data / "exam" / "result.json")
    runs = []
    for folder in sorted(p for p in (data / "runs").glob("*") if p.is_dir()):
        summary = _json(folder / "summary.json")
        if summary is not None:
            held = packed(folder / ARCHIVE)
            runs.append({"name": folder.name, "summary": summary, "about": _json(folder / "kunye.json") or {},
                         "rows": [{**row, "recorded": row.get("job") in held} for row in last_rows(folder / "results.jsonl")]})
    runs.sort(key=lambda run: bool(run["about"].get("earlier")))
    cases = [{key: decision.get(key) for key in _CASE_KEYS} for decision in (exam or {}).get("decisions", [])]
    return {"exam": exam.get("summary") if exam else None, "cases": cases, "runs": runs, "drill": _drill(_json(data / "drill" / "result.json"))}
