import pytest

from tamirhane.miner import Candidate, mine, validate
from tamirhane.tasks import Task, load_tasks, save_task
from tamirhane.testrun import BaselineStore
from tamirhane.tree import RepoCache
from tests.fakes import FakeRunner

GREETING = "test_main::test_greeting"


@pytest.fixture
def kit(toy):
    cache = RepoCache(toy.settings)
    runner = FakeRunner()
    return cache, runner, BaselineStore(toy.settings, cache, runner)


def greeting_candidate(toy, cache):
    return next(c for c in mine(cache, toy.recipe, "2026-10-01") if c.fix_commit == toy.fix)


def test_mine_keeps_only_fixes_that_touch_source_and_tests(toy, kit):
    cache, _, _ = kit
    found = mine(cache, toy.recipe, "2026-10-01")
    assert [c.subject for c in found] == ["fix: count was off by one", "Fix greeting typo (#12)"]
    greeting = found[1]
    assert (greeting.fix_commit, greeting.base_commit, greeting.date) == (toy.fix, toy.base, "2026-10-10")
    assert greeting.test_files == ["checks/test_main.txt"]
    assert greeting.src_files == ["app/settings.txt"]  # the changelog is neither source nor test


def test_mine_respects_the_date_and_the_size_limit(toy, kit):
    cache, _, _ = kit
    assert [c.subject for c in mine(cache, toy.recipe, "2026-10-11")] == ["fix: count was off by one"]
    assert mine(cache, toy.recipe, "2026-10-01", max_src_files=0) == []


def test_validate_turns_a_good_candidate_into_a_task(toy, kit):
    cache, runner, baselines = kit
    task, reason = validate(greeting_candidate(toy, cache), toy.recipe, cache, runner, baselines, toy.settings)
    assert reason == "ok"
    assert task.id == f"toy-{toy.fix[:8]}" and task.recipe == "toy"
    assert task.fail_to_pass == [GREETING]
    assert task.statement == task.subject == "Fix greeting typo (#12)"
    assert "gate" not in " ".join(runner.labels())  # validation is independent of the gate
    assert runner.labels() == ["baseline", "validate-before", "validate-after"]


@pytest.mark.parametrize(
    "script, reason",
    [
        (["pass"], "tests_pass_without_fix"),
        (["fail", "fail"], "tests_fail_with_fix"),
    ],
)
def test_validate_rejects_candidates_whose_tests_do_not_flip(toy, kit, script, reason):
    cache, runner, baselines = kit
    runner.script[GREETING] = script
    task, why = validate(greeting_candidate(toy, cache), toy.recipe, cache, runner, baselines, toy.settings)
    assert (task, why) == (None, reason)


def test_validate_rejects_slow_or_hanging_candidates(toy, kit):
    cache, runner, baselines = kit
    candidate = greeting_candidate(toy, cache)
    assert validate(candidate, toy.recipe, cache, runner, baselines, toy.settings, max_seconds=0.001) == (None, "too_slow")
    runner.run_status["validate-before"] = ["timeout"]
    assert validate(candidate, toy.recipe, cache, runner, baselines, toy.settings) == (None, "too_slow")


def test_validate_reports_a_broken_baseline(toy, kit):
    cache, runner, baselines = kit
    runner.run_status["baseline"] = ["no_report"]
    assert validate(greeting_candidate(toy, cache), toy.recipe, cache, runner, baselines, toy.settings) == (None, "baseline_no_report")


def make_task(toy, **overrides) -> Task:
    fields = dict(id=f"toy-{toy.fix[:8]}", recipe="toy", fix_commit=toy.fix, base_commit=toy.base, date="2026-10-10",
                  subject="Fix greeting typo (#12)", statement="Fix greeting typo (#12)",
                  test_files=["checks/test_main.txt"], src_files=["app/settings.txt"], fail_to_pass=[GREETING])
    return Task(**{**fields, **overrides})


def test_tasks_round_trip_newest_first(toy, tmp_path):
    older = make_task(toy)
    newer = make_task(toy, id="toy-newer", date="2026-10-12")
    other = make_task(toy, id="other-1", recipe="other", date="2026-11-01")
    for task in (older, newer, other):
        save_task(task, tmp_path)
    assert (tmp_path / "toy" / f"{older.id}.json").exists()
    assert [t.id for t in load_tasks(tmp_path)] == ["other-1", "toy-newer", older.id]
    assert load_tasks(tmp_path, "toy") == [newer, older]
    assert load_tasks(tmp_path / "nothing-here") == []


def test_saving_again_keeps_a_hand_written_statement(toy, tmp_path):
    save_task(make_task(toy, statement="The greeting is misspelled: expected hello."), tmp_path)
    save_task(make_task(toy, fail_to_pass=[GREETING, "another"]), tmp_path)  # e.g. validation ran again
    (reloaded,) = load_tasks(tmp_path)
    assert reloaded.statement == "The greeting is misspelled: expected hello."
    assert reloaded.fail_to_pass == [GREETING, "another"]


def test_task_patches_are_split_by_role(toy, kit):
    cache, _, _ = kit
    task = make_task(toy)
    assert "test_greeting" in task.test_patch(cache, toy.recipe) and "app/settings.txt" not in task.test_patch(cache, toy.recipe)
    assert "+greeting=hello" in task.fix_patch(cache, toy.recipe) and "checks/" not in task.fix_patch(cache, toy.recipe)


def test_mine_keeps_the_original_and_drops_later_copies_of_the_same_change(toy, kit):
    from tests.conftest import git

    cache, _, _ = kit
    # A release branch receives a cherry-picked copy of the fix and is merged back, as some projects do.
    git(toy.origin, "switch", "-q", "-c", "release", toy.docs)
    git(toy.origin, "cherry-pick", toy.fix, date="2026-10-21")
    copy = git(toy.origin, "rev-parse", "HEAD")
    git(toy.origin, "switch", "-q", "main")
    git(toy.origin, "merge", "-q", "--no-ff", "-m", "Merge release into main", "release", date="2026-10-22")
    found = mine(cache, toy.recipe, "2026-10-01")
    assert [c.subject for c in found] == ["fix: count was off by one", "Fix greeting typo (#12)"]
    assert found[1].fix_commit == toy.fix != copy


def test_mine_trusts_the_commit_type_when_the_subject_states_one(toy, kit):
    from tests.conftest import git, write

    cache, _, _ = kit
    subjects = ["perf: fix slow count", "docs(app): fix wording", "fix(app)!: count again", "Bugfix for the count", "Fix: last one"]
    for n, subject in enumerate(subjects, start=5):
        write(toy.origin, "app/settings.txt", f"greeting=hello\nfarewell=bye\ncount={n}\ncolor=blue\n")
        write(toy.origin, "checks/test_other.txt", f"test_count count {n}\ntest_color color blue\n")
        git(toy.origin, "commit", "-q", "-am", subject, date=f"2026-11-{n:02d}")
    found = [c.subject for c in mine(cache, toy.recipe, "2026-11-01")]
    assert found == ["Fix: last one", "Bugfix for the count", "fix(app)!: count again"]


def test_candidate_knows_how_many_source_lines_the_fix_changes(toy, kit):
    cache, _, _ = kit
    assert greeting_candidate(toy, cache).src_lines == 2  # one line out, one line in; tests and changelog do not count


def test_validate_rejects_a_fix_that_is_too_large_without_running_anything(toy, kit):
    cache, runner, baselines = kit
    candidate = greeting_candidate(toy, cache)
    assert validate(candidate, toy.recipe, cache, runner, baselines, toy.settings, max_src_lines=1) == (None, "too_large")
    assert runner.labels() == []
    assert validate(candidate, toy.recipe, cache, runner, baselines, toy.settings, max_src_lines=2)[1] == "ok"


def test_validate_does_not_wait_for_a_run_beyond_the_time_limit(toy, kit):
    cache, runner, baselines = kit
    validate(greeting_candidate(toy, cache), toy.recipe, cache, runner, baselines, toy.settings, max_seconds=42.5)
    assert runner.timeouts == {"baseline": None, "validate-before": 43, "validate-after": 43}
