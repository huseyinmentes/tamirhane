import sys

import httpx
import pytest

from tamirhane.llm.openai_compat import OpenAICompatRunner
from tamirhane.models import CLAUDE_KEYS, ModelError, ModelSpec, build_runner, load_models, tidy_keys, wants

EXTRA = '''
[local-qwen]
label = "Qwen (yerel)"
runner = "openai"
model = "qwen3-coder"
base_url = "http://localhost:11434/v1"

[gemini-flash-lite]
label = "Gemini Flash-Lite (kendi anahtarım)"
runner = "openai"
model = "gemini-flash-lite-latest"
base_url = "https://example.test/openai"
api_key_env = "MY_KEY"
min_interval_s = 1.5
price_per_mtok = [0.1, 0.4]
[gemini-flash-lite.extra_body]
reasoning_effort = "low"
'''


def test_builtin_models_cover_an_open_endpoint_and_claude():
    models = load_models()
    assert {"gemini-flash-lite", "gemini-flash", "claude-opus", "claude-haiku"} <= set(models)
    for spec in models.values():
        assert spec.label and spec.model and spec.runner in ("openai", "claude", "codex"), spec.id  # no script among the built-in ones
        assert (spec.runner == "openai") == bool(spec.base_url), spec.id
    assert models["gemini-flash-lite"].api_key_env == "GEMINI_API_KEY"
    assert models["claude-opus"].model == "claude-opus-5-6" and models["claude-haiku"].model == "claude-haiku-5-5"
    assert models["claude-haiku-4-5"].model == "claude-haiku-4-5" and models["claude-haiku-4-5"].runner == "claude"  # the weaker one of the measurement


def test_users_file_adds_models_and_wins_over_builtin_ones(tmp_path):
    path = tmp_path / "models.toml"
    path.write_text(EXTRA, encoding="utf-8")
    models = load_models(path)
    assert models["local-qwen"] == ModelSpec(id="local-qwen", label="Qwen (yerel)", runner="openai", model="qwen3-coder",
                                             base_url="http://localhost:11434/v1")
    mine = models["gemini-flash-lite"]
    assert (mine.base_url, mine.api_key_env, mine.min_interval_s) == ("https://example.test/openai", "MY_KEY", 1.5)
    assert mine.price_per_mtok == (0.1, 0.4) and mine.extra_body == {"reasoning_effort": "low"}
    assert "claude-opus" in models  # the built-in ones stay


@pytest.mark.parametrize("text, word", [
    ('[m]\nlabel = "M"\nrunner = "openai"\nbase_url = "http://x"\n', "model"),
    ('[m]\nlabel = "M"\nrunner = "telepathy"\nmodel = "x"\n', "telepathy"),
    ('[m]\nlabel = "M"\nrunner = "openai"\nmodel = "x"\n', "base_url"),
    ('[m]\nlabel = "M"\nrunner = "openai"\nmodel = "x"\nbase_url = "http://x"\nprice_per_mtok = [1]\n', "price_per_mtok"),
    ("this is not toml", "models.toml"),
])
def test_broken_model_file_is_a_clear_error(tmp_path, text, word):
    path = tmp_path / "models.toml"
    path.write_text(text, encoding="utf-8")
    with pytest.raises(ModelError, match=word):
        load_models(path)


def test_missing_users_file_is_an_error_that_names_it(tmp_path):
    with pytest.raises(ModelError, match="nowhere.toml"):
        load_models(tmp_path / "nowhere.toml")


def test_runner_is_built_from_the_spec_and_the_key_comes_from_the_environment():
    spec = ModelSpec(id="mine", label="Mine", runner="openai", model="m-1", base_url="https://example.test/v1", api_key_env="MY_KEY",
                     min_interval_s=2.0, extra_body={"reasoning_effort": "low"}, price_per_mtok=(1.0, 2.0))
    runner = build_runner(spec, {"MY_KEY": " secret "})
    assert isinstance(runner, OpenAICompatRunner)
    assert (runner.name, runner.model, runner.url) == ("mine", "m-1", "https://example.test/v1/chat/completions")
    assert runner.client.headers["authorization"] == "Bearer secret"
    assert (runner.min_interval_s, runner.extra_body, runner.price_per_mtok) == (2.0, {"reasoning_effort": "low"}, (1.0, 2.0))


def test_without_the_key_no_header_is_sent():
    # Behind a gateway that adds the key itself (and for local servers) there is nothing to send.
    spec = ModelSpec(id="mine", label="Mine", runner="openai", model="m-1", base_url="https://example.test/v1", api_key_env="MY_KEY")
    assert "authorization" not in build_runner(spec, {}).client.headers
    assert "authorization" not in build_runner(spec, {"MY_KEY": "  "}).client.headers


def test_runner_options_can_be_overridden_for_tests():
    spec = ModelSpec(id="mine", label="Mine", runner="openai", model="m-1", base_url="https://example.test/v1")
    transport = httpx.MockTransport(lambda request: httpx.Response(500))
    runner = build_runner(spec, {}, transport=transport, max_retries=0)
    assert runner.max_retries == 0


# ---------------------------------------------------------------- a model that is a script


def scripted_file(tmp_path, script='{"planner": [{"tool": "submit_plan", "args": {"plan": "p"}}]}', name="demo.json"):
    (tmp_path / "scripts").mkdir(exist_ok=True)
    (tmp_path / "scripts" / "demo.json").write_text(script, encoding="utf-8")
    path = tmp_path / "models.toml"
    path.write_text(f'[demo]\nlabel = "Demo"\nrunner = "scripted"\nmodel = "script"\nscript = "scripts/{name}"\n', encoding="utf-8")
    return path


def test_scripted_model_plays_a_script_file_next_to_the_model_file(tmp_path):
    from tamirhane.llm.scripted import ScriptedRunner

    spec = load_models(scripted_file(tmp_path))["demo"]
    assert spec.script == str(tmp_path / "scripts" / "demo.json")
    runner = build_runner(spec, {})
    assert isinstance(runner, ScriptedRunner) and (runner.name, runner.model) == ("demo", "script")
    assert runner.script["planner"] == [{"tool": "submit_plan", "args": {"plan": "p"}}]


def test_scripted_model_needs_a_readable_script(tmp_path):
    path = tmp_path / "models.toml"
    path.write_text('[demo]\nlabel = "Demo"\nrunner = "scripted"\nmodel = "script"\n', encoding="utf-8")
    with pytest.raises(ModelError, match="script"):
        load_models(path)
    with pytest.raises(ModelError, match="missing.json"):
        build_runner(load_models(scripted_file(tmp_path, name="missing.json"))["demo"], {})
    with pytest.raises(ModelError, match="demo.json"):
        build_runner(load_models(scripted_file(tmp_path, script="not json"))["demo"], {})
    with pytest.raises(ModelError, match="demo.json"):
        build_runner(load_models(scripted_file(tmp_path, script='["a list"]'))["demo"], {})


def test_claude_model_is_run_through_the_agent_sdk(tmp_path):
    pytest.importorskip("claude_agent_sdk")
    runner = build_runner(load_models()["claude-opus"])
    assert (type(runner).__name__, runner.name, runner.model, runner.effort) == ("ClaudeSdkRunner", "claude-opus", "claude-opus-5-6", None)

    path = tmp_path / "models.toml"
    path.write_text('[claude-deep]\nlabel = "Claude, derin"\nrunner = "claude"\nmodel = "claude-opus-5-6"\neffort = "high"\n', encoding="utf-8")
    assert build_runner(load_models(path)["claude-deep"]).effort == "high"


@pytest.fixture
def codex_env(tmp_path):
    """Codex is there and signed in to."""
    (tmp_path / "codex").write_text("a program")
    (tmp_path / "home/codex/home").mkdir(parents=True)
    (tmp_path / "home/codex/home/auth.json").write_text("{}")
    return {"TAMIRHANE_HOME": str(tmp_path / "home"), "TAMIRHANE_CODEX": str(tmp_path / "codex"), "PATH": "/bin"}


def test_gpt_model_is_run_through_codex(codex_env, tmp_path):
    models = load_models()
    assert (models["gpt-luna"].runner, models["gpt-luna"].model, models["gpt-sol"].model) == ("codex", "gpt-6-luna", "gpt-6.2-sol")
    runner = build_runner(models["gpt-luna"], codex_env)
    assert (type(runner).__name__, runner.name, runner.model, runner.effort) == ("CodexRunner", "gpt-luna", "gpt-6-luna", None)
    assert runner.program == [str(tmp_path / "codex")] and runner.home == tmp_path / "home/codex/home" and runner.env is codex_env


def test_gpt_model_without_codex_or_without_a_sign_in_says_what_to_do(codex_env, tmp_path):
    spec = load_models()["gpt-luna"]
    (tmp_path / "home/codex/home/auth.json").unlink()
    with pytest.raises(ModelError, match="not signed in.*codex-login"):
        build_runner(spec, codex_env)
    (tmp_path / "codex").unlink()
    with pytest.raises(ModelError, match="Codex.*codex-login"):
        build_runner(spec, codex_env)


def test_what_a_model_wants_before_it_can_work(codex_env, tmp_path):
    models = load_models()
    assert wants(models["claude-opus"], {}) == ("key", "CLAUDE_CODE_OAUTH_TOKEN ya da ANTHROPIC_API_KEY")
    assert wants(models["claude-opus"], {"ANTHROPIC_API_KEY": "k"}) is None
    assert wants(models["gemini-flash"], {}) == ("key", "GEMINI_API_KEY") and wants(models["gemini-flash"], {"GEMINI_API_KEY": "k"}) is None
    assert wants(ModelSpec(id="own", label="Own", runner="openai", model="m", base_url="http://x/v1"), {}) is None
    assert wants(models["gpt-luna"], codex_env) is None
    (tmp_path / "home/codex/home/auth.json").unlink()
    assert wants(models["gpt-luna"], codex_env) == ("login", "tamirhane codex-login")
    assert wants(models["gpt-luna"], {**codex_env, "TAMIRHANE_VOLUME": "tamirhane-data"}) == ("login", "docker compose run --rm tamirhane codex-login")


def test_effort_must_be_a_level_the_models_know(tmp_path):
    path = tmp_path / "models.toml"
    path.write_text('[m]\nlabel = "M"\nrunner = "claude"\nmodel = "claude-opus-5-6"\neffort = "heroic"\n', encoding="utf-8")
    with pytest.raises(ModelError) as caught:
        load_models(path)
    assert "heroic" in str(caught.value) and "xhigh" in str(caught.value)


def test_claude_model_without_the_sdk_says_how_to_get_it(monkeypatch):
    monkeypatch.setitem(sys.modules, "claude_agent_sdk", None)  # as if it were not installed
    monkeypatch.delitem(sys.modules, "tamirhane.llm.claude_sdk", raising=False)
    with pytest.raises(ModelError) as caught:
        build_runner(load_models()["claude-opus"])
    assert "tamirhane[claude]" in str(caught.value)


def test_key_variables_lose_stray_whitespace_and_empty_ones_are_dropped():
    # A `.env` saved on Windows leaves a carriage return behind; a `KEY=` line left blank leaves an empty variable.
    env = {"GEMINI_API_KEY": "abc\r", "CLAUDE_CODE_OAUTH_TOKEN": "  ", "ANTHROPIC_API_KEY": "", "MY_KEY": " k ", "PATH": " /bin ", "OTHER_API_KEY": " x "}
    models = load_models()
    models["own"] = ModelSpec(id="own", label="Own", runner="openai", model="m", base_url="http://x/v1", api_key_env="MY_KEY")

    tidy_keys(env, models)

    assert env == {"GEMINI_API_KEY": "abc", "MY_KEY": "k", "PATH": " /bin ", "OTHER_API_KEY": " x "}  # only the variables the models read are touched


def test_claude_keys_are_tidied_even_when_no_model_names_them():
    env = {CLAUDE_KEYS[0]: "token\n", CLAUDE_KEYS[1]: "\t"}
    tidy_keys(env, {})
    assert env == {CLAUDE_KEYS[0]: "token"}
