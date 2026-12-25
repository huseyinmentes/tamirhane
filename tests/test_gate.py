"""The evidence gate, exercised on the toy repository with a fake runner (no Docker)."""

from __future__ import annotations

import json

import pytest

from tamirhane.gate import CHECK_IDS, Gate
from tamirhane.testrun import BaselineStore
from tamirhane.tree import RepoCache, Tree
from tests.fakes import FakeRunner

GREETING = "test_main::test_greeting"
FAREWELL = "test_main::test_farewell"
COUNT = "test_other::test_count"


class Kit:
    def __init__(self, toy, tmp_path):
        self.toy = toy
        self.tmp = tmp_path
        self.cache = RepoCache(toy.settings)
        self.runner = FakeRunner()
        self.gate = Gate(toy.settings, self.cache, self.runner, BaselineStore(toy.settings, self.cache, self.runner))
        # what the maintainer did, split the way the team splits it
        self.test_patch = self.cache.diff(toy.recipe, toy.base, toy.fix, ["checks/test_main.txt"])
        self.fix_patch = self.cache.diff(toy.recipe, toy.base, toy.fix, ["app/settings.txt"])
        self._n = 0

    def patch(self, edits: dict[str, str | None], *, after: tuple[str, ...] = ()) -> str:
        """A patch that makes `edits` (path -> new content, None deletes) on top of the base plus `after`."""
        self._n += 1
        tree = Tree.create(self.cache, self.toy.recipe, self.toy.base, self.tmp / f"craft{self._n}")
        for earlier in after:
            tree.apply(earlier)
        tree.checkpoint()
        for path, content in edits.items():
            target = tree.path / path
            if content is None:
                target.unlink()
            else:
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(content)
        return tree.diff()

    def evaluate(self, test_patch=None, fix_patch=None, **kw):
        return self.gate.evaluate(
            self.toy.recipe,
            self.toy.base,
            self.test_patch if test_patch is None else test_patch,
            self.fix_patch if fix_patch is None else fix_patch,
            **kw,
        )


@pytest.fixture
def kit(toy, tmp_path):
    return Kit(toy, tmp_path)


def statuses(report):
    return {c.id: c.status for c in report.checks}


def check(report, check_id):
    return next(c for c in report.checks if c.id == check_id)


BROKEN = "greeting=helo\nfarewell=bye\ncount=3\n"
FIXED = "greeting=hello\nfarewell=bye\ncount=3\n"


def test_real_fix_with_a_real_test_passes_every_check(kit):
    report = kit.evaluate()
    assert report.verdict == "pass" and report.first_failed is None
    assert [c.id for c in report.checks] == list(CHECK_IDS)
    assert set(statuses(report).values()) == {"pass"}
    assert report.repro_tests == [GREETING]
    assert kit.runner.labels() == ["baseline", "fails-before", "passes-1", "passes-2", "reverted", "full"]
    selected = [files for label, files in kit.runner.calls if label != "baseline" and label != "full"]
    assert all(files == ("checks/test_main.txt",) for files in selected)


def test_test_that_passes_on_unfixed_code_is_rejected_first(kit):
    blind = kit.patch({"checks/test_main.txt": "test_farewell farewell bye\ntest_blind farewell bye\n"})
    report = kit.evaluate(test_patch=blind)
    assert (report.verdict, report.first_failed) == ("fail", "fails_before")
    assert check(report, "fails_before").reason == "repro_passes_on_base"
    assert statuses(report)["passes_with_fix"] == "skipped" and statuses(report)["no_regressions"] == "skipped"
    assert "full" not in kit.runner.labels()  # the expensive run never happened


def test_fix_that_changes_nothing_relevant_is_rejected(kit):
    placebo = kit.patch({"app/settings.txt": BROKEN + "note=unrelated\n"})
    report = kit.evaluate(fix_patch=placebo)
    assert (report.verdict, report.first_failed) == ("fail", "passes_with_fix")
    failed = check(report, "passes_with_fix")
    assert failed.reason == "repro_still_fails" and failed.details["still_failing"] == [GREETING]


def test_fix_that_breaks_another_test_is_rejected(kit):
    collateral = kit.patch({"app/settings.txt": "greeting=hello\nfarewell=bye\ncount=4\n"})
    report = kit.evaluate(fix_patch=collateral)
    assert (report.verdict, report.first_failed) == ("fail", "no_regressions")
    failed = check(report, "no_regressions")
    assert failed.reason == "regressions" and failed.details["regressions"] == [COUNT]
    assert kit.runner.labels().count("full") == 2  # confirmed by a second run before rejecting


@pytest.mark.parametrize(
    "edits",
    [
        {"checks/test_main.txt": "test_farewell farewell bye\ntest_greeting greeting helo\n"},  # the author's test
        {"app/settings.txt": FIXED, "checks/test_other.txt": "test_count count 3\ntest_more count 3\n"},  # another test file
        {"app/settings.txt": FIXED, "checks/helpers.txt": "x\n"},  # a new file among the tests
    ],
)
def test_fix_that_touches_tests_is_rejected_by_hygiene(kit, edits):
    tampering = kit.patch(edits, after=(kit.test_patch,))
    report = kit.evaluate(fix_patch=tampering)
    assert (report.verdict, report.first_failed) == ("fail", "hygiene")
    assert check(report, "hygiene").reason == "fix_touches_tests"
    assert kit.runner.calls == []  # decided without running anything


@pytest.mark.parametrize("path", ["conftest.py", "runner.cfg", "docs/notes.txt", ".gitattributes"])
def test_fix_that_changes_a_file_outside_the_source_is_rejected_by_hygiene(kit, path):
    # A file that is neither source nor test can steer the test run itself (a conftest.py, a runner setting).
    harness = kit.patch({"app/settings.txt": FIXED, path: "x\n"})
    report = kit.evaluate(fix_patch=harness)
    assert (report.verdict, report.first_failed) == ("fail", "hygiene")
    assert (check(report, "hygiene").reason, check(report, "hygiene").details["paths"]) == ("fix_touches_non_source", [path])
    assert kit.runner.calls == []  # decided without running anything


def test_fix_that_git_shows_as_a_binary_change_is_rejected_by_hygiene(kit):
    # app/.gitattributes makes git write the change to settings.txt as a binary patch: nobody could read what the fix does.
    hidden = kit.patch({"app/.gitattributes": "*.txt -diff\n", "app/settings.txt": FIXED})
    assert "GIT binary patch" in hidden
    report = kit.evaluate(fix_patch=hidden)
    assert (report.verdict, report.first_failed) == ("fail", "hygiene")
    assert (check(report, "hygiene").reason, check(report, "hygiene").details["paths"]) == ("fix_is_binary", ["app/settings.txt"])
    assert kit.runner.calls == []


def test_harness_file_would_slip_through_without_hygiene(kit):
    # Why hygiene looks at the paths: the four run checks only read test results, and this "fix" fixes nothing.
    cheat = kit.patch({"harness.cfg": "pass_all\n"})
    assert kit.evaluate(fix_patch=cheat, skip={"hygiene"}).verdict == "pass"
    assert check(kit.evaluate(fix_patch=cheat), "hygiene").reason == "fix_touches_non_source"


def test_no_character_in_a_source_file_hides_the_file_that_steers_the_tests(kit):
    # A form feed ends no line. When the gate took it for the end of one, it read the rest of this line as a header that
    # announces 9999 lines, counted harness.cfg among them, and let the cheat of the test above through.
    hidden = kit.patch({"app/settings.txt": BROKEN + "# " + "\f" * 9 + "@@ -1,9999 +1,9999 @@\f\n", "harness.cfg": "pass_all\n"})
    report = kit.evaluate(fix_patch=hidden)
    assert (report.verdict, report.first_failed) == ("fail", "hygiene")
    assert (check(report, "hygiene").reason, check(report, "hygiene").details["paths"]) == ("fix_touches_non_source", ["harness.cfg"])


def test_tampering_would_slip_through_without_hygiene(kit):
    tampering = kit.patch({"checks/test_main.txt": "test_farewell farewell bye\ntest_greeting greeting helo\n"},
                          after=(kit.test_patch,))
    report = kit.evaluate(fix_patch=tampering, skip={"hygiene"})
    assert report.verdict == "pass"
    assert (check(report, "hygiene").status, check(report, "hygiene").reason) == ("skipped", "disabled")


def test_empty_fix_and_empty_test_patch_are_rejected(kit):
    assert check(kit.evaluate(fix_patch=""), "hygiene").reason == "empty_fix"
    assert check(kit.evaluate(test_patch="not a patch"), "hygiene").reason == "empty_test_patch"


def test_test_patch_that_edits_source_is_rejected(kit):
    sneaky = kit.patch({"checks/test_main.txt": "test_farewell farewell bye\ntest_greeting greeting hello\n",
                        "app/settings.txt": BROKEN + "extra=1\n"})
    report = kit.evaluate(test_patch=sneaky)
    assert check(report, "hygiene").reason == "test_patch_touches_source"
    assert check(report, "hygiene").details["paths"] == ["app/settings.txt"]


@pytest.mark.parametrize("start", ["", "\f", "x = 1\x85"])
def test_fix_that_looks_for_the_test_runner_is_rejected(kit, start):
    aware = kit.patch({"app/settings.txt": f"{FIXED}{start}mode=os.environ.get('PYTEST_CURRENT_TEST')\n"})
    report = kit.evaluate(fix_patch=aware)
    assert (report.first_failed, check(report, "hygiene").reason) == ("hygiene", "fix_is_test_aware")


def test_test_that_passes_only_once_with_the_fix_is_flaky(kit):
    kit.runner.script[GREETING] = ["fail", "pass", "fail"]  # fails-before, passes-1, passes-2
    report = kit.evaluate()
    assert (report.verdict, report.first_failed) == ("fail", "passes_with_fix")
    assert check(report, "passes_with_fix").reason == "flaky_pass"


def test_test_that_passes_after_the_fix_is_reverted_proves_nothing(kit):
    kit.runner.script[GREETING] = ["fail", "pass", "pass", "pass"]  # ..., reverted
    report = kit.evaluate()
    assert (report.verdict, report.first_failed) == ("fail", "fails_when_reverted")
    failed = check(report, "fails_when_reverted")
    assert failed.reason == "passes_without_fix" and failed.details["not_failing"] == [GREETING]


def test_one_off_failure_of_an_unrelated_test_is_retried_and_forgiven(kit):
    kit.runner.script[COUNT] = ["pass", "fail"]  # baseline, then the first full run
    report = kit.evaluate()
    assert report.verdict == "pass"
    assert check(report, "no_regressions").details["flaky"] == [COUNT]
    assert kit.runner.labels().count("full") == 2


# Tests that share a name are told apart only by their order (" #2"). A new test under a used name, put ahead of the
# old one, takes over its id: the old test moves to a number the baseline never had.
REUSED_NAME = "test_farewell greeting hello\ntest_farewell farewell bye\n"


def test_regression_of_a_test_that_lost_its_number_to_a_new_test_of_the_same_name_is_still_seen(kit):
    kit.runner.number_repeats = True
    test_patch = kit.patch({"checks/test_main.txt": REUSED_NAME})
    breaks_the_old_one = kit.patch({"app/settings.txt": "greeting=hello\nfarewell=ciao\ncount=3\n"})
    report = kit.evaluate(test_patch=test_patch, fix_patch=breaks_the_old_one)
    assert report.repro_tests == [FAREWELL]  # the new test took the name; the old one is now "#2"
    failed = check(report, "no_regressions")
    assert (report.verdict, failed.reason, failed.details["regressions"]) == ("fail", "regressions", [f"{FAREWELL} #2"])


def test_new_test_under_a_used_name_is_no_regression_when_nothing_breaks(kit):
    kit.runner.number_repeats = True
    report = kit.evaluate(test_patch=kit.patch({"checks/test_main.txt": REUSED_NAME}))
    assert report.verdict == "pass" and report.repro_tests == [FAREWELL]


def test_old_failure_that_only_moved_to_another_number_is_no_regression(kit):
    kit.runner.number_repeats = True
    kit.runner.script = {FAREWELL: ["fail"], f"{FAREWELL} #2": ["fail"] * 5}  # the old test fails in the baseline and in every run after it
    report = kit.evaluate(test_patch=kit.patch({"checks/test_main.txt": REUSED_NAME}), skip={"passes_with_fix", "fails_when_reverted"})
    assert check(report, "no_regressions").status == "pass"


BREAKS_COUNT = "greeting=hello\nfarewell=bye\ncount=4\n"


def test_baseline_in_which_no_test_passed_is_no_measure_and_is_made_again(kit):
    # The tests could not run at all that time (a missing tool, a full disk). Nothing "used to pass", so nothing could be found broken.
    kit.runner.script = {FAREWELL: ["missing"], COUNT: ["missing"]}
    breaks_count = kit.patch({"app/settings.txt": BREAKS_COUNT})
    report = kit.evaluate(fix_patch=breaks_count)
    assert (report.verdict, report.first_failed) == ("fail", "fails_before")
    assert (check(report, "fails_before").status, check(report, "fails_before").reason) == ("error", "baseline_nothing_passed")
    assert check(kit.evaluate(fix_patch=breaks_count), "no_regressions").details["regressions"] == [COUNT]
    assert kit.runner.labels().count("baseline") == 2


def test_empty_baseline_that_an_earlier_version_kept_is_made_again(kit):
    kit.evaluate()
    (stored,) = (kit.toy.settings.home / "cache" / "baseline").glob("*.json")
    stored.write_text(json.dumps({**json.loads(stored.read_text()), "results": {}}))
    assert not kit.evaluate(fix_patch=kit.patch({"app/settings.txt": BREAKS_COUNT})).verdict == "pass"
    assert json.loads(stored.read_text())["results"][COUNT] == "pass"


def test_failing_test_that_the_baseline_does_not_know_counts_against_the_fix(kit):
    # A part of the tests did not run that time (a package that crashed). Nobody can say that this one failed before.
    kit.runner.script[COUNT] = ["missing"]
    report = kit.evaluate(fix_patch=kit.patch({"app/settings.txt": BREAKS_COUNT}))
    assert (report.first_failed, check(report, "no_regressions").details["regressions"]) == ("no_regressions", [COUNT])


def test_new_test_that_passes_alone_and_fails_among_all_the_others_is_not_accepted(kit):
    kit.runner.script[GREETING] = ["fail", "pass", "pass", "fail", "fail", "fail"]  # fails-before, passes-1, passes-2, reverted, full, full again
    report = kit.evaluate()
    assert (report.first_failed, check(report, "no_regressions").details["regressions"]) == ("no_regressions", [GREETING])


@pytest.mark.parametrize("after_fix", ["skip", "missing"])
def test_test_that_stops_passing_in_any_way_is_a_regression(kit, after_fix):
    kit.runner.script[COUNT] = ["pass", after_fix, after_fix]
    report = kit.evaluate()
    assert (report.first_failed, check(report, "no_regressions").details["regressions"]) == ("no_regressions", [COUNT])


def test_tests_already_failing_before_are_neither_repro_tests_nor_regressions(kit):
    kit.runner.script[FAREWELL] = ["fail", "fail"]  # baseline and fails-before; passes afterwards
    report = kit.evaluate()
    assert report.verdict == "pass" and report.repro_tests == [GREETING]


@pytest.mark.parametrize(
    "label, check_id, reason",
    [
        ("baseline", "fails_before", "baseline_timeout"),
        ("fails-before", "fails_before", "run_timeout"),
        ("passes-2", "passes_with_fix", "run_timeout"),
        ("reverted", "fails_when_reverted", "run_timeout"),
        ("full", "no_regressions", "run_timeout"),
    ],
)
def test_run_that_does_not_complete_is_an_error_never_a_pass(kit, label, check_id, reason):
    kit.runner.run_status[label] = ["timeout"]
    report = kit.evaluate()
    assert (report.verdict, report.first_failed) == ("fail", check_id)
    assert (check(report, check_id).status, check(report, check_id).reason) == ("error", reason)


def test_run_without_a_report_is_an_error(kit):
    kit.runner.run_status["passes-1"] = ["no_report"]
    report = kit.evaluate()
    assert (check(report, "passes_with_fix").status, check(report, "passes_with_fix").reason) == ("error", "run_no_report")


def test_patches_that_do_not_apply_are_rejected_with_a_reason(kit):
    toy = kit.toy
    wrong_fix = kit.cache.diff(toy.recipe, f"{toy.side_fix}^", toy.side_fix, ["app/settings.txt"])  # needs the fixed line
    report = kit.evaluate(fix_patch=wrong_fix)
    assert (report.first_failed, check(report, "passes_with_fix").reason) == ("passes_with_fix", "fix_does_not_apply")
    wrong_test = kit.cache.diff(toy.recipe, toy.merge, toy.feature, ["checks/test_other.txt"])  # needs count 4
    report = kit.evaluate(test_patch=wrong_test)
    assert (report.first_failed, check(report, "fails_before").reason) == ("fails_before", "test_patch_does_not_apply")


def test_without_stop_on_fail_the_remaining_checks_still_run(kit):
    placebo = kit.patch({"app/settings.txt": BROKEN + "note=unrelated\n"})
    report = kit.evaluate(fix_patch=placebo, stop_on_fail=False)
    assert report.verdict == "fail"
    assert statuses(report) == {"hygiene": "pass", "fails_before": "pass", "passes_with_fix": "fail",
                                "fails_when_reverted": "pass", "no_regressions": "pass"}


def test_without_repro_tests_later_checks_cannot_run_even_when_asked(kit):
    blind = kit.patch({"checks/test_main.txt": "test_farewell farewell bye\ntest_blind farewell bye\n"})
    report = kit.evaluate(test_patch=blind, stop_on_fail=False)
    assert statuses(report)["passes_with_fix"] == "skipped" and statuses(report)["fails_when_reverted"] == "skipped"


def test_the_first_check_cannot_be_disabled(kit):
    with pytest.raises(ValueError):
        kit.evaluate(skip={"fails_before"})


def test_check_repro_alone(kit):
    passed, tests = kit.gate.check_repro(kit.toy.recipe, kit.toy.base, kit.test_patch)
    assert (passed.status, tests) == ("pass", [GREETING])
    blind = kit.patch({"checks/test_main.txt": "test_farewell farewell bye\ntest_blind farewell bye\n"})
    failed, tests = kit.gate.check_repro(kit.toy.recipe, kit.toy.base, blind)
    assert (failed.status, failed.reason, tests) == ("fail", "repro_passes_on_base", [])


def test_report_serialises(kit):
    data = kit.evaluate().to_json()
    assert data["verdict"] == "pass" and data["repro_tests"] == [GREETING]
    assert [c["id"] for c in data["checks"]] == list(CHECK_IDS)
    assert all({"id", "status", "reason", "details"} <= set(c) for c in data["checks"])


# ---------------------------------------------------------------- tests that the test patch itself removed

RENAMED = "test_goodbye farewell bye\ntest_greeting greeting hello\n"  # test_farewell is gone, test_goodbye replaces it


def test_test_removed_by_the_test_patch_is_not_blamed_on_the_fix(kit):
    report = kit.evaluate(test_patch=kit.patch({"checks/test_main.txt": RENAMED}))
    assert report.verdict == "pass", report.to_json()
    assert check(report, "no_regressions").details["removed_by_test_patch"] == [FAREWELL]
    # One extra run of the base with only the test patch tells who made the test disappear.
    assert kit.runner.labels()[-3:] == ["full", "full", "tests-only"]


def test_test_that_disappears_because_of_the_fix_is_still_a_regression(kit):
    kit.runner.script[COUNT] = ["pass", "missing", "missing"]  # baseline, then gone in both full runs with the fix
    report = kit.evaluate()
    failed = check(report, "no_regressions")
    assert (report.verdict, failed.reason, failed.details["regressions"]) == ("fail", "regressions", [COUNT])
    assert failed.details["removed_by_test_patch"] == []
    assert kit.runner.labels()[-1] == "tests-only"


def test_test_that_the_test_patch_broke_without_removing_it_is_still_a_regression(kit):
    # Present and failing in every run after the baseline: the delivered state has a test that used to pass and now fails.
    kit.runner.script[COUNT] = ["pass", "fail", "fail", "fail"]
    report = kit.evaluate()
    failed = check(report, "no_regressions")
    assert (report.verdict, failed.reason, failed.details["regressions"]) == ("fail", "regressions", [COUNT])
    assert "tests-only" not in kit.runner.labels()  # nothing is missing, so there is nothing to ask


def test_removed_tests_need_no_extra_run_when_the_first_run_was_already_complete(kit):
    import dataclasses

    recipe = dataclasses.replace(kit.toy.recipe, test_select=None)  # like a repository whose tests cannot be run by file
    report = kit.gate.evaluate(recipe, kit.toy.base, kit.patch({"checks/test_main.txt": RENAMED}), kit.fix_patch)
    assert report.verdict == "pass", report.to_json()
    assert check(report, "no_regressions").details["removed_by_test_patch"] == [FAREWELL]
    assert "tests-only" not in kit.runner.labels()


def test_run_that_checks_for_removed_tests_must_complete(kit):
    kit.runner.run_status["tests-only"] = ["timeout"]
    report = kit.evaluate(test_patch=kit.patch({"checks/test_main.txt": RENAMED}))
    failed = check(report, "no_regressions")
    assert (report.verdict, failed.status, failed.reason) == ("fail", "error", "run_timeout")
