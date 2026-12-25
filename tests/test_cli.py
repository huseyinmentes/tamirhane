import pytest

from tamirhane.cli import main
from tamirhane.tasks import save_task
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
