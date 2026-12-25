"""The models Tamirhane can put behind its roles, and how to build a runner for one.

A model is a named entry in a TOML file: which runner speaks to it and where it
lives. The built-in file covers Gemini's OpenAI-compatible endpoint and Claude;
a file of the user's own adds any other endpoint without touching the code.
"""

from __future__ import annotations

import json
import os
import tomllib
from collections.abc import Mapping, MutableMapping
from dataclasses import dataclass, field
from pathlib import Path

BUILTIN = Path(__file__).parent / "models.toml"
RUNNERS = ("openai", "claude", "scripted")
EFFORTS = ("low", "medium", "high", "xhigh", "max")
CLAUDE_KEYS = ("CLAUDE_CODE_OAUTH_TOKEN", "ANTHROPIC_API_KEY")  # either one signs the Claude runner in


class ModelError(ValueError):
    pass


@dataclass(frozen=True)
class ModelSpec:
    id: str  # the name used on the command line and in results
    label: str  # the name shown to people
    runner: str  # one of RUNNERS
    model: str  # the model's name at its endpoint
    base_url: str = ""  # OpenAI-compatible endpoints only
    api_key_env: str = ""  # environment variable that holds the key; unset or empty means no key is sent
    min_interval_s: float = 0.0  # least time between two requests
    extra_body: dict = field(default_factory=dict)  # sent along with every request
    price_per_mtok: tuple[float, float] | None = None  # USD per million input and output tokens, when cost should be counted
    script: str = ""  # scripted runner only: the JSON file with each role's steps
    effort: str = ""  # claude runner only: how hard the model works (one of EFFORTS); empty leaves the model's own default


def _spec(model_id: str, raw: object, source: Path) -> ModelSpec:
    def bad(what: str) -> ModelError:
        return ModelError(f"{source}: model {model_id!r}: {what}")

    if not isinstance(raw, dict):
        raise bad("must be a table")
    for key in ("label", "runner", "model"):
        if not isinstance(raw.get(key), str) or not raw[key].strip():
            raise bad(f"needs a text value for `{key}`")
    if raw["runner"] not in RUNNERS:
        raise bad(f"unknown runner {raw['runner']!r}; the runners are: {', '.join(RUNNERS)}")
    if raw["runner"] == "openai" and not str(raw.get("base_url", "")).strip():
        raise bad("an openai runner needs `base_url`")
    if raw["runner"] == "scripted" and not str(raw.get("script", "")).strip():
        raise bad("a scripted runner needs `script`, the JSON file with the roles' steps")
    script = str((source.parent / str(raw["script"])).resolve()) if raw["runner"] == "scripted" else ""
    effort = str(raw.get("effort", "")).strip()
    if effort and effort not in EFFORTS:
        raise bad(f"unknown effort {effort!r}; the levels are: {', '.join(EFFORTS)}")
    price = raw.get("price_per_mtok")
    if price is not None and not (isinstance(price, list) and len(price) == 2 and all(isinstance(p, (int, float)) for p in price)):
        raise bad("`price_per_mtok` must be two numbers: [input, output]")
    try:
        return ModelSpec(id=model_id, label=raw["label"].strip(), runner=raw["runner"], model=raw["model"].strip(),
                         base_url=str(raw.get("base_url", "")).strip(), api_key_env=str(raw.get("api_key_env", "")).strip(),
                         min_interval_s=float(raw.get("min_interval_s", 0.0)), extra_body=dict(raw.get("extra_body", {})),
                         price_per_mtok=(float(price[0]), float(price[1])) if price is not None else None, script=script, effort=effort)
    except (TypeError, ValueError) as exc:
        raise bad(str(exc)) from None


def _read(path: Path) -> dict[str, ModelSpec]:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ModelError(f"cannot read the model file {path}: {exc.strerror or exc}") from None
    except tomllib.TOMLDecodeError as exc:
        raise ModelError(f"{path} is not valid TOML: {exc}") from None
    return {model_id: _spec(model_id, raw, path) for model_id, raw in data.items()}


def load_models(extra: Path | None = None) -> dict[str, ModelSpec]:
    """The built-in models, with those of the user's own file added on top."""
    models = _read(BUILTIN)
    if extra is not None:
        models.update(_read(extra))
    return models


def tidy_keys(env: MutableMapping[str, str], models: Mapping[str, ModelSpec]) -> None:
    """Strip stray whitespace from the variables that hold model keys, and drop the ones left empty.

    A `.env` saved with Windows line ends leaves a carriage return on every value, and a `KEY=` line left blank
    is an empty variable rather than a missing one. Neither may reach a runner as if it were a key.
    """
    for name in {*CLAUDE_KEYS, *(spec.api_key_env for spec in models.values() if spec.api_key_env)}:
        if name in env:
            value = env[name].strip()
            if value:
                env[name] = value
            else:
                del env[name]


def build_runner(spec: ModelSpec, env: Mapping[str, str] | None = None, **options):
    """A runner for this model. `options` go to the runner as they are (tests, tuning)."""
    env = os.environ if env is None else env
    if spec.runner == "openai":
        from tamirhane.llm.openai_compat import OpenAICompatRunner

        return OpenAICompatRunner(base_url=spec.base_url, model=spec.model, api_key=env.get(spec.api_key_env, "").strip() if spec.api_key_env else "",
                                  name=spec.id, min_interval_s=spec.min_interval_s, extra_body=spec.extra_body,
                                  price_per_mtok=spec.price_per_mtok, **options)
    if spec.runner == "scripted":
        from tamirhane.llm.scripted import ScriptedRunner

        try:
            script = json.loads(Path(spec.script).read_text(encoding="utf-8"))
            if not isinstance(script, dict):
                raise ValueError("the script must be an object: role id -> list of steps")
        except (OSError, ValueError) as exc:
            raise ModelError(f"model {spec.id!r}: cannot use the script {spec.script}: {exc}") from None
        return ScriptedRunner(script, name=spec.id, model=spec.model)
    try:
        from tamirhane.llm.claude_sdk import ClaudeSdkRunner
    except ImportError as exc:
        raise ModelError(f"model {spec.id!r} needs the Claude Agent SDK, which is not installed here "
                         f'(pip install "tamirhane[claude]"): {exc}') from None
    return ClaudeSdkRunner(model=spec.model, name=spec.id, **{"effort": spec.effort or None, **options})
