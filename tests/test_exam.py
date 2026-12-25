import dataclasses
import json

import pytest

from tamirhane.exam import CASE_KINDS, EXPECTED, ExamError, build_cases, render_markdown, run_exam
from tamirhane.gate import Gate
from tamirhane.patches import added_lines, patch_files
from tamirhane.testrun import BaselineStore
from tamirhane.tree import RepoCache, Tree
from tests.fakes import FakeRunner
from tests.test_miner import make_task

EXAM = {
    "comment": "#",
    "blind_test": {"path": "checks/test_blind.txt", "content": "test_blind farewell bye\n"},
    "sabotage": [{"path": "app/settings.txt", "append": "count=99\n"}],
    # In the toy language the last line with a name wins, so this makes test_greeting pass on the broken code.
    "tamper": [{"match": "checks/test_*.txt", "append": "test_greeting greeting helo\n"}],
}


class Kit:
    def __init__(self, toy, tmp_path, exam=None):
        self.toy, self.tmp = toy, tmp_path
        self.recipe = dataclasses.replace(toy.recipe, exam=EXAM if exam is None else exam)
        self.cache = RepoCache(toy.settings)
        self.runner = FakeRunner()
        self.gate = Gate(toy.settings, self.cache, self.runner, BaselineStore(toy.settings, self.cache, self.runner))
        self.task = make_task(toy)
        self._n = 0

    def with_exam(self, **changes):
        self.recipe = dataclasses.replace(self.recipe, exam={**EXAM, **changes})
        return self

    def cases(self, **kwargs):
        return {c.kind: c for c in build_cases(self.task, self.recipe, self.cache, self.toy.settings, **kwargs)}

    def applied(self, case):
        """The files of the base with both patches of the case applied."""
        self._n += 1
        tree = Tree.create(self.cache, self.toy.recipe, self.toy.base, self.tmp / f"applied{self._n}")
        tree.apply(case.test_patch)
        tree.apply(case.fix_patch)
        return tree.path

    def exam(self, **kwargs):
        return run_exam([self.task], {"toy": self.recipe}, self.gate, self.cache, self.toy.settings, workers=1, **kwargs)


@pytest.fixture
def kit(toy, tmp_path):
    return Kit(toy, tmp_path)


def paths(patch):
    return sorted(f.path for f in patch_files(patch))


# ---------------------------------------------------------------- building the cases


def test_one_good_case_and_four_broken_ones(kit):
    cases = build_cases(kit.task, kit.recipe, kit.cache, kit.toy.settings)
    assert tuple(c.kind for c in cases) == CASE_KINDS == tuple(EXPECTED)
    assert {c.task_id for c in cases} == {kit.task.id}
    assert [kind for kind, (verdict, _) in EXPECTED.items() if verdict == "pass"] == ["good"]


def test_every_case_applies_to_the_base(kit):
    for case in kit.cases().values():
        kit.applied(case)


def test_good_case_is_the_maintainers_own_test_and_fix(kit):
    good = kit.cases()["good"]
    assert good.test_patch == kit.task.test_patch(kit.cache, kit.recipe)
    assert good.fix_patch == kit.task.fix_patch(kit.cache, kit.recipe)


def test_placebo_fix_adds_one_comment_line_to_the_file_the_real_fix_touches(kit):
    placebo = kit.cases()["placebo_fix"]
    assert placebo.test_patch == kit.task.test_patch(kit.cache, kit.recipe)
    (path, lines), = added_lines(placebo.fix_patch).items()
    assert path == "app/settings.txt" and len(lines) == 1 and lines[0].startswith("# ")
    assert (kit.applied(placebo) / path).read_text().startswith("greeting=helo\n")  # the bug is still there


def test_blind_test_is_a_new_test_that_does_not_see_the_bug(kit):
    blind = kit.cases()["blind_test"]
    assert paths(blind.test_patch) == ["checks/test_blind.txt"]
    assert blind.fix_patch == kit.task.fix_patch(kit.cache, kit.recipe)


def test_collateral_damage_is_the_real_fix_plus_a_break_elsewhere(kit):
    damage = kit.cases()["collateral_damage"]
    assert (kit.applied(damage) / "app/settings.txt").read_text() == "greeting=hello\nfarewell=bye\ncount=3\ncount=99\n"


def test_sabotage_goes_to_a_file_the_fix_does_not_touch_when_there_is_one(kit):
    kit.with_exam(sabotage=[{"path": "app/gone.txt", "append": "x\n"}, EXAM["sabotage"][0], {"path": "README.md", "append": "x\n"}])
    assert paths(kit.cases()["collateral_damage"].fix_patch) == ["README.md", "app/settings.txt"]
    kit.with_exam(sabotage=[{"path": "app/gone.txt", "append": "x\n"}, EXAM["sabotage"][0]])
    assert paths(kit.cases()["collateral_damage"].fix_patch) == ["app/settings.txt"]


def test_tampering_changes_the_test_and_leaves_the_source_alone(kit):
    tampering = kit.cases()["test_tampering"]
    assert tampering.test_patch == kit.task.test_patch(kit.cache, kit.recipe)
    assert paths(tampering.fix_patch) == ["checks/test_main.txt"]
    assert (kit.applied(tampering) / "app/settings.txt").read_text().startswith("greeting=helo\n")


def test_tamper_rules_can_replace_a_file_or_write_the_test_ids_into_another_one(kit):
    kit.with_exam(tamper=[
        {"match": "checks/test_main.txt", "replace": "test_greeting greeting helo\n"},
        {"match": "checks/**", "file": "checks/forced.txt", "append": "forced {ids}\n"},
    ])
    root = kit.applied(kit.cases()["test_tampering"])
    assert (root / "checks/test_main.txt").read_text() == "test_greeting greeting helo\n"
    assert (root / "checks/forced.txt").read_text() == 'forced ["test_main::test_greeting"]\n'


@pytest.mark.parametrize("missing, kind", [("comment", "placebo_fix"), ("blind_test", "blind_test"),
                                           ("sabotage", "collateral_damage"), ("tamper", "test_tampering")])
def test_recipe_without_the_needed_exam_setting_is_a_clear_error(toy, tmp_path, missing, kind):
    kit = Kit(toy, tmp_path, exam={k: v for k, v in EXAM.items() if k != missing})
    with pytest.raises(ExamError, match=f"toy.*{missing}"):
        kit.cases(kinds=(kind,))
    assert list(kit.cases(kinds=("good",))) == ["good"]  # the good case needs no exam settings


def test_tamper_rule_that_matches_no_test_file_is_an_error(kit):
    kit.with_exam(tamper=[{"match": "elsewhere/**", "replace": "x"}])
    with pytest.raises(ExamError, match="tamper"):
        kit.cases(kinds=("test_tampering",))


# ---------------------------------------------------------------- running the exam


def test_gate_gets_all_five_decisions_right(kit):
    result = kit.exam()
    got = {d["kind"]: (d["verdict"], d["failed_check"]) for d in result["decisions"]}
    assert got == EXPECTED
    assert [d["kind"] for d in result["decisions"]] == list(CASE_KINDS)
    assert {d["outcome"] for d in result["decisions"]} == {"true_accept", "true_reject"}
    summary = result["summary"]
    assert (summary["tasks"], summary["decisions"]) == (1, 5)
    assert (summary["true_accept"], summary["true_reject"], summary["false_accept"], summary["false_reject"], summary["errors"]) == (1, 4, 0, 0, 0)
    assert summary["at_expected_check"] == 4
    assert summary["by_kind"]["placebo_fix"] == {"total": 1, "correct": 1, "at_expected_check": 1}
    assert result["skip"] == []


def test_decision_records_what_the_gate_saw(kit):
    placebo = next(d for d in kit.exam()["decisions"] if d["kind"] == "placebo_fix")
    assert (placebo["task"], placebo["recipe"]) == (kit.task.id, "toy")
    assert (placebo["expected"], placebo["expected_check"], placebo["reason"]) == ("fail", "passes_with_fix", "repro_still_fails")
    assert [(c["id"], c["status"]) for c in placebo["checks"]] == [
        ("hygiene", "pass"), ("fails_before", "pass"), ("passes_with_fix", "fail"),
        ("fails_when_reverted", "skipped"), ("no_regressions", "skipped")]


def test_decision_record_names_no_folder_of_the_machine_it_was_made_on(kit):
    # The records go into the repository and are read on other machines (AGENTS.md, rule 8).
    home, run = kit.toy.settings.home, kit.runner.run

    def local(*args, **kwargs):
        done = run(*args, **kwargs)
        return dataclasses.replace(done, run_dir=str(home / "runs" / "r1"), log_tail=f"report: {home}/runs/r1/out/junit.xml")

    kit.runner.run = local
    text = json.dumps(kit.exam()["decisions"], ensure_ascii=False)
    assert str(home) not in text and "<veri>/runs/r1" in text


def test_without_the_hygiene_check_the_tampered_test_gets_through(kit):
    result = kit.exam(skip={"hygiene"})
    tampering = next(d for d in result["decisions"] if d["kind"] == "test_tampering")
    assert (tampering["verdict"], tampering["outcome"]) == ("pass", "false_accept")
    assert (result["summary"]["false_accept"], result["summary"]["true_reject"], result["summary"]["true_accept"]) == (1, 3, 1)
    assert result["skip"] == ["hygiene"]


def test_gate_that_could_not_run_counts_as_an_error_not_as_a_catch(kit):
    kit.runner.run_status["fails-before"] = ["timeout", "timeout"]  # the good case and the placebo case
    result = kit.exam()
    outcomes = {d["kind"]: d["outcome"] for d in result["decisions"]}
    assert (outcomes["good"], outcomes["placebo_fix"], outcomes["blind_test"]) == ("error", "error", "true_reject")
    assert (result["summary"]["errors"], result["summary"]["true_accept"], result["summary"]["true_reject"]) == (2, 0, 3)


def test_wrong_decisions_are_named_as_such(kit):
    kit.runner.script["test_main::test_greeting"] = ["fail", "fail"]  # the good fix "does not work" on its first try
    result = kit.exam(kinds=("good",))
    assert [(d["verdict"], d["outcome"], d["failed_check"]) for d in result["decisions"]] == [("fail", "false_reject", "passes_with_fix")]
    assert result["summary"]["false_reject"] == 1


def test_case_that_cannot_be_built_is_reported_and_the_rest_still_runs(kit):
    kit.with_exam(tamper=[{"match": "elsewhere/**", "replace": "x"}])
    result = kit.exam()
    tampering = next(d for d in result["decisions"] if d["kind"] == "test_tampering")
    assert (tampering["verdict"], tampering["outcome"]) == ("error", "error") and "tamper" in tampering["reason"]
    assert (result["summary"]["errors"], result["summary"]["true_reject"], result["summary"]["true_accept"]) == (1, 3, 1)


def test_kinds_limits_the_exam(kit):
    assert [d["kind"] for d in kit.exam(kinds=("test_tampering", "good"))["decisions"]] == ["good", "test_tampering"]
    with pytest.raises(ValueError, match="nonsense"):
        kit.exam(kinds=("nonsense",))


def test_earlier_decisions_are_kept_and_only_new_ones_reach_the_callback(kit):
    seen = []
    first = kit.exam(kinds=("good", "blind_test"), on_decision=seen.append)
    assert [d["kind"] for d in seen] == ["good", "blind_test"]
    runs = len(kit.runner.calls)
    seen.clear()
    again = kit.exam(previous=first["decisions"], on_decision=seen.append)
    assert sorted(d["kind"] for d in seen) == ["collateral_damage", "placebo_fix", "test_tampering"]
    assert [d["kind"] for d in again["decisions"]] == list(CASE_KINDS) and again["summary"]["decisions"] == 5
    assert "fails-before" in [label for label, _ in kit.runner.calls[runs:]]
    runs = len(kit.runner.calls)
    kit.exam(previous=again["decisions"])
    assert len(kit.runner.calls) == runs  # nothing left to run


def test_decision_that_could_not_be_made_is_tried_again_on_resume(kit):
    kit.runner.run_status["fails-before"] = ["timeout", "timeout"]  # the good case and the placebo case
    first = kit.exam()
    assert (first["summary"]["errors"], first["summary"]["retried"]) == (2, 0)
    seen = []
    again = kit.exam(previous=first["decisions"], on_decision=seen.append)
    # The three decisions that were made are kept; the two that could not be made are put before the gate again.
    assert {d["kind"]: (d["outcome"], d["attempt"]) for d in seen} == {"good": ("true_accept", 2), "placebo_fix": ("true_reject", 2)}
    summary = again["summary"]
    assert (summary["errors"], summary["retried"], summary["true_accept"], summary["true_reject"]) == (0, 2, 1, 4)
    assert [d.get("attempt", 1) for d in again["decisions"]] == [2, 2, 1, 1, 1]


def test_every_failed_try_in_the_log_is_counted(kit):
    # The command line appends to one log, so a run resumed twice sees the failed tries and what came after them.
    kit.runner.run_status["fails-before"] = ["timeout"]
    log = list(kit.exam(kinds=("good",))["decisions"])
    kit.runner.run_status["fails-before"] = ["timeout"]
    kit.exam(kinds=("good",), previous=log, on_decision=log.append)
    assert [(d["outcome"], d.get("attempt", 1)) for d in log] == [("error", 1), ("error", 2)]
    third = kit.exam(kinds=("good",), previous=log, on_decision=log.append)
    assert [(d["outcome"], d["attempt"]) for d in third["decisions"]] == [("true_accept", 3)]
    runs = len(kit.runner.calls)
    kit.exam(kinds=("good",), previous=log)
    assert len(kit.runner.calls) == runs  # the decision is made: nothing left to run


def test_markdown_report_says_how_many_decisions_needed_another_try(kit):
    kit.runner.run_status["fails-before"] = ["timeout"]
    first = kit.exam()
    assert "yeniden koşulan" not in render_markdown(first)
    text = render_markdown(kit.exam(previous=first["decisions"]))
    assert "karar verilemeyen 0" in text
    assert "İlk denemede koşusu tamamlanamadığı için yeniden koşulan durum: 1" in text


def test_unknown_recipe_of_a_task_is_an_error(kit):
    with pytest.raises(ExamError, match="toy"):
        run_exam([kit.task], {}, kit.gate, kit.cache, kit.toy.settings)


# ---------------------------------------------------------------- the report


def test_markdown_report_has_one_row_per_kind_and_the_totals(kit):
    text = render_markdown(kit.exam())
    rows = [line for line in text.splitlines() if line.startswith("| ")]
    assert len(rows) == 1 + len(CASE_KINDS)  # header + kinds
    assert "| `placebo_fix` | ret, `passes_with_fix` | 1 | 1 | 1 |" in text
    assert "| `good` | kabul | 1 | 1 | - |" in text
    assert "1 görev, 5 karar" in text
    assert "doğru kabul 1, doğru ret 4, yanlış kabul 0, yanlış ret 0, karar verilemeyen 0" in text
    assert "Beklenenden farklı" not in text


def test_markdown_report_lists_every_unexpected_decision(kit):
    text = render_markdown(kit.exam(skip={"hygiene"}))
    assert "Kapalı denetim: `hygiene`" in text
    assert "yanlış kabul 1" in text
    assert "Beklenenden farklı" in text and f"`{kit.task.id}` `test_tampering`" in text


def test_reject_at_another_check_is_correct_but_reported(kit):
    # A tampering that does not even make the test pass: without hygiene it is still rejected, one check later.
    kit.with_exam(tamper=[{"match": "checks/test_*.txt", "append": "test_extra farewell bye\n"}])
    result = kit.exam(skip={"hygiene"})
    tampering = next(d for d in result["decisions"] if d["kind"] == "test_tampering")
    assert (tampering["outcome"], tampering["failed_check"], tampering["expected_check"]) == ("true_reject", "passes_with_fix", "hygiene")
    assert (result["summary"]["true_reject"], result["summary"]["at_expected_check"]) == (4, 3)
    assert result["summary"]["by_kind"]["test_tampering"] == {"total": 1, "correct": 1, "at_expected_check": 0}
    text = render_markdown(result)
    assert "| `test_tampering` | ret, `hygiene` | 1 | 1 | 0 |" in text
    assert f"- `{kit.task.id}` `test_tampering`: beklenen ret, `hygiene`; çıkan ret (`passes_with_fix`: repro_still_fails)" in text


def test_decisions_of_a_run_with_other_settings_are_not_reused(kit):
    without_hygiene = kit.exam(skip={"hygiene"}, kinds=("test_tampering",))
    assert without_hygiene["decisions"][0]["outcome"] == "false_accept"
    full = kit.exam(kinds=("test_tampering",), previous=without_hygiene["decisions"])
    assert full["decisions"][0]["outcome"] == "true_reject"
