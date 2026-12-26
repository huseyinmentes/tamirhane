"""The path of a job: plan, catch the bug in a test, fix it, pass the gate, pass the review.

The order is fixed and written here, not decided by a model. Each station has
an attempt limit; when a limit is used up the job is "stuck" and says why.
A job that the system could not solve is never called done.

The gate runs here, in plain code, between the roles. No role can call it,
skip it or see the others' conversations: the test author works before any
fix exists, and the reviewer gets the change and the gate's evidence only.

One agent can also do all of it: "solo+gate" puts its work to the same gate,
"solo" takes its word for it and is what the other two are compared with.

A second model may look at a change that stands: it catches the same bug on its
own, and its test is run against the change. What comes of it is a warning for
the owner, never a reason to stop: such a test can be wrong too.
"""

from __future__ import annotations

import shutil
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path

from tamirhane.envs import EnvError
from tamirhane.example import before_and_after, in_words, stands_out, told_to_a_role
from tamirhane.gate import Check, GateReport
from tamirhane.llm.base import Runner, Session, SessionResult, Usage
from tamirhane.patches import patch_files
from tamirhane.policy import Policy
from tamirhane.recipe import Recipe, RecipeError
from tamirhane.roles import (ROLES, dispute_answer, dispute_prompt, gate_feedback, gate_summary, last_call, look_again_answer,
                             look_again_prompt, repro_feedback, review_feedback, second_look, task_prompt)
from tamirhane.runtime import Runtime
from tamirhane.sandbox import SandboxError
from tamirhane.store import Job, Store
from tamirhane.tools import ToolBox
from tamirhane.testrun import TestRun
from tamirhane.tree import GitError, Tree, temp_tree
from tamirhane.workspace import Workspace

MODES = ("team", "solo+gate", "solo")
DETAIL_CHARS = 600  # most text a job's detail line holds
LIST_SHOWN = 5  # most names listed in a detail line

TITLES = {"planner": "Planlayıcı", "test_author": "Test yazarı", "coder": "Kodlayıcı", "reviewer": "Gözden geçirici", "solo": "Tek ajan",
          "second": "İkinci göz"}


@dataclass(frozen=True)
class Limits:
    repro_attempts: int = 2  # tries the test author has to catch the bug
    fix_attempts: int = 3  # tries the coder has at the gate, each time the work comes to the gate anew
    review_rounds: int = 2  # reviews before the job is given up


@dataclass
class Outcome:
    state: str  # "awaiting_approval" or "stuck"
    detail: str
    first_fix_patch: str | None  # what the coder first called done: the job's result if there were no gate
    test_patch: str | None
    fix_patch: str | None
    gate: dict | None  # the last full gate report
    usage: dict[str, Usage]
    seconds: float
    fault: str = ""  # "model" or "infra" when the run broke for a reason outside the team's work; such a run is no result
    first_gate: dict | None = None  # verdict, check and reason of the gate's first answer about a whole change


class Stuck(Exception):
    """The job cannot go on; the message is the reason shown on the board."""

    def __init__(self, detail: str, fault: str = ""):
        super().__init__(detail)
        self.fault = fault


@dataclass
class _Run:
    """What one run of a job carries from station to station."""

    job: Job
    recipe: Recipe
    tree: Tree
    sessions: dict[str, Session] = field(default_factory=dict)
    toolboxes: dict[str, ToolBox] = field(default_factory=dict)
    usage: dict[str, Usage] = field(default_factory=dict)
    plan: str = ""
    test_patch: str | None = None
    test_files: list[str] = field(default_factory=list)
    repro_tests: list[str] = field(default_factory=list)
    fix_patch: str | None = None
    first_fix_patch: str | None = None
    gate: dict | None = None
    first_gate: dict | None = None
    detail: str = ""
    disputed: bool = False  # the coder has used its one objection to the tests
    looked_again: bool = False  # and so has the report's own example


def _names(items: list[str]) -> str:
    more = f" ve {len(items) - LIST_SHOWN} tane daha" if len(items) > LIST_SHOWN else ""
    return ", ".join(items[:LIST_SHOWN]) + more


class Orchestrator:
    def __init__(self, rt: Runtime, store: Store, runner_for: Callable[[str], Runner], limits: Limits = Limits(), *,
                 use_planner: bool = True, use_reviewer: bool = True, second_model: str | None = None):
        """`second_model` names the model that `runner_for("second")` gives; without a name nobody takes a second look."""
        self.rt, self.store, self.runner_for, self.limits = rt, store, runner_for, limits
        self.use_planner, self.use_reviewer, self.second_model = use_planner, use_reviewer, second_model

    def run(self, job_id: str) -> Outcome:
        """The team: planner, test author, coder, gate, reviewer."""
        return self._run(job_id, self._team)

    def run_solo(self, job_id: str) -> Outcome:
        """One agent that may change anything. Its "done" is taken as it is (mode "solo"), or put to the gate first ("solo+gate")."""
        return self._run(job_id, self._solo)

    # ------------------------------------------------------------ the frame around both flows

    def _run(self, job_id: str, flow: Callable[[_Run], None]) -> Outcome:
        job = self.store.job(job_id)
        if job is None:
            raise KeyError(job_id)
        started = time.monotonic()
        run: _Run | None = None
        fault = ""
        try:
            recipe = self.rt.recipe(job.recipe)
            tree = Tree.create(self.rt.cache, recipe, job.base_commit, self.rt.settings.home / "jobs" / job.id / "tree")
            run = _Run(job, recipe, tree)
            flow(run)
            if self.second_model and run.fix_patch:
                self._second_eye(run)
            state, detail = "awaiting_approval", run.detail
        except Stuck as stop:
            state, detail, fault = "stuck", str(stop), stop.fault
        except (GitError, SandboxError, EnvError, RecipeError, OSError) as exc:
            state, detail, fault = "stuck", f"Altyapı hatası: {type(exc).__name__}: {exc}", "infra"
        except BaseException:
            self.store.set_state(job_id, "stuck", "Tamirhane'nin kendi hatası; ayrıntı sunucu kaydında.")
            raise
        finally:
            for role_id in list(run.sessions if run else ()):
                self._close(run, role_id)
        detail = detail[:DETAIL_CHARS]
        outcome = Outcome(state, detail, run.first_fix_patch if run else None, run.test_patch if run else None,
                          run.fix_patch if run else None, run.gate if run else None, run.usage if run else {},
                          round(time.monotonic() - started, 2), fault, run.first_gate if run else None)
        self.store.add(job_id, "system", "outcome", {**asdict(outcome)})
        self.store.set_state(job_id, state, detail)
        return outcome

    def _state(self, run: _Run, state: str, detail: str = "") -> None:
        self.store.set_state(run.job.id, state, detail)

    def _close(self, run: _Run, role_id: str) -> None:
        session = run.sessions.pop(role_id, None)
        if session is not None:
            session.close()
            shutil.rmtree(self._scratch(run, role_id), ignore_errors=True)

    @staticmethod
    def _scratch(run: _Run, role_id: str) -> Path:
        """What the role's commands see as /tmp. Each role has its own, so no role finds another's notes there."""
        return run.tree.path.parent / f"tmp-{role_id}"

    # ------------------------------------------------------------ talking to a role

    def _ask(self, run: _Run, role_id: str, message: str) -> SessionResult:
        """Give the role a message, in its running conversation if it has one, and wait until it stops.

        A role that is still at work when its turns run out is asked once more, with nothing but the tools that end its part."""
        result = self._hear(run, role_id, message)
        if result.stop != "max_turns":
            return result
        self.store.add(run.job.id, "system", "note", {"code": "last_call", "role": role_id})
        box = run.toolboxes[role_id]
        box.closing = True
        try:
            last = self._hear(run, role_id, last_call(ROLES[role_id]))
        finally:
            box.closing = False
        if last.stop in ("submitted", "disputed", "error"):  # a model that could not be asked is a broken run and not a job that failed
            return last
        return replace(result, submission=last.submission)  # its turns were the limit; if it gave up, these are its reasons

    def _hear(self, run: _Run, role_id: str, message: str) -> SessionResult:
        """One message to the role and what came of it, on the record."""
        role = ROLES[role_id]
        if role_id not in run.sessions:
            def log(kind: str, data: dict) -> None:
                self.store.add(run.job.id, role_id, kind, data)

            workspace = Workspace(run.tree, run.recipe, run.job.base_commit, self.rt, scratch=self._scratch(run, role_id))
            policy = Policy(workspace, role, protected=run.test_files if role_id == "coder" else ())
            run.toolboxes[role_id] = ToolBox(workspace, policy, log)
            run.sessions[role_id] = self.runner_for(role_id).open(role, run.toolboxes[role_id], log)
        result = run.sessions[role_id].send(message)
        if fault := run.toolboxes[role_id].fault:  # whatever the role went on to say or hand in after that
            result = replace(result, stop="fault", submission=None, error=fault)
        run.usage.setdefault(role_id, Usage()).add(result.usage)
        self.store.add(run.job.id, role_id, "result", {"stop": result.stop, "submission": result.submission, "error": result.error,
                                                       "usage": asdict(result.usage)})
        if result.stop == "fault":
            raise Stuck(f"Altyapı hatası: {result.error}", "infra")
        return result

    def _send(self, run: _Run, role_id: str, message: str) -> dict:
        """Like _ask, but a role that does not hand in ends the job. Returns the arguments of the hand-in."""
        return self._handed_in(role_id, self._ask(run, role_id, message))

    def _handed_in(self, role_id: str, result: SessionResult) -> dict:
        if result.stop != "submitted":
            raise Stuck(self._why(role_id, result), "model" if result.stop == "error" else "")
        return result.submission["args"]

    @staticmethod
    def _why(role_id: str, result: SessionResult) -> str:
        who = TITLES[role_id]
        reason = (result.submission or {}).get("args", {}).get("reason", "")
        if result.stop == "gave_up":
            return f"{who} işi bıraktı: {reason}"
        if result.stop == "disputed":
            return f"{who} teste yeniden itiraz etti, oysa itiraz hakkı bir kezdir: {reason}"
        if result.stop == "max_turns":
            return f"{who} tur sınırına ({ROLES[role_id].max_turns}) dayandı ve işini teslim etmedi." + (f" Son sözü: {reason}" if reason else "")
        if result.stop == "no_tool":
            return f"{who} araç kullanmayı bıraktı ve işini teslim etmedi."
        return f"{who} modele ulaşamadı: {result.error}"

    # ------------------------------------------------------------ the team

    def _team(self, run: _Run) -> None:
        if self.use_planner:
            self._plan(run)
        self._reproduce(run)
        feedback, reasons = None, ""
        for round_no in range(1, self.limits.review_rounds + 1):
            summary = self._fix_until_the_gate_passes(run, feedback)
            example = self._play_the_example(run)
            if told := self._look_again(run, example):
                summary = self._fix_until_the_gate_passes(run, told)
                example = self._play_the_example(run)
            verdict, reasons = self._review(run, round_no, example) if self.use_reviewer else ("approve", summary)
            if verdict == "approve":
                run.detail = reasons
                return
            feedback = review_feedback(reasons)
        raise Stuck(f"Gözden geçirici {self.limits.review_rounds} turda onay vermedi. Son gerekçe: {reasons}")

    def _plan(self, run: _Run) -> None:
        self._state(run, "planning")
        result = self._ask(run, "planner", task_prompt("planner", statement=run.job.statement, notes=run.recipe.notes))
        self._close(run, "planner")
        if result.stop == "submitted":
            run.plan = str(result.submission["args"].get("plan", ""))
        elif result.stop == "error":
            raise Stuck(self._why("planner", result), "model")  # the model cannot be reached: the next role would fare no better
        else:
            # A plan is advice, not evidence. The job goes on without one.
            self.store.add(run.job.id, "system", "note", {"code": "no_plan", "stop": result.stop})

    def _reproduce(self, run: _Run) -> None:
        message = task_prompt("test_author", statement=run.job.statement, plan=run.plan, notes=run.recipe.notes)
        reason = ""
        for attempt in range(1, self.limits.repro_attempts + 1):
            self._state(run, "reproducing", f"{attempt}. deneme" if attempt > 1 else "")
            self._send(run, "test_author", message)
            self._only_tests_changed(run)
            test_patch = run.tree.diff()
            reason, details, repro = self._judge_test(run, test_patch)
            if not reason:
                self._take_test(run, test_patch, repro)
                self._close(run, "test_author")
                return
            message = repro_feedback(reason, details)
        raise Stuck(f"Test yazarı {self.limits.repro_attempts} denemede hatayı yakalayan bir test yazamadı. Son neden: {reason}")

    def _only_tests_changed(self, run: _Run) -> None:
        outside = [path for path in run.tree.changed_files() if not run.recipe.is_test_path(path)]
        if outside:
            raise Stuck(f"Kural atlatıldı: test yazarı test olmayan dosyaları değiştirdi ({_names(outside)}). İş durduruldu.")

    def _judge_test(self, run: _Run, test_patch: str) -> tuple[str, dict, list[str]]:
        """Why this test change does not count ("" when it does), what was seen, and the tests that catch the bug."""
        if not test_patch.strip():
            return "empty_test_patch", {}, []
        check, repro = self.rt.gate.check_repro(run.recipe, run.job.base_commit, test_patch)
        self.store.add(run.job.id, "gate", "gate", {"stage": "repro", "check": asdict(check), "repro_tests": repro})
        self._base_has_to_run(check)
        if check.status != "pass":
            return check.reason or "rejected", check.details, []
        if removed := self._removed_tests(run, test_patch):
            return "removed_tests", {"removed": removed}, []
        return "", check.details, repro

    @staticmethod
    def _base_has_to_run(check: Check) -> None:
        if check.reason.startswith("baseline_"):
            raise Stuck(f"Taban koşusu tamamlanamadı ({check.reason.removeprefix('baseline_')}): deponun testleri değişiklik olmadan da koşmuyor.", "infra")

    @staticmethod
    def _first_against(report: GateReport) -> Check | None:
        """The first check that an agent's change did not pass, or None."""
        against = next((check for check in report.checks if check.id == report.first_failed), None)
        if against is None and (removed := [name for check in report.checks for name in check.details.get("removed_by_test_patch", [])]):
            # The gate lists these and does not hold them against a maintainer's patch. An agent adds tests, it does not take any away.
            against = Check("no_regressions", "fail", "removed_tests", {"removed": removed})
        return against

    def _put_to_the_gate(self, run: _Run, attempt: int, summary: str) -> Check | None:
        """What stands against the change as it is now, or None when it may be handed over."""
        if run.first_fix_patch is None:
            run.first_fix_patch = run.fix_patch
            self.store.add(run.job.id, "system", "patch", {"kind": "first_fix", "diff": run.fix_patch})
        self._state(run, "gating")
        report = self.rt.gate.evaluate(run.recipe, run.job.base_commit, run.test_patch, run.fix_patch)
        run.gate = report.to_json()
        self.store.add(run.job.id, "gate", "gate", {"stage": "full", "report": run.gate, "attempt": attempt, "diff": run.fix_patch,
                                                     "summary": summary})
        against = self._first_against(report)
        if against is not None:
            self._base_has_to_run(against)
        if run.first_gate is None:
            verdict = "pass" if against is None else "error" if against.status == "error" else "fail"
            run.first_gate = {"verdict": verdict, "check": against.id if against else None, "reason": against.reason if against else ""}
        return against

    def _take_test(self, run: _Run, test_patch: str, repro: list[str], *, revised: bool = False) -> None:
        run.test_patch, run.repro_tests = test_patch, repro
        run.test_files = sorted(f.path for f in patch_files(test_patch))
        run.tree.checkpoint()  # from here on the tree's diff is the coder's change alone
        self.store.add(run.job.id, "system", "patch", {"kind": "test", "diff": test_patch, "files": run.test_files, **({"revised": True} if revised else {})})

    def _dispute(self, run: _Run, objection: str) -> str:
        """The coder says a test is wrong. The test author looks again, and the coder is told what came of it."""
        run.disputed = True
        verdict, answer = self._question_the_tests(run, "kodlayıcının itirazı üzerine", dispute_prompt(
            statement=run.job.statement, objection=objection, test_files=run.test_files, repro_tests=run.repro_tests, notes=run.recipe.notes))
        self.store.add(run.job.id, "system", "dispute", {"objection": objection, "verdict": verdict, "answer": answer})
        return dispute_answer(verdict, answer, repro_tests=run.repro_tests, test_files=run.test_files)

    def _look_again(self, run: _Run, example: dict | None) -> str:
        """Once per job, the report's own example may object to the tests that the change has just passed the gate with.

        The gate shows that the fix fits the tests. When both read the report the wrong way round it sees nothing, and a reviewer
        that is the same model reads it the same way. What the example answers is no model's opinion.
        Returns what the coder has to know when the tests changed, "" when the change goes on to the review as it is.
        """
        if run.looked_again or not example or not stands_out(example):
            return ""
        run.looked_again = True
        self.store.add(run.job.id, "system", "note", {"code": "second_look"})
        answers = told_to_a_role(example)
        verdict, answer = self._question_the_tests(run, "kaydın örneği üzerine", look_again_prompt(
            statement=run.job.statement, answers=answers, test_files=run.test_files, repro_tests=run.repro_tests, notes=run.recipe.notes))
        self.store.add(run.job.id, "system", "dispute", {"by": "example", "objection": in_words(example["steps"]), "verdict": verdict, "answer": answer})
        return look_again_answer(answers, answer, repro_tests=run.repro_tests, test_files=run.test_files) if verdict == "changed" else ""

    def _question_the_tests(self, run: _Run, occasion: str, message: str) -> tuple[str, str]:
        """The test author looks at its tests again: "changed" or "kept", and its answer.

        It still sees no fix: what the coder has changed so far is taken out of the tree for the duration and
        put back afterwards. A changed test has to pass the gate's first check like the original did.
        """
        held = run.tree.diff()
        if held.strip():
            run.tree.apply(held, reverse=True)
            run.tree.forget_unsaved()  # reading the diff left the fix inside .git, and commands run on a copy that includes it
        self._state(run, "reproducing", occasion)
        verdict, answer, reason = "", "", ""
        for _ in range(self.limits.repro_attempts):
            answer = str(self._send(run, "test_author", message).get("explanation", ""))
            self._only_tests_changed(run)
            if not run.tree.changed_files():
                verdict = "kept"
                break
            test_patch = run.tree.diff(since_base=True)
            reason, details, repro = self._judge_test(run, test_patch)
            if not reason:
                self._take_test(run, test_patch, repro, revised=True)
                verdict = "changed"
                break
            message = repro_feedback(reason, details)
        self._close(run, "test_author")
        if not verdict:
            raise Stuck(f"{occasion[0].upper()}{occasion[1:]} test yazarı testi değiştirdi, ama kapı yeni testi "
                        f"{self.limits.repro_attempts} denemede kabul etmedi. Son neden: {reason}")
        if held.strip():
            run.tree.apply(held)
        return verdict, answer

    def _removed_tests(self, run: _Run, test_patch: str) -> list[str]:
        """Tests that existed before the test author's change and are gone after it.

        The gate does not hold a missing test against a fix when the test patch itself removed it, which is right for
        a maintainer's patch. An agent gets no such trust: it adds tests, it does not take any away.
        """
        recipe, base = run.recipe, run.job.base_commit
        changed = [f.path for f in patch_files(test_patch)]
        files = recipe.select_files(changed)
        if files is None:
            before = self.rt.baselines.get(recipe, base)
        else:
            files = [path for path in files if self.rt.cache.file_at(recipe, base, path) is not None]
            if not files:
                return []  # only new files: nothing that existed can be gone
            with temp_tree(self.rt.cache, recipe, base, self.rt.settings) as tree:
                before = self.rt.runner.run(recipe, tree, base, files=files, label="tests-at-base")
        with temp_tree(self.rt.cache, recipe, base, self.rt.settings) as tree:
            tree.apply(test_patch)
            after = self.rt.runner.run(recipe, tree, base, files=files, label="tests-only")
        if before.status != "completed" or after.status != "completed":
            self.store.add(run.job.id, "system", "note", {"code": "removed_tests_unknown", "before": before.status, "after": after.status})
            return []
        return sorted(set(before.results) - set(after.results))

    def _fix_until_the_gate_passes(self, run: _Run, feedback: str | None) -> str:
        """The coder's summary of the change that passed the gate."""
        recipe = run.recipe
        message = feedback or task_prompt("coder", statement=run.job.statement, plan=run.plan, repro_tests=run.repro_tests,
                                          test_files=run.test_files, notes=recipe.notes)
        why, attempt = "", 0
        while attempt < self.limits.fix_attempts:
            self._state(run, "fixing", f"{attempt + 1}. deneme" if attempt else "")
            result = self._ask(run, "coder", message)
            if result.stop == "disputed" and not run.disputed:
                message = self._dispute(run, str(result.submission["args"].get("reason", "")))
                continue  # an objection is not an attempt at the gate
            summary = str(self._handed_in("coder", result).get("summary", ""))
            attempt += 1
            touched = [path for path in run.tree.changed_files() if recipe.is_test_path(path)]
            if touched:
                raise Stuck(f"Kural atlatıldı: kodlayıcı test dosyalarını değiştirdi ({_names(touched)}). İş durduruldu.")
            run.fix_patch = run.tree.diff()
            against = self._put_to_the_gate(run, attempt, summary)
            if against is None:
                self.store.add(run.job.id, "system", "patch", {"kind": "fix", "diff": run.fix_patch})
                return summary
            if against.reason == "removed_tests":  # the tests are not the coder's to put back
                raise Stuck(f"Test değişikliği var olan testleri ortadan kaldırmış ({_names(against.details['removed'])}); kapının geçmesi bu yüzden sayılmadı.")
            why = f"{against.id}: {against.reason}"
            message = gate_feedback(run.gate)
        raise Stuck(f"Kodlayıcı {self.limits.fix_attempts} denemede kapıdan geçemedi. Son ret: {why}")

    def _review(self, run: _Run, round_no: int, example: dict | None) -> tuple[str, str]:
        self._state(run, "reviewing", f"{round_no}. tur" if round_no > 1 else "")
        self._close(run, "reviewer")  # each round is judged by eyes that have not seen the last one
        diff = f"{run.test_patch.rstrip()}\n{run.fix_patch}"
        answer = self._send(run, "reviewer", task_prompt("reviewer", statement=run.job.statement, diff=diff,
                                                         gate_summary=gate_summary(run.gate), notes=run.recipe.notes,
                                                         example=told_to_a_role(example) if example else ""))
        verdict, reasons = str(answer.get("verdict", "")), str(answer.get("reasons", ""))
        self.store.add(run.job.id, "reviewer", "review", {"round": round_no, "verdict": verdict, "reasons": reasons})
        return verdict, reasons

    def _play_the_example(self, run: _Run) -> dict | None:
        """Put what the report's own example did and does beside a change that the gate has passed, for whoever judges it next.

        It judges nothing itself, so it stops nothing either: an example that cannot be played is said to be so.
        """
        try:
            shown = before_and_after(self.rt, run.recipe, run.job.base_commit, run.job.statement, run.fix_patch)
        except (GitError, SandboxError, EnvError, OSError) as exc:
            shown = {"steps": [], "error": f"{type(exc).__name__}: {exc}"[:DETAIL_CHARS]}
        if shown is not None:
            self.store.add(run.job.id, "system", "example", shown)
        return shown

    # ------------------------------------------------------------ one agent on its own

    @staticmethod
    def _split(run: _Run) -> None:
        """The change of an agent that may write anything, taken apart into its tests and its fix."""
        changed = run.tree.changed_files()
        run.test_files = [path for path in changed if run.recipe.is_test_path(path)]
        run.test_patch = run.tree.diff(run.test_files)
        run.fix_patch = run.tree.diff([path for path in changed if path not in run.test_files])

    def _solo(self, run: _Run) -> None:
        gated = run.job.mode == "solo+gate"
        message = task_prompt("solo", statement=run.job.statement, notes=run.recipe.notes, ask_for_test=gated)
        passed: tuple[str, str] | None = None  # the change that went back to the agent for a second look
        why, attempt = "", 0
        while attempt < (self.limits.fix_attempts if gated else 1):
            attempt += 1
            self._state(run, "fixing", f"{attempt}. deneme" if attempt > 1 else "ikinci bakış" if passed else "")
            summary = str(self._send(run, "solo", message).get("summary", ""))
            self._split(run)
            stands = passed == (run.test_patch, run.fix_patch)  # the agent has looked again and stays with it: the gate's answer holds
            if (run.test_files or gated) and not stands:
                self.store.add(run.job.id, "system", "patch", {"kind": "test", "diff": run.test_patch, "files": run.test_files})
            against = self._put_to_the_gate(run, attempt, summary) if gated and not stands else None
            if against is None:
                example = self._play_the_example(run) if gated and not stands else None
                if example and stands_out(example) and passed is None:
                    self.store.add(run.job.id, "system", "note", {"code": "second_look"})
                    passed, message, attempt = (run.test_patch, run.fix_patch), second_look(told_to_a_role(example)), 0
                    continue
                run.first_fix_patch = run.first_fix_patch if gated else run.fix_patch
                self.store.add(run.job.id, "system", "patch", {"kind": "fix", "diff": run.fix_patch})
                run.detail = summary
                return
            why = f"{against.id}: {against.reason}"
            message = gate_feedback({"checks": [asdict(against)]}, alone=True, fixed=bool(run.fix_patch))
        raise Stuck(f"Tek ajan {self.limits.fix_attempts} denemede kapıdan geçemedi. Son ret: {why}")

    # ------------------------------------------------------------ a second model's test against the change that stands

    def _second_eye(self, run: _Run) -> None:
        """Have another model catch the bug without knowing of the change, and run its test against the change.

        The gate shows that a change passes the test that its own author's side wrote. Where both read the report the same
        wrong way nobody notices; another model may read it differently. Its fix is only there to prove its test and is
        thrown away. It never stops the job: whatever goes wrong here is told as "no answer".
        """
        self._state(run, "reviewing", "ikinci göz")
        started = time.monotonic()
        second: _Run | None = None
        found = {"verdict": "none", "tests": [], "failing": [], "test_diff": None, "log": "", "reason": ""}
        try:
            tree = Tree.create(self.rt.cache, run.recipe, run.job.base_commit, run.tree.path.parent / "second" / "tree")
            second = _Run(run.job, run.recipe, tree, usage=run.usage)
            self._catch_the_bug_again(second)
            found.update(tests=second.repro_tests, test_diff=second.test_patch)
            found.update(self._hold_against(second, run.fix_patch))
        except Stuck as stop:
            found["reason"] = str(stop)
        except Exception as exc:  # anything at all: the change stands without this look, and a warning must not cost the owner the job
            found["reason"] = f"{type(exc).__name__}: {exc}"
        finally:
            for role_id in list(second.sessions if second else ()):
                self._close(second, role_id)
            shutil.rmtree(run.tree.path.parent / "second", ignore_errors=True)
        found["reason"] = found["reason"][:DETAIL_CHARS]
        self.store.add(run.job.id, "second", "second_eye", {"model": self.second_model, **found, "seconds": round(time.monotonic() - started, 2)})

    def _catch_the_bug_again(self, second: _Run) -> None:
        """A test that the gate accepts, from an agent that was given the report and nothing else."""
        message, why = task_prompt("second", statement=second.job.statement, notes=second.recipe.notes, ask_for_test=True), ""
        for attempt in range(1, self.limits.fix_attempts + 1):
            self._send(second, "second", message)
            self._split(second)
            report = self.rt.gate.evaluate(second.recipe, second.job.base_commit, second.test_patch, second.fix_patch)
            self.store.add(second.job.id, "second", "second_gate", {"attempt": attempt, "report": report.to_json()})
            against = self._first_against(report)
            if against is None:
                second.repro_tests = report.repro_tests
                return
            why = f"{against.id}: {against.reason}"
            message = gate_feedback({"checks": [asdict(against)]}, alone=True, fixed=bool(second.fix_patch))
        raise Stuck(f"İkinci göz {self.limits.fix_attempts} denemede kendi testiyle kapıdan geçemedi. Son ret: {why}")

    def _hold_against(self, second: _Run, fix_patch: str) -> dict:
        """What the second model's tests say about the change. Only a test that fails twice in a row objects."""
        failing, last = self._tests_not_passed(second, fix_patch, "second-eye-1")
        if failing:
            again, last = self._tests_not_passed(second, fix_patch, "second-eye-2")
            failing = [name for name in failing if name in again]
        if failing:
            return {"verdict": "objects", "failing": failing, "log": last.log_tail}
        return {"verdict": "agrees"}

    def _tests_not_passed(self, second: _Run, fix_patch: str, label: str) -> tuple[list[str], TestRun]:
        recipe, base = second.recipe, second.job.base_commit
        files = recipe.select_files(second.test_files)
        with temp_tree(self.rt.cache, recipe, base, self.rt.settings) as tree:
            tree.apply(second.test_patch)
            tree.apply(fix_patch)
            done = self.rt.runner.run(recipe, tree, base, files=files, label=label)
        if done.status != "completed":
            raise Stuck(f"İkinci gözün testi bu değişiklikle koşarken koşu tamamlanmadı ({done.status}).")
        failing = [name for name in second.repro_tests if name in done.failed]
        if not failing and (silent := [name for name in second.repro_tests if name not in done.passed]):
            raise Stuck(f"İkinci gözün testi bu değişiklikle sonuç vermedi ({_names(silent)}).")
        return failing, done
