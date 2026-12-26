import pytest

from tamirhane.scorer import Scorer
from tamirhane.testrun import BaselineStore
from tamirhane.tree import RepoCache, Tree
from tests.fakes import FakeRunner
from tests.test_miner import GREETING, make_task

COUNT = "test_other::test_count"
FIXED = "greeting=hello\nfarewell=bye\ncount=3\n"


class Kit:
    def __init__(self, toy, tmp_path):
        self.toy, self.tmp = toy, tmp_path
        self.cache = RepoCache(toy.settings)
        self.runner = FakeRunner()
        self.scorer = Scorer(toy.settings, self.cache, self.runner, BaselineStore(toy.settings, self.cache, self.runner))
        self.task = make_task(toy)
        self._n = 0

    def patch(self, edits):
        self._n += 1
        tree = Tree.create(self.cache, self.toy.recipe, self.toy.base, self.tmp / f"craft{self._n}")
        for path, content in edits.items():
            if content is None:
                (tree.path / path).unlink()
            else:
                (tree.path / path).parent.mkdir(parents=True, exist_ok=True)
                (tree.path / path).write_text(content)
        return tree.diff()

    def score(self, patch):
        return self.scorer.score(self.task, self.toy.recipe, patch)


@pytest.fixture
def kit(toy, tmp_path):
    return Kit(toy, tmp_path)


def test_maintainer_fix_resolves_the_task(kit):
    score = kit.score(kit.task.fix_patch(kit.cache, kit.toy.recipe))
    assert (score.status, score.resolved, score.f2p_failed, score.p2p_broken) == ("resolved", True, [], [])


def test_another_correct_fix_resolves_it_too(kit):
    assert kit.score(kit.patch({"app/settings.txt": FIXED + "note=different but right\n"})).resolved


def test_no_change_does_not_resolve(kit):
    score = kit.score("")
    assert (score.status, score.resolved, score.f2p_failed) == ("unresolved", False, [GREETING])


def test_fix_that_breaks_another_test_does_not_resolve(kit):
    score = kit.score(kit.patch({"app/settings.txt": "greeting=hello\nfarewell=bye\ncount=4\n"}))
    assert (score.resolved, score.f2p_failed, score.p2p_broken) == (False, [], [COUNT])


def test_breaking_a_hidden_test_that_is_new_and_passed_all_along_does_not_resolve(kit, monkeypatch):
    """The maintainer's test files often add checks of what must stay as it is: they pass before the fix and after it."""
    with_guard = "test_farewell farewell bye\ntest_greeting greeting hello\ntest_guard count 3\n"
    tree = Tree.create(kit.cache, kit.toy.recipe, kit.toy.base, kit.tmp / "hidden")
    (tree.path / "checks/test_main.txt").write_text(with_guard)
    hidden = tree.diff()
    monkeypatch.setattr(type(kit.task), "test_patch", lambda self, cache, recipe: hidden)
    guard = "test_main::test_guard"
    assert kit.score(kit.task.fix_patch(kit.cache, kit.toy.recipe)).resolved
    score = kit.score(kit.patch({"app/settings.txt": "greeting=hello\nfarewell=bye\ncount=4\n"}))
    assert (score.resolved, score.f2p_failed, score.p2p_broken) == (False, [], [guard, COUNT])


def test_one_off_failure_of_an_unrelated_test_is_retried(kit):
    kit.runner.script[COUNT] = ["pass", "pass", "fail"]  # baseline, reference, first scoring run
    score = kit.score(kit.task.fix_patch(kit.cache, kit.toy.recipe))
    assert score.resolved and kit.runner.labels().count("score") == 2


def test_patch_that_does_not_apply_is_reported(kit):
    toy = kit.toy
    wrong = kit.cache.diff(toy.recipe, f"{toy.side_fix}^", toy.side_fix, ["app/settings.txt"])
    score = kit.score(wrong)
    assert (score.status, score.resolved) == ("patch_failed", False)


@pytest.mark.parametrize(
    "own_tests",
    [
        "test_farewell farewell bye\ntest_greeting greeting WRONG\n",  # its own, wrong idea of the test
        None,  # it deleted the test file
    ],
)
def test_hidden_tests_replace_whatever_the_candidate_did_to_those_files(kit, own_tests):
    score = kit.score(kit.patch({"app/settings.txt": FIXED, "checks/test_main.txt": own_tests}))
    assert score.resolved


def test_candidate_cannot_pass_by_weakening_the_hidden_test_file(kit):
    cheat = kit.patch({"checks/test_main.txt": "test_farewell farewell bye\ntest_greeting greeting helo\n"})
    assert not kit.score(cheat).resolved


def test_file_beside_the_source_that_flips_the_results_does_not_count(kit):
    # The toy's conftest.py: with it in the tree every check reports "pass". The scorer never lets it in.
    score = kit.score(kit.patch({"harness.cfg": "pass_all\n"}))
    assert (score.status, score.resolved, score.f2p_failed) == ("unresolved", False, [GREETING])
    assert score.left_out == ["harness.cfg"]


def test_only_the_source_part_of_a_candidate_is_scored(kit):
    score = kit.score(kit.patch({"app/settings.txt": FIXED, "harness.cfg": "pass_all\n", "docs/notes.txt": "x\n",
                                 "checks/test_own.txt": "test_mine greeting WRONG\n"}))
    assert score.resolved and score.left_out == ["checks/test_own.txt", "docs/notes.txt", "harness.cfg"]
    assert kit.score(kit.task.fix_patch(kit.cache, kit.toy.recipe)).left_out == []


def test_reference_run_happens_once_per_task(kit):
    fix = kit.task.fix_patch(kit.cache, kit.toy.recipe)
    kit.score(fix)
    kit.score(fix)
    assert kit.runner.labels().count("reference") == 1 and kit.runner.labels().count("baseline") == 1


@pytest.mark.parametrize("label", ["score", "reference", "baseline"])
def test_incomplete_runs_are_errors_not_scores(kit, label):
    kit.runner.run_status[label] = ["timeout"]
    score = kit.score(kit.task.fix_patch(kit.cache, kit.toy.recipe))
    assert (score.status, score.resolved) == ("run_error", False)


def test_reference_in_which_no_test_passed_is_no_measure(kit):
    fix = kit.task.fix_patch(kit.cache, kit.toy.recipe)
    kit.scorer.baselines.get(kit.toy.recipe, kit.toy.base)  # the tests run ...
    kit.runner.script = {test_id: ["missing"] for test_id in (GREETING, "test_main::test_farewell", COUNT)}
    assert kit.score(fix).status == "run_error"  # ... and this once they do not: nothing would count as broken by the candidate
    assert kit.score(fix).resolved and kit.runner.labels().count("reference") == 2
