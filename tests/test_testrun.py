from dataclasses import replace

from tamirhane.testrun import BUILD_FAILED_EXIT, TestRun, build_command
from tests.conftest import toy_recipe


def test_run_knows_which_tests_passed_and_failed():
    run = TestRun(status="completed", results={"a": "pass", "b": "fail", "c": "error", "d": "skip"}, exit_code=1,
                  duration_s=1.5, log_tail="tail", run_dir="/x")
    assert run.passed == {"a"} and run.failed == {"b", "c"}


def test_run_round_trips_through_json():
    run = TestRun(status="completed", results={"a": "pass", "b ç": "fail"}, exit_code=1, duration_s=1.5, log_tail="t", run_dir="/x")
    assert TestRun.from_json(run.to_json()) == run


def test_command_for_everything_and_for_selected_files(tmp_path):
    recipe = toy_recipe(tmp_path)
    assert build_command(recipe, None) == "run-all"
    assert build_command(recipe, ["checks/test_main.txt", "checks/odd name.txt"]) == "run checks/test_main.txt 'checks/odd name.txt'"


def test_selected_files_fall_back_to_everything_without_a_select_command(tmp_path):
    recipe = replace(toy_recipe(tmp_path), test_select=None)
    assert build_command(recipe, ["checks/test_main.txt"]) == "run-all"


def test_build_commands_run_first_and_fail_with_a_marker_exit_code(tmp_path):
    recipe = replace(toy_recipe(tmp_path), build_commands=("make one", "make two"))
    command = build_command(recipe, None)
    assert command.index("make one && make two") < command.index("run-all")
    assert f"exit {BUILD_FAILED_EXIT}" in command
