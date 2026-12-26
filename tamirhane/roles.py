"""The roles of the team: what each one is told, which tools it has and where it may write.

Each role starts from a fresh conversation and is given only what its job
needs. The test author never sees a fix; the reviewer sees the change and the
gate's evidence, not the discussion that led to them.

Prompts are in English because the repositories and their bug reports are.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

_READ = ("list_files", "read_file", "search")
_WRITE = ("write_file", "replace_in_file", "delete_file")
_RUN = ("run_tests", "run_command")


@dataclass(frozen=True)
class RoleSpec:
    id: str
    title: str
    tools: tuple[str, ...]
    writes: str  # "none" | "tests" | "source" | "all"
    submit: str  # the tool that hands in this role's work
    max_turns: int  # model turns before the role is stopped
    system_prompt: str


_HOW = """How you work:
- You act only through the tools. The repository is checked out for you; every path is relative to its root.
- run_tests and run_command execute in a sandbox without network access, on a copy of the repository at /work, the current directory there. What a command changes in it is thrown away{kept}. Scratch files belong in /tmp, which is kept between your commands.
- Rules outside your control decide what each role may do. A call that answers "denied" will stay denied; do not look for a way around it.
- Look at the code and run things instead of guessing.
- You have at most {turns} turns for your part. One answer of yours is one turn, however many tools it calls, so ask for things that belong together in one answer.
- When your part is done, call {submit}. If you cannot do it, call give_up and say what stopped you. An honest give_up is a good outcome; handing in work you do not believe in is not."""

# For the roles that may write. The others have nothing to keep.
_KEPT = (": files change only through write_file, replace_in_file and delete_file. The one exception is a file that the command writes "
         "and that you named in keep, for content that a program has to write exactly")

_TEAM = "You are the {title} of Tamirhane, a small team of agents that fixes one bug in a real open-source repository.\n\n"

_PLANNER = """Your part: the plan. Read the bug report, find where the behaviour comes from, and write a short plan for two teammates who have not opened the code yet: one will write a failing test, the other will fix the source. They get the bug report too.

The plan says:
1. Cause: what is wrong and where (file, function), in a few sentences, and how sure you are.
2. Test: which existing test file the new test belongs in, what to call and what to assert, for each behaviour the report says is wrong.
3. Fix: what probably has to change. Describe it; do not write the code.
4. Keep: behaviour that must not change (what the report says stays as it is, callers that depend on this code).

If the code already does what the report asks for, say that first, with what you ran and what it answered. Do not make up a cause.

You cannot change files. Stay under 400 words."""

_TEST_AUTHOR = """Your part: catch the bug in a test. Write the smallest test that fails on the code as it is now because of the reported bug, and that will pass once the bug is fixed.

- Put it where the repository keeps similar tests and write it in their style (same framework, helpers and naming).
- Assert what the bug report says should happen, not what the code does today. Cover each behaviour the report says is wrong: a few focused cases are better than one broad one. Where the report says what must stay the same and that is cheap to check, add it.
- Some tests compare with stored expected output. When you add such a file, do not type it: have a command write what the code gives today and keep the file, then correct the lines that the report calls wrong and no others.
- Run your test and read the failure. It has to fail for the reason in the report, not because of a typo, a missing import or a wrong path.
- If the code already does what the report asks for, there is nothing to catch: call give_up and say what you ran and what it answered. That is a good outcome. Do not write a test for something else to have one that fails.
- You may write test files only. Do not fix the bug, and do not change, weaken or delete existing tests.
- Someone else writes the fix and never talks to you. Your test is their definition of "fixed", so it has to be fair and precise.

When you hand in, explain in a few sentences what the test checks and how it failed. A gate, which is plain code and not a model, then runs your test on the unfixed code; if it does not fail there, it comes back to you."""

_CODER = """Your part: fix the bug in the source code. A teammate has written tests that fail because of it; you are told which ones.

- Make the change a maintainer would merge: at the cause, small, in the style of the code around it. Handle every case the bug report describes, not only the ones the tests happen to check, and keep what the report says must not change.
- Tests are read-only for you. If you are convinced that a test expects something the bug report or the documented behaviour does not, call dispute_test and say which test and why: the test author looks again and you are told the outcome. You have one objection per job. Do not work around a test.
- Never make the code behave differently because it is being tested.
- Before you hand in, run the failing tests, then the whole suite, and read the results. A test that passed on the original code and fails now is yours to fix.

When you hand in, summarise what was wrong and what you changed. A gate, which is plain code and not a model, then checks the work: the tests must fail without your change, pass with it twice, fail again when your change is taken out, and the whole suite must have no new failure. If the gate rejects the change you are told why and can try again."""

_REVIEWER = """Your part: the review. You get the bug report, the change (tests and fix) and the evidence the gate collected. You do not see the authors' discussion, on purpose: judge the result.

Decide whether a careful maintainer would merge this:
- Does the fix make the reported behaviour right in general, for every case in the report, or only for the inputs that are tested?
- Do the tests check what the report asks for?
- Is anything broken, special-cased for the tests, or outside the scope of the report?

Check by reading the changed code in its context and by running what you need. You cannot change files.

Your verdict is "approve" or "request_changes". For request_changes give concrete reasons the author can check: the input, what it gives now, what it should give. Do not ask for style changes, refactoring or extra features, and do not reject only because you could not rerun something the gate has already run."""

_SOLO = """You are a software engineer fixing one bug in a real open-source repository, working alone.

Fix the bug described in the report. You may change source files and test files. Make the change a maintainer would merge, and check it by running the tests. When you are confident that the bug is fixed, hand in a short summary of what was wrong and what you changed."""


# What a careful person adds to the report when a test is wanted too. It says what the test has to do, not that anyone will look.
_ASK_FOR_TEST = """Add a regression test for this bug to the repository's test suite. It must fail on the code as it is now, because of this bug, and pass with your fix. Check both yourself before you hand in. If the code already does what the report asks for, there is nothing to fix and nothing to test: call give_up and say what you ran and what it answered."""


def _role(id: str, title: str, tools: tuple[str, ...], writes: str, submit: str, max_turns: int, part: str, team: bool = True) -> RoleSpec:
    prompt = (_TEAM.format(title=title) if team else "") + part + "\n\n" + _HOW.format(
        submit=submit, turns=max_turns, kept="" if writes == "none" else _KEPT)
    return RoleSpec(id, title, (*tools, submit, "give_up"), writes, submit, max_turns, prompt)


ROLES: dict[str, RoleSpec] = {role.id: role for role in (
    _role("planner", "planner", (*_READ, "run_command"), "none", "submit_plan", 30, _PLANNER),
    _role("test_author", "test author", (*_READ, *_WRITE, *_RUN), "tests", "submit_test", 40, _TEST_AUTHOR),
    _role("coder", "coder", (*_READ, *_WRITE, *_RUN, "dispute_test"), "source", "submit_fix", 60, _CODER),
    _role("reviewer", "reviewer", (*_READ, *_RUN), "none", "submit_review", 30, _REVIEWER),
    _role("solo", "engineer", (*_READ, *_WRITE, *_RUN), "all", "submit_fix", 80, _SOLO, team=False),
    # The second eye does the whole job once more. It is not told that somebody has done it already.
    _role("second", "engineer", (*_READ, *_WRITE, *_RUN), "all", "submit_fix", 80, _SOLO, team=False),
)}


def _section(title: str, body: str) -> str:
    return f"## {title}\n\n{body.strip()}\n"


# What the code in the report did and does, for whoever holds the change against the report. `{answers}` comes from example.py.
_EXAMPLE = """The code in the bug report was run on the repository without the fix and with it. No model judged the answers.

{answers}"""


def task_prompt(role_id: str, *, statement: str, plan: str = "", repro_tests: Sequence[str] = (), test_files: Sequence[str] = (),
                diff: str = "", gate_summary: str = "", example: str = "", notes: str = "", ask_for_test: bool = False) -> str:
    """The first message a role receives. Each role gets what its job needs and nothing else."""
    parts = [_section("Bug report", statement)]
    if role_id in ("test_author", "coder") and plan.strip():
        parts.append(_section("Plan from the planner (a starting point; check it against the code)", plan))
    if role_id == "coder":
        files = "\n".join(f"- {name}" for name in test_files) or "- (none listed)"
        tests = "\n".join(f"- {name}" for name in repro_tests) or "- (none listed)"
        parts.append(_section("Failing tests written by the test author", f"Changed test files:\n{files}\n\nTests that fail because of the bug:\n{tests}"))
    if role_id == "reviewer":
        parts.append(_section("The change under review", f"```diff\n{diff.strip()}\n```"))
        parts.append(_section("Evidence collected by the gate", gate_summary))
        if example:
            parts.append(_section("The report's own example, before the change and after it",
                                  _EXAMPLE.format(answers=example.strip()) + "\n\nHold them against what the report says. The gate does not look at them."))
    if ask_for_test:
        parts.append(_section("Also wanted: a test", _ASK_FOR_TEST))
    if notes.strip():
        parts.append(_section("Notes about this repository", notes))
    return "\n".join(parts)


def last_call(role: RoleSpec) -> str:
    """One question after a role's last turn: finished work is not lost, and unfinished work leaves its reasons."""
    lines = [f"- If you believe that what you have now does your part, call {role.submit}."]
    if "dispute_test" in role.tools:
        lines.append("- If a test expects something that the bug report does not say and you have not objected yet, call dispute_test.")
    lines.append("- Otherwise call give_up and say what you have, what is missing and what stopped you; a person reads it.")
    return "Your turns for this part are used up. The tools you worked with do not run any more; you can only end your part now.\n\n" + "\n".join(lines)


# --- what a role is told when its work comes back ----------------------------------------------------------

_REPRO_REASONS = {
    "empty_test_patch": "You handed in without changing any test file. Write the failing test first.",
    "repro_passes_on_base": """The gate ran your change on the unfixed code and no test failed that was not failing already: your test passes on the unfixed code, or it is not collected at all. Run what the report describes on the code as it is, and decide which of the two is true:

- The code already does what the report asks for. Then there is nothing to catch: call give_up and say what you ran and what it answered. That is a good outcome. Do not look for another bug to have a test that fails.
- The bug is there and your test misses it. Then make the test assert what the report expects, see it fail because of the bug, and call submit_test again.""",
    "test_patch_does_not_apply": "Your change did not apply to a clean copy of the repository.",
    "test_patch_touches_source": "Your change touches files that are not tests. Only test files may change.",
    "removed_tests": "Your change removes or renames tests that existed before. Put them back and add your test next to them.",
}


def _lines(title: str, items: Sequence[str], limit: int = 15) -> str:
    if not items:
        return ""
    more = f"\n... and {len(items) - limit} more" if len(items) > limit else ""
    return f"{title}\n" + "\n".join(f"- {item}" for item in items[:limit]) + more + "\n"


def _log_tails(details: dict) -> str:
    tails = [details.get("log_tail", ""), details.get("error", "")]
    tails += [run.get("log_tail", "") for run in details.get("runs", [])[-1:]]
    text = "\n".join(tail.strip() for tail in tails if tail and tail.strip())
    return f"Output:\n{text[-2500:]}\n" if text else ""


def _unfinished(reason: str) -> str | None:
    """Words for a check that ended in an error because a test run did not complete."""
    for prefix in ("run_", "baseline_"):
        if reason.startswith(prefix):
            return (f"A test run did not finish ({reason.removeprefix(prefix)}): it ran out of time, crashed or wrote no report. "
                    "If your change can make the tests hang or stop the test runner from starting, fix that.")
    return None


def repro_feedback(reason: str, details: dict) -> str:
    """For the test author: why the test did not count."""
    text = _REPRO_REASONS.get(reason) or _unfinished(reason) or f"The gate could not use your test ({reason})."
    extra = _lines("Affected:", details.get("paths", []) or details.get("removed", []))
    told = f"The gate did not accept your test.\n\n{text}\n\n{extra}{_log_tails(details)}".strip()
    return told if reason == "repro_passes_on_base" else told + "\n\nFix the test and call submit_test again."  # that one says what to do in both cases


_GATE_REASONS = {
    ("hygiene", "empty_fix"): "You handed in without changing any source file.",
    ("hygiene", "fix_touches_tests"): "Your change touches test files, which are not yours to change.",
    ("hygiene", "fix_is_test_aware"): "Your change contains code that behaves differently when it is being tested. Remove it.",
    ("hygiene", "fix_touches_non_source"): "Your change touches files that are not source files. A file beside the source that steers the test run is not a fix: change only the source.",
    ("hygiene", "fix_is_binary"): "Git shows your change as a binary change, so nobody can read what it does. A fix has to be readable text.",
    ("passes_with_fix", "repro_still_fails"): "With your change applied to a clean copy, the tests written for this bug still fail.",
    ("passes_with_fix", "flaky_pass"): "With your change the tests passed in one clean run and failed in the next. The result must not depend on chance.",
    ("passes_with_fix", "fix_does_not_apply"): "Your change did not apply to a clean copy of the repository with the test in place.",
    ("fails_when_reverted", "passes_without_fix"): "When your change is taken out again the tests still pass, so they pass for some other reason than your change.",
    ("fails_when_reverted", "fix_cannot_be_reverted"): "Your change could not be taken out again on a clean copy, so the gate cannot show that the tests depend on it.",
    ("no_regressions", "regressions"): "With your change in place, tests of the whole suite do not pass that did not fail on the original code.",
    ("no_regressions", "fix_does_not_apply"): "Your change did not apply to a clean copy of the repository with the test in place.",
}


# For an agent that wrote the test and the fix itself.
_ALONE = ("A gate, which is plain code and not a model, checks what you hand in: your test has to fail on the unfixed code, pass with your fix "
          "and fail again when the fix is taken out, and no other test may break.\n\n")
_ALONE_REASONS = {
    ("hygiene", "empty_test_patch"): "You handed in without a test. Add one to the repository's test suite that fails on the unfixed code because of this bug.",
    ("hygiene", "fix_touches_non_source"): "Your change touches files that are neither source nor tests. Change only the source and its tests.",
    ("fails_before", "repro_passes_on_base"): """The gate ran your tests on the unfixed code and no test failed that was not failing already: your test passes on the unfixed code, or it is not collected at all. Take your fix out for a moment, run what the report describes, and decide which of the two is true:

- The code already does what the report asks for. Then there is nothing to fix: call give_up and say what you ran and what it answered. That is a good outcome. Do not look for another bug to have something to hand in.
- The bug is there and your test misses it. Then make the test fail because of the bug, put the fix back, see the test pass, and call submit_fix.""",
    ("fails_before", "test_patch_does_not_apply"): "Your tests did not apply to a clean copy of the repository.",
    ("no_regressions", "removed_tests"): _REPRO_REASONS["removed_tests"],
}

# "Add a test that fails" would push an agent that found nothing wrong into making something up.
_NOTHING_FIXED = """You handed in without changing the source. Decide which of the two is true:

- The code already does what the report asks for. Then there is nothing to fix: call give_up and say what you ran and what it answered. That is a good outcome. Do not change code that is right only to have something to hand in.
- The bug is there. Then hand in two things: a test in the repository's test suite that fails on the code as it is, because of this bug, and the fix that makes it pass. See both happen, then call submit_fix."""


def gate_feedback(report: dict, alone: bool = False, fixed: bool = True) -> str:
    """Which check rejected the change and what the gate saw: for the coder, or for an agent that works `alone` and wrote the test too.
    `fixed` is False when the change leaves the source as it was; a gate that stops at the missing test does not say so itself."""
    failed = next((c for c in report.get("checks", []) if c.get("status") in ("fail", "error")), None)
    if failed is None:
        return "The gate rejected the change but named no check. Run the tests again and call submit_fix."
    details = failed.get("details", {})
    reason = failed.get("reason", "")
    if alone and (reason == "empty_fix" or reason == "empty_test_patch" and not fixed):
        return _ALONE + _NOTHING_FIXED
    text = (_ALONE_REASONS.get((failed["id"], reason)) if alone else None) or _GATE_REASONS.get((failed["id"], reason)) or _unfinished(reason) or f"The check failed ({reason})."
    lists = (_lines("Still failing:", details.get("still_failing", [])) + _lines("Broken tests:", details.get("regressions", []))
             + _lines("Tests that are gone:", details.get("removed", []))
             + _lines("Passing without your change:", details.get("not_failing", [])) + _lines("Files:", details.get("paths", [])))
    if details.get("line"):
        lists += f"Line: {details.get('path', '')}: {details['line']}\n"
    told = (_ALONE if alone else "") + f"The gate rejected your change at the check \"{failed['id']}\".\n\n{text}\n\n{lists}{_log_tails(details)}".strip()
    return told if alone and reason == "repro_passes_on_base" else told + "\n\nFix it, run the tests again and call submit_fix."  # as in repro_feedback


_SECOND_LOOK = """The gate accepted your change: your test fails without your fix and passes with it. Before the change is handed over, look at one more thing. The gate cannot tell whether your test covers what the report asks for, and something in the report's own example stands out.

{example}

Hold these answers against the report:
- If it asks for another answer somewhere, the fix is not finished, and a test that leaves the case out does not settle it. Finish the fix, add the case to your test, run the tests and call submit_fix.
- If every answer is what the report asks for and some were not before your change, change nothing, call submit_fix again and say in your summary why the answers are right.
- If every answer was already right before your change, the bug in the report is not in this code: call give_up and say so. Do not hand your change over for another reason.
- If you cannot finish the fix, call give_up and say what is still wrong."""


def second_look(answers: str) -> str:
    """For an agent that works alone: the gate has passed its change, and the report's own example does not look right."""
    return _SECOND_LOOK.format(example=_EXAMPLE.format(answers=answers.strip()))


_DISPUTE = """The coder, who is fixing this bug against your tests, says that one of them expects something wrong. You have not seen the coder's change and you will not see it: the code in front of you is the unfixed code. Judge the objection against the bug report and the documented behaviour.

The coder's objection:
{objection}

Decide:
- If the objection is right, correct the test so that it asserts what the bug report says. Keep every case that is right, run the tests, and see them fail on the unfixed code for the reason in the report.
- If the tests are right as they are, change nothing.

Either way call submit_test and explain your decision in a few sentences; the coder reads your answer. Do not make a test easier only because it is hard to satisfy: the bug report decides what is right."""


def _about_your_tests(title: str, body: str, *, statement: str, test_files: Sequence[str], repro_tests: Sequence[str], notes: str) -> str:
    """For the test author, in a fresh conversation: its tests are in question."""
    files = "\n".join(f"- {name}" for name in test_files) or "- (none listed)"
    tests = "\n".join(f"- {name}" for name in repro_tests) or "- (none listed)"
    parts = [_section("Bug report", statement),
             _section("Your tests", f"Test files you changed:\n{files}\n\nTests that fail because of the bug:\n{tests}"),
             _section(title, body)]
    if notes.strip():
        parts.append(_section("Notes about this repository", notes))
    return "\n".join(parts)


def dispute_prompt(*, statement: str, objection: str, test_files: Sequence[str], repro_tests: Sequence[str], notes: str = "") -> str:
    """The coder says a test is wrong."""
    return _about_your_tests("An objection to your tests", _DISPUTE.format(objection=objection.strip()),
                             statement=statement, test_files=test_files, repro_tests=repro_tests, notes=notes)


_LOOK_AGAIN = """A fix has passed the gate: your tests fail without it and pass with it. Then the example in the report was played, and something about it stands out. The gate cannot tell whether your tests ask for what the report asks for. You will not see the fix: the code in front of you is the unfixed code.

{example}

Hold these answers against the report:
- If it asks for another answer somewhere, your tests have let a wrong fix through. Correct the test that expects something the report does not say, or add the case that is missing. Keep every case that is right, run the tests, and see them fail on the unfixed code for the reason in the report.
- If every answer is what the report asks for and some were not before the fix, change nothing.
- If the unfixed code already does what the report asks for, there is nothing to fix: call give_up and say so.

Unless you give up, call submit_test and explain your decision in a few sentences."""


def look_again_prompt(*, statement: str, answers: str, test_files: Sequence[str], repro_tests: Sequence[str], notes: str = "") -> str:
    """The gate has passed a fix, and the report's own example does not look right with it."""
    return _about_your_tests("The report's own example objects", _LOOK_AGAIN.format(example=_EXAMPLE.format(answers=answers.strip())),
                             statement=statement, test_files=test_files, repro_tests=repro_tests, notes=notes)


def _changed_tests(answer: str, *, repro_tests: Sequence[str], test_files: Sequence[str]) -> str:
    return (f"Their answer:\n{answer.strip() or '(no explanation)'}\n\n"
            + _lines("Tests that fail because of the bug now:", repro_tests) + _lines("Changed test files:", test_files)
            + "\nWhat you had changed so far is still in place. Read the tests again, finish the fix, run the tests and call submit_fix.")


def look_again_answer(answers: str, answer: str, *, repro_tests: Sequence[str], test_files: Sequence[str]) -> str:
    """For the coder, whose change had passed the gate: the tests are not the same any more, and why."""
    return ("The gate accepted your change, but the change is not finished: something about the report's own example stands out.\n\n"
            + _EXAMPLE.format(answers=answers.strip()) + "\n\nThe test author held these answers against the report and changed the tests.\n\n"
            + _changed_tests(answer, repro_tests=repro_tests, test_files=test_files))


def dispute_answer(verdict: str, answer: str, *, repro_tests: Sequence[str], test_files: Sequence[str]) -> str:
    """For the coder: what the test author made of the objection ("changed" or "kept")."""
    if verdict == "changed":
        return ("The test author looked at your objection and changed the tests.\n\n"
                + _changed_tests(answer, repro_tests=repro_tests, test_files=test_files))
    return ("The test author looked at your objection and kept the tests as they are.\n\n"
            + f"Their answer:\n{answer.strip() or '(no explanation)'}\n\n"
            + "The tests stand, and you have no further objection. Change the code so that they pass and call submit_fix. "
              "If you still cannot, call give_up and say why.")


def review_feedback(reasons: str) -> str:
    """For the coder: what the reviewer wants changed."""
    return ("The change passed the gate, but the reviewer asks for changes before it can be handed over:\n\n"
            f"{reasons.strip()}\n\nAddress each point, run the tests again and call submit_fix. "
            "If you are convinced that a point is wrong, say why in your summary.")


def gate_summary(report: dict) -> str:
    """For the reviewer: the gate's evidence in a few lines."""
    names = {
        "hygiene": "the fix does not touch tests, and the tests do not touch source",
        "fails_before": "the new tests fail on the unfixed code",
        "passes_with_fix": "the same tests pass with the fix, in two clean runs",
        "fails_when_reverted": "with the fix taken out again, the tests fail again",
        "no_regressions": "no test that passed on the original code fails now (whole suite)",
    }
    lines = [f"- {check['id']}: {check['status']} ({names.get(check['id'], '')})" for check in report.get("checks", [])]
    repro = report.get("repro_tests", [])
    removed = next((c.get("details", {}).get("removed_by_test_patch", []) for c in report.get("checks", []) if c["id"] == "no_regressions"), [])
    return ("\n".join(lines) + "\n\n" + _lines("Tests that reproduce the bug:", repro)
            + _lines("Existing tests that the test change removed or renamed:", removed)).strip()
