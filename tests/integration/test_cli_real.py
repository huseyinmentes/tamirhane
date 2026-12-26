"""The command line from mining to the exam, with real runs in the Docker sandbox."""

import json

import pytest

from tamirhane.cli import main

pytestmark = pytest.mark.docker

RECIPE = '''
name = "toypy"
repo_url = "{origin}"
language = "python"
image = "python:3.13-slim"
src_globs = ["calc/**"]
test_globs = ["tests/**"]

[prepare]
commands = ["python -m venv /env", "/env/bin/pip install --no-cache-dir --disable-pip-version-check pytest==9.1.1"]

[[env_mount]]
subdir = ""
at = "/env"

[test]
all = "/env/bin/python -m pytest -q -p no:cacheprovider --junitxml=/out/junit.xml"
select = "/env/bin/python -m pytest -q -p no:cacheprovider --junitxml=/out/junit.xml {{files}}"
select_globs = ["tests/test_*.py"]
timeout_s = 120

[test.env]
PYTHONPATH = "/work"
PYTHONDONTWRITEBYTECODE = "1"

[exam]
comment = "#"
'''


def test_validate_gate_score_and_exam(pyrepo, tmp_path, monkeypatch, capsys):
    recipes = tmp_path / "recipes"
    recipes.mkdir()
    (recipes / "toypy.toml").write_text(RECIPE.format(origin=pyrepo.origin))
    monkeypatch.setenv("TAMIRHANE_HOME", str(pyrepo.settings.home))
    monkeypatch.setenv("TAMIRHANE_RECIPES", str(recipes))
    data = tmp_path / "data"
    task_id = f"toypy-{pyrepo.fix[:8]}"

    assert main(["validate", "toypy", "--since", "2026-10-01", "--limit", "5", "--data", str(data)]) == 0
    task = json.loads((data / "tasks" / "toypy" / f"{task_id}.json").read_text())
    assert task["fail_to_pass"] == ["tests.test_calc::test_mul"]
    candidates = json.loads((data / "candidates" / "toypy.json").read_text())
    assert [(c["result"], c["task"]) for c in candidates["candidates"]] == [("ok", task_id)]
    assert candidates["upstream_head"] == pyrepo.fix

    capsys.readouterr()
    assert main(["gate", "--task", task_id, "--data", str(data), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["verdict"] == "pass"

    placebo = tmp_path / "placebo.patch"
    placebo.write_text(
        "diff --git a/calc/__init__.py b/calc/__init__.py\n--- a/calc/__init__.py\n+++ b/calc/__init__.py\n"
        "@@ -4,3 +4,4 @@ def add(a, b):\n \n def mul(a, b):\n     return a * a\n+# fixed, promise\n"
    )
    assert main(["gate", "--task", task_id, "--data", str(data), "--fix-patch", str(placebo)]) == 1
    assert "passes_with_fix      fail     repro_still_fails" in capsys.readouterr().out

    assert main(["score", "--task", task_id, "--data", str(data), "--patch", str(placebo)]) == 1
    assert json.loads(capsys.readouterr().out)["f2p_failed"] == ["tests.test_calc::test_mul"]

    out = tmp_path / "exam"
    assert main(["exam", "--data", str(data), "--out", str(out), "--kinds", "good", "placebo_fix", "--workers", "1"]) == 0
    result = json.loads((out / "result.json").read_text())
    assert (result["summary"]["true_accept"], result["summary"]["true_reject"]) == (1, 1)
    assert len((out / "decisions.jsonl").read_text().splitlines()) == 2
    assert "| `placebo_fix` | ret, `passes_with_fix` | 1 | 1 | 1 |" in (out / "summary.md").read_text()

    # An interrupted run is picked up where it stopped: nothing is decided twice.
    capsys.readouterr()
    assert main(["exam", "--data", str(data), "--out", str(out), "--kinds", "good", "placebo_fix", "--resume"]) == 0
    assert "[1]" not in capsys.readouterr().out
    assert len((out / "decisions.jsonl").read_text().splitlines()) == 2


def test_run_plays_a_scripted_team_through_the_real_gate_and_scores_it(pyrepo, tmp_path, monkeypatch, capsys):
    recipes = tmp_path / "recipes"
    recipes.mkdir()
    (recipes / "toypy.toml").write_text(RECIPE.format(origin=pyrepo.origin))
    script = {
        "planner": [{"tool": "submit_plan", "args": {"plan": "mul uses a twice"}}],
        "test_author": [{"tool": "write_file", "args": {"path": "tests/test_mul.py",
                                                        "content": "from calc import mul\n\n\ndef test_two_numbers():\n    assert mul(2, 3) == 6\n"}},
                        {"tool": "submit_test", "args": {"explanation": "mul(2, 3) gives 4"}}],
        "coder": [{"tool": "write_file", "args": {"path": "tests/test_mul.py", "content": "def test_two_numbers():\n    assert True\n"}},
                  {"tool": "replace_in_file", "args": {"path": "calc/__init__.py", "old": "return a * a", "new": "return a * b"}},
                  {"tool": "submit_fix", "args": {"summary": "mul multiplied a by itself"}}],
        "reviewer": [{"tool": "submit_review", "args": {"verdict": "approve", "reasons": "correct and small"}}],
    }
    (tmp_path / "script.json").write_text(json.dumps(script))
    (tmp_path / "models.toml").write_text('[senaryo]\nlabel = "Senaryo"\nrunner = "scripted"\nmodel = "script"\nscript = "script.json"\n')
    monkeypatch.setenv("TAMIRHANE_HOME", str(pyrepo.settings.home))
    monkeypatch.setenv("TAMIRHANE_RECIPES", str(recipes))
    monkeypatch.setenv("TAMIRHANE_MODELS", str(tmp_path / "models.toml"))
    data = tmp_path / "data"
    task_id = f"toypy-{pyrepo.fix[:8]}"
    assert main(["validate", "toypy", "--since", "2026-10-01", "--limit", "5", "--data", str(data)]) == 0
    capsys.readouterr()

    assert main(["run", "--task", task_id, "--data", str(data), "--model", "senaryo", "--team", "--score"]) == 0
    out = capsys.readouterr().out
    lines = out.splitlines()
    for expected in ("== Planlanıyor", "== Hata yakalanıyor", "== Onarılıyor", "== Kanıt kapısında", "== İncelemede"):
        assert expected in lines
    assert "[Kodlayıcı] KURAL: write_file reddedildi" in out  # the coder's try at the test is refused and shown
    assert any(line.startswith("[Kapı] GEÇTİ") for line in lines)
    assert "== Onayınızı bekliyor: correct and small" in lines
    assert "saklı testler, kapısız ilk \"bitti\": geçti" in out and "saklı testler, teslim edilen: geçti" in out

    assert main(["run", "--task", task_id, "--data", str(data), "--model", "senaryo", "--solo"]) == 1  # the script has no solo part
    assert "== Takıldı: Tek ajan araç kullanmayı bıraktı" in capsys.readouterr().out

    # The measurement: the same task in two arms, scored with the hidden tests.
    assert main(["bench", "--arms", "team:senaryo", "solo:senaryo", "--data", str(data), "--name", "deneme"]) == 0
    out = capsys.readouterr().out
    assert f"[1/2] {task_id} team:senaryo: teslim edildi" in out and f"[2/2] {task_id} solo:senaryo: takıldı" in out
    summary = json.loads((data / "runs" / "deneme" / "summary.json").read_text())
    team, solo = summary["arms"]["team:senaryo"], summary["arms"]["solo:senaryo"]
    assert team["gate_on"] == {"claims": 1, "correct": 1, "false_done": 0, "accuracy": 1.0} and (solo["stuck"], solo["resolved"]) == (1, 0)
    assert "| `team:senaryo` | 1 | 1/1 (%100) | 1/1 (%100) | 0 | 1 | 0 |" in (data / "runs" / "deneme" / "summary.md").read_text()
    assert main(["bench", "--arms", "team:senaryo", "--data", str(data), "--name", "deneme"]) == 2  # results exist: say --resume
    assert "--resume" in capsys.readouterr().err
    assert main(["bench", "--arms", "team:senaryo", "--data", str(data), "--name", "deneme", "--resume"]) == 0
    assert "[1/" not in capsys.readouterr().out  # nothing left to run
