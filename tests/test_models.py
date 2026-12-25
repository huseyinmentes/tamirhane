import httpx
import pytest

from tamirhane.llm.openai_compat import OpenAICompatRunner
from tamirhane.models import ModelError, ModelSpec, build_runner, load_models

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
        assert spec.label and spec.model and spec.runner in ("openai", "claude"), spec.id
        assert (spec.runner == "openai") == bool(spec.base_url), spec.id
    assert models["gemini-flash-lite"].api_key_env == "GEMINI_API_KEY"
    assert models["claude-opus"].model == "claude-opus-5-6" and models["claude-haiku"].model == "claude-haiku-5-5"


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
