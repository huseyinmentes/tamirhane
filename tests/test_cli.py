import pytest

from tamirhane.cli import main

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
