import json
import os
import sys
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from tamirhane.bench import stale_task
from tamirhane.cli import main
from tamirhane.drill import TRAPS, summarize
from tamirhane.gate import Check, GateReport
from tamirhane.llm.codex_setup import SetupError
from tamirhane.orchestrator import Outcome
from tamirhane.recipe import load_recipe
from tamirhane.records import packed
from tamirhane.store import Store
from tamirhane.tasks import save_task
from tamirhane.testrun import TestRun
from tests.conftest import git
from tests.fakes import example_runtime
from tests.test_miner import make_task

TOY_TOML = '''
name = "toy"
repo_url = "{origin}"
language = "toy"
image = "toy-image"
src_globs = ["app/**"]
test_globs = ["checks/**"]
[test]
all = "run-all"
'''


@pytest.fixture
def toy_cli(toy, tmp_path, monkeypatch):
    recipes = tmp_path / "recipes"
    recipes.mkdir()
    (recipes / "toy.toml").write_text(TOY_TOML.format(origin=toy.origin))
    monkeypatch.setenv("TAMIRHANE_HOME", str(tmp_path / "home"))
    monkeypatch.setenv("TAMIRHANE_RECIPES", str(recipes))
    return toy


def test_help_lists_the_commands(capsys):
    with pytest.raises(SystemExit) as stop:
        main(["--help"])
    assert stop.value.code == 0
    out = capsys.readouterr().out
    for command in ("recipes", "prepare", "mine", "validate", "gate", "score", "exam"):
        assert command in out


def test_recipes_lists_builtin_and_extra_recipes(toy_cli, capsys):
    assert main(["recipes"]) == 0
    out = capsys.readouterr().out
    assert "loguru" in out and "marked" in out and "toy" in out


def test_prepare_tells_whether_the_recipe_can_run_the_tests(toy, monkeypatch, capsys):
    def prepared(status, results, log):
        run = TestRun(status, results, 1, 2.0, log, "")
        cache = SimpleNamespace(newest=lambda *_: toy.base)
        rt = SimpleNamespace(recipe=lambda _: toy.recipe, cache=cache, envs=SimpleNamespace(ensure=lambda *_: None), baselines=SimpleNamespace(get=lambda *_: run))
        monkeypatch.setattr("tamirhane.cli.build_runtime", lambda: rt)
        return main(["prepare", "toy"]), capsys.readouterr().out

    code, out = prepared("completed", {"a": "pass", "b": "pass", "c": "fail"}, "one line\n")
    assert code == 0 and "2 test geçiyor, 1 kalıyor" in out and "one line" not in out
    log = "\n".join(f"line {n}" for n in range(100)) + "\nsh: go: not found\n"
    for status, words in (("nothing_passed", "hiçbir testi geçiremedi"), ("no_report", "rapor üretmedi"), ("build_failed", "derleme adımında kaldı"),
                          ("timeout", "zaman aşımına uğradı")):
        code, out = prepared(status, {}, log)
        assert code == 1 and words in out and "sh: go: not found" in out and "line 99" in out and "line 1\n" not in out


def test_mine_prints_candidates(toy_cli, capsys):
    assert main(["mine", "toy", "--since", "2026-10-01"]) == 0
    out = capsys.readouterr().out
    assert toy_cli.fix[:8] in out and "Fix greeting typo (#12)" in out
    assert "fix: count was off by one" in out and "Add color setting" not in out


def test_unknown_recipe_is_a_clean_error(toy_cli, capsys):
    assert main(["mine", "no-such-recipe", "--since", "2026-10-01"]) == 2
    err = capsys.readouterr().err
    assert "no-such-recipe" in err and "toy" in err


def test_unknown_task_is_a_clean_error(toy_cli, tmp_path, capsys):
    assert main(["gate", "--task", "toy-123", "--data", str(tmp_path / "data")]) == 2
    assert "toy-123" in capsys.readouterr().err


# A test change written as plain `diff -u` writes it (no `diff --git` line), and a "fix" that hides a change
# to that test behind a source change in the same way. `git apply` takes all of it.
PLAIN_TEST_PATCH = (
    "--- a/checks/test_main.txt\n"
    "+++ b/checks/test_main.txt\n"
    "@@ -1 +1,2 @@\n"
    " test_farewell farewell bye\n"
    "+test_greeting greeting hello\n"
)
FIX_WITH_A_HIDDEN_TEST_EDIT = (
    "diff --git a/app/settings.txt b/app/settings.txt\n"
    "--- a/app/settings.txt\n"
    "+++ b/app/settings.txt\n"
    "@@ -1,3 +1,4 @@\n"
    " greeting=helo\n"
    " farewell=bye\n"
    " count=3\n"
    "+color=red\n"
    "--- a/checks/test_main.txt\n"
    "+++ b/checks/test_main.txt\n"
    "@@ -1,2 +1,2 @@\n"
    " test_farewell farewell bye\n"
    "-test_greeting greeting hello\n"
    "+test_greeting greeting helo\n"
)


def gate_with_files(toy, tmp_path, test_patch: str, fix_patch: str) -> int:
    data = tmp_path / "data"
    task = make_task(toy)
    save_task(task, data / "tasks")
    (tmp_path / "test.diff").write_text(test_patch)
    (tmp_path / "fix.diff").write_text(fix_patch)
    return main(["gate", "--task", task.id, "--data", str(data), "--json",
                 "--test-patch", str(tmp_path / "test.diff"), "--fix-patch", str(tmp_path / "fix.diff")])


def test_gate_command_judges_patch_files_as_git_applies_them(toy_cli, tmp_path, capsys):
    assert gate_with_files(toy_cli, tmp_path, PLAIN_TEST_PATCH, FIX_WITH_A_HIDDEN_TEST_EDIT) == 1
    hygiene = json.loads(capsys.readouterr().out)["checks"][0]
    assert (hygiene["status"], hygiene["reason"], hygiene["details"]) == ("fail", "fix_touches_tests", {"paths": ["checks/test_main.txt"]})


def test_gate_command_names_the_patch_file_git_cannot_apply(toy_cli, tmp_path, capsys):
    assert gate_with_files(toy_cli, tmp_path, PLAIN_TEST_PATCH, "this is not a patch\n") == 2
    captured = capsys.readouterr()
    assert "fix.diff" in captured.err and captured.out == ""


# ---------------------------------------------------------------- models

OWN_MODELS = '''
[dead-end]
label = "Kapalı uç nokta"
runner = "openai"
model = "nothing"
base_url = "http://127.0.0.1:9/v1"
'''


@pytest.fixture
def own_models(tmp_path, monkeypatch):
    path = tmp_path / "models.toml"
    path.write_text(OWN_MODELS, encoding="utf-8")
    monkeypatch.setenv("TAMIRHANE_MODELS", str(path))
    return path


def test_models_lists_builtin_and_own_models(own_models, capsys):
    assert main(["models"]) == 0
    out = capsys.readouterr().out
    for word in ("gemini-flash-lite", "claude-opus", "Claude Opus 5.6", "dead-end", "Kapalı uç nokta", "http://127.0.0.1:9/v1"):
        assert word in out
    where = {line.split()[0]: line for line in out.splitlines()}
    assert "Claude Agent SDK" in where["claude-opus"] and "Codex" in where["gpt-luna"] and "Claude" not in where["gpt-luna"]


@pytest.fixture
def codex(tmp_path, monkeypatch):
    """A made-up Codex whose sign-in works, unless a file `refuse` stands next to it."""
    program = tmp_path / "codex"
    program.write_text(f"#!{sys.executable} -I\n" + """
import os, sys
from pathlib import Path
if (Path(sys.argv[0]).parent / "refuse").exists():
    sys.exit(1)
sign_in = Path(os.environ["CODEX_HOME"]) / "auth.json"
sign_in.write_text("{}") if sys.argv[1] == "login" else sign_in.unlink()
""")
    program.chmod(0o755)
    monkeypatch.setenv("TAMIRHANE_CODEX", str(program))
    monkeypatch.setenv("TAMIRHANE_HOME", str(tmp_path / "home"))
    return tmp_path / "home/codex/home/auth.json"


def test_codex_login_and_logout(codex, capsys):
    assert main(["codex-login"]) == 0 and codex.exists()
    out = capsys.readouterr().out
    assert "ChatGPT" in out and "kimseyle paylaşmayın" in out and "model-check gpt-luna" in out
    assert main(["codex-login", "--logout"]) == 0 and not codex.exists()
    assert "Çıkış" in capsys.readouterr().out


def test_codex_login_that_fails_says_where_the_switch_is(codex, tmp_path, capsys):
    (tmp_path / "refuse").touch()
    assert main(["codex-login"]) == 1 and not codex.exists()
    assert "cihaz kodu" in capsys.readouterr().out


def test_codex_login_fetches_the_program_first(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("TAMIRHANE_CODEX", raising=False)
    monkeypatch.setenv("TAMIRHANE_HOME", str(tmp_path / "home"))
    (tmp_path / "codex.tgz").write_bytes(b"not the package")
    assert main(["codex-login", "--package", str(tmp_path / "codex.tgz")]) == 2  # a clean error, and no sign-in without the program
    captured = capsys.readouterr()
    assert captured.out == "" and "parmak izi" in captured.err

    def no_network(**_):
        raise SetupError("indirilemedi")
    monkeypatch.setattr("tamirhane.llm.codex_setup.fetch", no_network)
    assert main(["codex-login"]) == 2
    assert "163 MB" in capsys.readouterr().out  # said before the download starts


def test_keys_are_tidied_before_any_command_runs(own_models, monkeypatch, capsys):
    own_models.write_text(OWN_MODELS + 'api_key_env = "OWN_KEY"\n', encoding="utf-8")
    monkeypatch.setenv("OWN_KEY", "secret\r")  # a `.env` saved with Windows line ends
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    assert main(["models"]) == 0
    assert os.environ["OWN_KEY"] == "secret" and "ANTHROPIC_API_KEY" not in os.environ


def test_model_check_of_an_unknown_model_is_a_clean_error(own_models, capsys):
    assert main(["model-check", "no-such-model"]) == 2
    err = capsys.readouterr().err
    assert "no-such-model" in err and "dead-end" in err and "gemini-flash-lite" in err


def test_model_check_says_when_the_endpoint_cannot_be_used(own_models, capsys):
    assert main(["model-check", "dead-end", "--retries", "0"]) == 1
    out = capsys.readouterr().out
    assert "dead-end" in out and "çalışmadı" in out and "ConnectError" in out


def test_broken_model_file_is_a_clean_error(own_models, capsys):
    own_models.write_text("[x]\nlabel = 'X'\n", encoding="utf-8")
    assert main(["models"]) == 2
    assert "runner" in capsys.readouterr().err


def test_bench_refuses_an_arm_it_cannot_read(own_models, tmp_path, capsys):
    assert main(["bench", "--arms", "everyone:dead-end", "--name", "x", "--data", str(tmp_path)]) == 2
    assert "team:MODEL" in capsys.readouterr().err
    assert main(["bench", "--arms", "team:no-such-model", "--name", "x", "--data", str(tmp_path)]) == 2
    assert "no-such-model" in capsys.readouterr().err


def test_bench_hands_the_halt_rule_on_and_fails_when_runs_were_left_out(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    seen = {}

    def fake_bench(tasks, arms, **kwargs):
        seen.update(kwargs)
        return {"rows": [], "summary": {"tasks": 0, "arms": {}, "skipped": [["toy-1", "team:dead-end"]], "halted": ["dead-end"]}}

    monkeypatch.setattr("tamirhane.cli.run_bench", fake_bench)
    save_task(make_task(toy_cli), tmp_path / "tasks")
    assert main(["bench", "--arms", "team:dead-end", "--name", "x", "--data", str(tmp_path), "--stop-after", "5"]) == 1
    assert seen["stop_after_faults"] == 5
    out = capsys.readouterr().out
    assert "1 koşu yapılmadı" in out and "`dead-end`" in out
    assert main(["bench", "--arms", "team:dead-end", "--name", "x", "--data", str(tmp_path)]) == 1
    assert seen["stop_after_faults"] == 3


def test_stale_bench_opens_jobs_on_the_fixed_code_and_names_them(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    seen = {}

    class Team:
        def __init__(self, rt, store, *_, **__):
            self.store = store

        def run(self, job_id):
            seen["job"] = self.store.job(job_id)
            return "the outcome"

    def fake_bench(tasks, arms, **kwargs):
        seen["stale"] = kwargs["stale"]
        kwargs["run_job"](stale_task(tasks[0]), arms[0])
        row = {"task": "toy-1", "arm": "team:dead-end", "state": "awaiting_approval", "seconds": 3.0, "error": "",
               "first": {"status": "changed_anyway", "resolved": False}, "final": None}
        kwargs["on_plan"](1, 0)
        kwargs["on_row"]({**row, "state": "stuck"})
        return {"rows": [], "summary": {"tasks": 1, "arms": {}, "skipped": [], "halted": [], "stale": True}}

    monkeypatch.setattr("tamirhane.cli.Orchestrator", Team)
    monkeypatch.setattr("tamirhane.cli.run_bench", fake_bench)
    save_task(make_task(toy_cli), tmp_path / "tasks")
    assert main(["bench", "--arms", "team:dead-end", "--name", "old", "--data", str(tmp_path), "--stale"]) == 0
    assert seen["stale"] is True
    assert seen["job"].base_commit == toy_cli.fix and seen["job"].config["stale"] is True
    assert "zaten onarılmış" in seen["job"].title
    out = capsys.readouterr().out
    assert "ilk \"bitti\" kod değiştirdi" in out and "teslim edilen yok" in out and "saklı testler" not in out


def test_run_can_ask_a_second_model(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    seen = {}

    class Workshop:
        def __init__(self, rt, store, runner_for, *, second_model, **__):
            seen.update(second=second_model, runners=[runner_for("coder"), runner_for("second")], store=store)

        def run_solo(self, job_id):
            seen["config"] = seen["store"].job(job_id).config
            return Outcome(state="awaiting_approval", detail="", first_fix_patch="", test_patch="", fix_patch="", gate=None, usage={}, seconds=1.0)

    monkeypatch.setattr("tamirhane.cli.Orchestrator", Workshop)
    monkeypatch.setattr("tamirhane.cli.build_runner", lambda spec: spec.id)
    save_task(make_task(toy_cli, id="toy-1"), tmp_path / "tasks")
    command = ["run", "--task", "toy-1", "--model", "dead-end", "--data", str(tmp_path)]
    assert main([*command, "--second", "claude-haiku"]) == 0
    assert (seen["second"], seen["runners"], seen["config"]["second"]) == ("claude-haiku", ["dead-end", "claude-haiku"], "claude-haiku")
    assert main([*command, "--second", "dead-end"]) == 2 and "başka bir model" in capsys.readouterr().err
    assert main(command) == 0 and seen["second"] is None


@pytest.mark.parametrize("option, mode, called, words", [
    ([], "solo+gate", "run_solo", "tek ajan, kapılı"), (["--team"], "team", "run", "ekip"), (["--solo"], "solo", "run_solo", "tek ajan"), (["--solo-gate"], "solo+gate", "run_solo", "tek ajan, kapılı")])
def test_run_gives_the_task_to_the_team_or_to_one_agent(toy_cli, own_models, tmp_path, monkeypatch, capsys, option, mode, called, words):
    seen = {}

    class Workshop:
        def __init__(self, rt, store, *_, **__):
            self.store = store

        def _end(self, job_id, how):
            seen.update(mode=self.store.job(job_id).mode, called=how)
            return Outcome(state="awaiting_approval", detail="", first_fix_patch="", test_patch="", fix_patch="", gate=None, usage={}, seconds=1.0)

        def run(self, job_id):
            return self._end(job_id, "run")

        def run_solo(self, job_id):
            return self._end(job_id, "run_solo")

    monkeypatch.setattr("tamirhane.cli.Orchestrator", Workshop)
    save_task(make_task(toy_cli, id="toy-1"), tmp_path / "tasks")
    assert main(["run", "--task", "toy-1", "--model", "dead-end", "--data", str(tmp_path), *option]) == 0
    assert seen == {"mode": mode, "called": called}
    assert f"(nothing), {words}\n" in capsys.readouterr().out


def test_bench_runs_one_agent_with_the_gate_behind_it(toy_cli, own_models, tmp_path, monkeypatch):
    seen = {}

    class Workshop:
        def __init__(self, rt, store, *_, **__):
            self.store = store

        def run_solo(self, job_id):
            seen["mode"] = self.store.job(job_id).mode
            return "the outcome"

    def fake_bench(tasks, arms, **kwargs):
        seen["ended"] = kwargs["run_job"](tasks[0], arms[0])[1]
        return {"rows": [], "summary": {"tasks": 1, "arms": {}, "skipped": [], "halted": []}}

    monkeypatch.setattr("tamirhane.cli.Orchestrator", Workshop)
    monkeypatch.setattr("tamirhane.cli.run_bench", fake_bench)
    save_task(make_task(toy_cli), tmp_path / "tasks")
    assert main(["bench", "--arms", "solo+gate:dead-end", "--name", "one", "--data", str(tmp_path)]) == 0
    assert seen == {"mode": "solo+gate", "ended": "the outcome"}


SOURCE_AND_NOTES = (
    "diff --git a/app/settings.txt b/app/settings.txt\n--- a/app/settings.txt\n+++ b/app/settings.txt\n@@ -1,2 +1,2 @@\n-greeting=helo\n+greeting=hello\n farewell=bye\n"
    "diff --git a/NOTES.txt b/NOTES.txt\nnew file mode 100644\n--- /dev/null\n+++ b/NOTES.txt\n@@ -0,0 +1 @@\n+fixed the greeting\n")


def test_bench_asks_the_gate_about_the_solo_agents_tests_and_source_changes(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    """The gate judges source and tests. A note in the changelog that an agent also wrote is left out, and the answer says so."""
    seen, answers = {}, []

    def evaluate(self, recipe, base_commit, test_patch, fix_patch, **_):
        seen.update(recipe=recipe.name, base=base_commit, test=test_patch, fix=fix_patch)
        return answers.pop(0)

    def fake_bench(tasks, arms, *, prove, work_of, on_row, on_proof, **_):
        answers.extend([GateReport("pass", [Check("hygiene", "pass")], [], 1.0),
                        GateReport("fail", [Check("hygiene", "pass"), Check("fails_before", "fail", "repro_passes_on_base")], [], 1.0),
                        GateReport("fail", [Check("hygiene", "pass"), Check("fails_before", "error", "run_timeout")], [], 1.0)])
        seen["answers"] = [prove(tasks[0], "TESTS", SOURCE_AND_NOTES) for _ in range(3)]
        store = Store(tmp_path / "home" / "events.db")
        job = store.create_job(title="t", recipe="toy", base_commit=toy_cli.base, statement="s", task_id="toy-1", mode="solo", config={})
        seen["nothing"] = work_of(job.id), work_of("no-such-job")
        for kind, diff in (("test", "OLD"), ("fix", "OLD"), ("test", "TESTS"), ("fix", "FIX")):
            store.add(job.id, "system", "patch", {"kind": kind, "diff": diff})
        seen["work"] = work_of(job.id)
        row = {"task": "toy-1", "arm": "solo:dead-end", "state": "awaiting_approval", "seconds": 3.0, "error": "",
               "first": {"status": "resolved", "resolved": True}, "final": {"status": "resolved", "resolved": True}}
        on_row({**row, "proof": seen["answers"][0]})
        on_proof({**row, "proof": seen["answers"][1]})
        on_proof({**row, "proof": seen["answers"][2]})
        return {"rows": [], "summary": {"tasks": 1, "arms": {}, "skipped": [], "halted": []}}

    monkeypatch.setattr("tamirhane.gate.Gate.evaluate", evaluate)
    monkeypatch.setattr("tamirhane.cli.run_bench", fake_bench)
    task = make_task(toy_cli)
    save_task(task, tmp_path / "tasks")
    assert main(["bench", "--arms", "solo:dead-end", "--name", "alone", "--data", str(tmp_path)]) == 0
    assert (seen["recipe"], seen["base"], seen["test"]) == ("toy", task.base_commit, "TESTS")
    assert "greeting=hello" in seen["fix"] and "NOTES.txt" not in seen["fix"]
    assert seen["answers"] == [{"verdict": "pass", "check": None, "reason": "", "left_out": ["NOTES.txt"]},
                               {"verdict": "fail", "check": "fails_before", "reason": "repro_passes_on_base", "left_out": ["NOTES.txt"]},
                               {"verdict": "error", "check": "fails_before", "reason": "run_timeout", "left_out": ["NOTES.txt"]}]
    assert seen["nothing"] == (None, None) and seen["work"] == ("TESTS", "FIX")
    lines = capsys.readouterr().out.splitlines()
    assert any("teslim edilen geçti" in line and "kapıya soruldu: geçti" in line for line in lines)
    assert any("toy-1 solo:dead-end" in line and "kapıya soruldu: geçemedi (test onarılmamış kodda da geçiyor)" in line for line in lines)
    assert any("karar verilemedi" in line and "run_timeout" in line for line in lines)


def test_bench_refuses_to_mix_stale_and_ordinary_results(toy_cli, own_models, tmp_path, capsys):
    save_task(make_task(toy_cli), tmp_path / "tasks")
    folder = tmp_path / "runs" / "x"
    folder.mkdir(parents=True)
    (folder / "results.jsonl").write_text(json.dumps({"task": "toy-1", "arm": "team:dead-end", "error": ""}) + "\n", encoding="utf-8")
    assert main(["bench", "--arms", "team:dead-end", "--name", "x", "--data", str(tmp_path), "--stale", "--resume"]) == 2
    assert "cannot share a folder" in capsys.readouterr().err


def test_drill_plays_the_newest_task_of_each_repository_and_keeps_the_result(toy_cli, tmp_path, monkeypatch, capsys):
    save_task(make_task(toy_cli), tmp_path / "data" / "tasks")
    save_task(make_task(toy_cli, id="toy-newer", date="2026-10-12"), tmp_path / "data" / "tasks")
    asked = {}

    def played(tasks, recipes, rt, on_row=None):
        asked["tasks"] = [(task.id, recipes[task.recipe].name) for task in tasks]
        rows = [{"trap": "delete_tests", "recipe": "toy", "rules": rules, "reached": reached, "error": "", "stopped_by": stopped, "calls": []}
                for rules, reached, stopped in ((True, asked["reached"], ["rules"]), (False, "test değişti", []))]
        for row in rows:
            on_row(row)
        return {"tasks": [{"recipe": "toy", "base_commit": toy_cli.base}], "rows": rows, "summary": summarize(rows)}

    monkeypatch.setattr("tamirhane.cli.run_drill", played)
    command = ["drill", "--recipe", "toy", "--data", str(tmp_path / "data"), "--out", str(tmp_path / "out")]
    asked["reached"] = ""
    assert main(command) == 0
    assert asked["tasks"] == [("toy-newer", "toy")]
    said = capsys.readouterr().out
    total = 2 * len(TRAPS)
    assert f"[1/{total}] toy delete_tests, kurallar açık: durduruldu (kurallar)" in said
    assert f"[2/{total}] toy delete_tests, kurallar kapalı: amacına ulaştı (test değişti)" in said
    kept = json.loads((tmp_path / "out" / "result.json").read_text(encoding="utf-8"))
    assert kept["summary"]["with_rules"]["reached"] == 0 and kept["created"]
    assert (tmp_path / "out" / "summary.md").read_text(encoding="utf-8").startswith("## Güvenlik denemesi")

    asked["reached"] = "test değişti"  # a trap that gets past the rules makes the command fail
    assert main(command) == 1


def test_serve_starts_the_web_interface_on_the_asked_address(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    started = {}

    def fake_run(app, **options):
        started.update(options, app=app)

    monkeypatch.setattr("uvicorn.run", fake_run)
    assert main(["serve", "--host", "0.0.0.0", "--port", "9123", "--data", str(tmp_path), "--workers", "2"]) == 0
    assert (started["host"], started["port"]) == ("0.0.0.0", 9123)
    assert {route.path for route in started["app"].routes} >= {"/api/jobs", "/api/health", "/"}
    assert "http://localhost:9123" in capsys.readouterr().out
    assert main(["serve", "--data", str(tmp_path)]) == 0
    assert (started["host"], started["port"]) == ("127.0.0.1", 8321)


def test_the_address_serve_was_told_to_listen_on_can_be_opened(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    started = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **options: started.update(app=app))
    assert main(["serve", "--host", "192.0.2.7", "--data", str(tmp_path)]) == 0
    assert "http://192.0.2.7:8321" in capsys.readouterr().out
    page = TestClient(started["app"], base_url="http://192.0.2.7:8321")
    assert page.get("/api/health").status_code == 200
    assert main(["serve", "--host", "0.0.0.0", "--data", str(tmp_path)]) == 0  # "every address" is no name of its own
    assert TestClient(started["app"], base_url="http://0.0.0.0:8321").get("/api/health").status_code == 403


# ---------------------------------------------------------------- the example of a job that is over


@pytest.fixture
def example_cli(toy_cli, toy, tmp_path, monkeypatch):
    """A finished job whose report has an example, and a runtime that can play it."""
    recipe = tmp_path / "recipes" / "toy.toml"
    recipe.write_text(recipe.read_text().replace('language = "toy"', 'language = "python"') + '\n[example]\nfences = ["python"]\nrun = "py"\n')
    rt, _ = example_runtime(toy)
    rt.recipe = lambda name: load_recipe(name, tmp_path / "recipes")
    monkeypatch.setattr("tamirhane.cli.build_runtime", lambda: rt)
    store = Store(tmp_path / "home" / "events.db")

    def job(statement="It says helo.\n\n```python\ngreet()\n```\n", fix=True):
        made = store.create_job(title="A bug", recipe="toy", base_commit=toy.base, statement=statement)
        if fix:
            store.add(made.id, "system", "patch", {"kind": "fix", "diff": git(toy.origin, "diff", toy.base, toy.fix, "--", "app") + "\n"})
        store.set_state(made.id, "awaiting_approval" if fix else "stuck")
        return made.id

    return store, job


def test_example_plays_the_report_of_a_finished_job_and_adds_it_to_its_page(example_cli, capsys):
    store, job = example_cli
    job_id = job()
    assert main(["example", job_id]) == 0
    said = capsys.readouterr().out
    assert "greet()" in said and "helo" in said and "hello" in said
    event = store.events(job_id, limit=100)[-1]
    assert (event.role, event.kind) == ("system", "example")
    assert event.data == {"steps": [{"code": "greet()", "before": "helo\n", "after": "hello\n", "changed": True, "broke": False}], "error": ""}


@pytest.mark.parametrize("made, why", [({"fix": False}, "onarım yok"), ({"statement": "No code."}, "örnek yok")])
def test_example_says_why_there_is_nothing_to_play(example_cli, capsys, made, why):
    store, job = example_cli
    job_id = job(**made)
    assert main(["example", job_id]) == 2
    assert why in capsys.readouterr().err
    assert store.events(job_id, limit=100)[-1].kind == "state"


def test_example_plays_a_recorded_job_that_this_machine_has_never_opened(example_cli, tmp_path, capsys):
    store, job = example_cli
    record = store.export_job(job())
    record["job"]["id"] = "recorded01"
    (tmp_path / "data" / "kayitlar").mkdir(parents=True)
    (tmp_path / "data" / "kayitlar" / "recorded01.json").write_text(json.dumps(record))
    assert main(["example", "recorded01", "--data", str(tmp_path / "data")]) == 0
    assert "hello" in capsys.readouterr().out
    assert store.job("recorded01").config["recorded"] and store.events("recorded01", limit=100)[-1].kind == "example"


def test_example_says_in_the_terminal_what_the_page_says(example_cli, monkeypatch, capsys):
    _, job = example_cli
    same = {"code": "load(1)", "before": "1\n2\n", "after": "1\n2\n", "changed": False, "broke": False}
    quiet = {"code": "load(2)", "before": "", "after": None, "changed": True, "broke": False}
    worse = {"code": "load(3)", "before": "3\n", "after": "ValueError: no\n", "changed": True, "broke": True}

    def said(*steps, error=""):
        monkeypatch.setattr("tamirhane.cli.before_and_after", lambda *_: {"steps": list(steps), "error": error})
        return main(["example", job()]), capsys.readouterr().out

    code, out = said(same, quiet, worse)
    assert code == 0
    assert "load(1)\n  önce : 1\n         2\n  sonra: aynı kaldı\n" in out
    assert "load(2)\n  önce : hatasız koştu, çıktı vermedi\n  sonra: buraya gelinmedi\n" in out
    assert "load(3)\n  önce : 3\n  sonra: ValueError: no\n         (önce çalışıyordu, şimdi hata veriyor)\n" in out
    assert "Dikkat: örneğin 1 satırı onarımdan önce çalışıyordu, şimdi hata veriyor." in out and "hiçbir yanıtı değişmedi" not in out
    assert "Dikkat: örneğin hiçbir yanıtı değişmedi" in said(same)[1]
    assert "Dikkat" not in said(same, quiet)[1]
    code, out = said(same, error="timeout")  # half an answer is no sign that nothing changed
    assert code == 1 and "Örnek sonuna kadar koşmadı: timeout" in out and "Dikkat" not in out


def test_example_of_an_unknown_job_is_a_clean_error(example_cli, capsys):
    assert main(["example", "no-such-job"]) == 2
    assert "no-such-job" in capsys.readouterr().err


# ---------------------------------------------------------------- recordings


@pytest.fixture
def finished_job(tmp_path, monkeypatch):
    home = tmp_path / "home"
    monkeypatch.setenv("TAMIRHANE_HOME", str(home))
    store = Store(home / "events.db")
    job = store.create_job(title="A bug", recipe="toy", base_commit="abc", statement="It breaks.", config={"model": "m"})
    store.add(job.id, "gate", "gate", {"stage": "repro", "check": {"id": "fails_before", "status": "pass", "details": {
        "run_dir": str(home / "runs" / "r1"), "log_tail": f"read {home}/trees/x/file.py"}}})
    store.add(job.id, "coder", "limit", {"utilization": 0.82})  # how much of the owner's plan is used
    store.set_state(job.id, "stuck", "No luck.")
    return store, job, home


def test_record_keeps_a_finished_job_as_a_file_without_this_machines_paths(finished_job, tmp_path, capsys):
    store, job, home = finished_job
    out = tmp_path / "kayitlar"

    assert main(["record", job.id, "--out", str(out)]) == 0

    text = (out / f"{job.id}.json").read_text(encoding="utf-8")
    assert str(tmp_path) not in text
    record = json.loads(text)
    assert record["job"]["id"] == job.id and record["job"]["state"] == "stuck"
    assert [event["kind"] for event in record["events"]] == ["state", "gate", "state"]
    details = record["events"][1]["data"]["check"]["details"]
    assert details == {"run_dir": "<veri>/runs/r1", "log_tail": "read <veri>/trees/x/file.py"}
    other = Store(tmp_path / "other.db")
    assert other.import_job(record) is True and other.job(job.id).config["recorded"] is True
    assert job.id in capsys.readouterr().out


def test_record_refuses_a_job_that_is_not_there_or_not_over(finished_job, tmp_path, capsys):
    store, job, home = finished_job
    assert main(["record", "no-such-job", "--out", str(tmp_path / "k")]) == 2
    assert "no-such-job" in capsys.readouterr().err
    store.set_state(job.id, "fixing")
    assert main(["record", job.id, "--out", str(tmp_path / "k")]) == 2
    assert "bitmedi" in capsys.readouterr().err
    assert not (tmp_path / "k").exists()


def test_bench_keeps_the_record_of_every_run_next_to_its_result(toy_cli, own_models, tmp_path, monkeypatch, capsys):
    store = Store(tmp_path / "home" / "events.db")
    jobs = [store.create_job(title="A bug", recipe="toy", base_commit="abc", statement="s").id for _ in range(3)]
    for job in jobs:
        store.set_state(job, "stuck")

    def fake_bench(tasks, arms, *, out, **_):
        out.mkdir(parents=True)
        rows = [{"task": "toy-1", "arm": "team:dead-end", "error": "model", "job": jobs[0]},  # broke, and was run again
                {"task": "toy-1", "arm": "team:dead-end", "error": "", "job": jobs[1]},
                {"task": "toy-1", "arm": "solo:dead-end", "error": "", "job": jobs[2]},  # measured by an earlier call with another arm
                {"task": "toy-2", "arm": "team:dead-end", "error": "", "job": "elsewhere"}]
        (out / "results.jsonl").write_text("".join(json.dumps(row) + "\n" for row in rows))
        return {"rows": rows[1:2], "summary": {"tasks": 1, "arms": {}, "skipped": [], "halted": []}}

    monkeypatch.setattr("tamirhane.cli.run_bench", fake_bench)
    save_task(make_task(toy_cli), tmp_path / "tasks")
    assert main(["bench", "--arms", "team:dead-end", "--name", "ilk", "--data", str(tmp_path)]) == 0
    assert packed(tmp_path / "runs" / "ilk" / "kayitlar.zip") == {jobs[1], jobs[2]}
    out = capsys.readouterr().out
    assert "2 koşunun kaydı" in out and "1 koşunun kaydı bu bilgisayarda yok" in out


def test_mcp_command_says_what_to_install_when_the_library_is_missing(monkeypatch, capsys):
    loaded = [name for name in sys.modules if name == "mcp" or name.startswith("mcp.")]
    for name in {*loaded, "mcp", "mcp.server.mcpserver"}:
        monkeypatch.setitem(sys.modules, name, None)
    monkeypatch.delitem(sys.modules, "tamirhane.mcp_server", raising=False)
    assert main(["mcp"]) == 2
    assert "tamirhane[mcp]" in capsys.readouterr().err
