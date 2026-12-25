"""Runtime settings, read once from environment variables."""

from __future__ import annotations

import os
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

_PROXY_KEYS = ("HTTPS_PROXY", "HTTP_PROXY", "NO_PROXY", "https_proxy", "http_proxy", "no_proxy")


@dataclass(frozen=True)
class Settings:
    home: Path  # clones, dependency environments, run outputs, caches
    volume: str | None  # Docker volume that holds `home` (compose mode); None means bind mounts
    docker_bin: str
    sandbox_user: str  # uid:gid inside sandbox containers, never root
    cpus: float
    memory: str
    pids_limit: int
    prepare_network: str  # Docker network for the dependency prepare step only
    ca_bundle: Path | None  # extra root certificates for the prepare step (corporate proxies)
    proxy_env: dict[str, str]  # passed to the prepare step only
    recipes_dir: Path | None = None  # the user's own recipes, next to the built-in ones
    models_file: Path | None = None  # the user's own models, on top of the built-in ones
    hosts: tuple[str, ...] = ()  # names the page may be opened under, besides this computer's own


def _clean(env: Mapping[str, str], key: str) -> str | None:
    value = env.get(key, "").strip()
    return value or None


def _default_sandbox_user() -> str:
    geteuid = getattr(os, "geteuid", None)
    if geteuid is None or geteuid() == 0:
        return "1000:1000"
    return f"{geteuid()}:{os.getegid()}"


def load_settings(env: Mapping[str, str] | None = None) -> Settings:
    env = os.environ if env is None else env
    ca_bundle = _clean(env, "TAMIRHANE_CA_BUNDLE")
    return Settings(
        home=Path(_clean(env, "TAMIRHANE_HOME") or "var").resolve(),
        volume=_clean(env, "TAMIRHANE_VOLUME"),
        docker_bin=_clean(env, "TAMIRHANE_DOCKER") or "docker",
        sandbox_user=_clean(env, "TAMIRHANE_SANDBOX_USER") or _default_sandbox_user(),
        cpus=float(_clean(env, "TAMIRHANE_CPUS") or 2),
        memory=_clean(env, "TAMIRHANE_MEMORY") or "2g",
        pids_limit=int(_clean(env, "TAMIRHANE_PIDS") or 512),
        prepare_network=_clean(env, "TAMIRHANE_PREPARE_NETWORK") or "bridge",
        ca_bundle=Path(ca_bundle) if ca_bundle else None,
        proxy_env={k: env[k] for k in _PROXY_KEYS if _clean(env, k)},
        recipes_dir=Path(recipes) if (recipes := _clean(env, "TAMIRHANE_RECIPES")) else None,
        models_file=Path(models) if (models := _clean(env, "TAMIRHANE_MODELS")) else None,
        hosts=tuple(name.strip() for name in env.get("TAMIRHANE_HOSTS", "").split(",") if name.strip()),
    )
