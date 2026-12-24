"""Chargement de la configuration : settings.toml + variables d'environnement."""

from __future__ import annotations

import tomllib
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[2]
CONFIG_DIR = PROJECT_ROOT / "config"


class EnvSettings(BaseSettings):
    """Secrets et paramÃ¨tres d'environnement (fichier .env)."""

    model_config = SettingsConfigDict(env_prefix="ONMT_", env_file=".env", extra="ignore")

    env: str = "dev"
    llm_provider: str = "mock"
    llm_base_url: str = "http://localhost:8001/v1"
    llm_api_key: str = ""
    llm_model: str = "qwen2.5-14b-instruct"
    qvd_dir: str = "data/raw"


@lru_cache
def load_settings(path: Path | None = None) -> dict[str, Any]:
    """Lit config/settings.toml."""
    path = path or CONFIG_DIR / "settings.toml"
    with path.open("rb") as f:
        return tomllib.load(f)


@lru_cache
def env() -> EnvSettings:
    return EnvSettings()
