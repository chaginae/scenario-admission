from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from scenario_admission import __version__


@dataclass(frozen=True)
class Settings:
    env: str
    service_name: str
    version: str
    host: str
    port: int
    log_level: str
    sqlite_path: str
    otel_endpoint: str
    marking_limit: int
    config_dir: Path


def default_config_dir() -> Path:
    override = os.environ.get("APP_CONFIG_DIR")
    if override:
        return Path(override)
    cwd = Path.cwd() / "configs"
    if (cwd / "dev.yaml").exists():
        return cwd
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "configs"
        if (candidate / "dev.yaml").exists():
            return candidate
    return cwd


def load_settings() -> Settings:
    env = os.environ.get("APP_ENV", "dev")
    config_dir = default_config_dir()
    path = config_dir / f"{env}.yaml"
    if not path.is_file():
        raise FileNotFoundError(f"нет конфига окружения: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}

    host = os.environ.get("APP_HOST", raw.get("host", "127.0.0.1"))
    port = int(os.environ.get("APP_PORT", raw.get("port", 8080)))
    log_level = os.environ.get("APP_LOG_LEVEL", raw.get("log_level", "info"))
    sqlite_path = os.environ.get("APP_SQLITE", raw.get("sqlite_path", "data/admission.db"))
    if "APP_OTEL_ENDPOINT" in os.environ:
        otel_endpoint = os.environ["APP_OTEL_ENDPOINT"]
    else:
        otel_endpoint = str(raw.get("otel_endpoint") or "")
    marking_limit = int(os.environ.get("APP_MARKING_LIMIT", raw.get("marking_limit", 20000)))

    return Settings(
        env=env,
        service_name=str(raw.get("service_name") or "scenario-admission"),
        version=__version__,
        host=str(host),
        port=port,
        log_level=str(log_level),
        sqlite_path=str(sqlite_path),
        otel_endpoint=otel_endpoint.strip(),
        marking_limit=marking_limit,
        config_dir=config_dir,
    )
