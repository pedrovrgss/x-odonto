from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from pathlib import Path

from x_odonto.core.paths import default_data_dir, preferences_path
from x_odonto.storage.database import initialize_database

CONFIG_FILE_NAME = "config.json"
DATABASE_FILE_NAME = "x_odonto.sqlite"


@dataclass(frozen=True)
class AppConfig:
    data_dir: Path
    patients_dir: Path
    backups_dir: Path
    database_path: Path

    def to_json(self) -> dict[str, str]:
        return {key: str(value) for key, value in asdict(self).items()}


def build_app_config(data_dir: Path | None = None) -> AppConfig:
    root = data_dir or read_configured_data_dir() or default_data_dir()
    return AppConfig(
        data_dir=root.expanduser(),
        patients_dir=root / "pacientes",
        backups_dir=root / "backups",
        database_path=root / DATABASE_FILE_NAME,
    )


def ensure_app_config(
    data_dir: Path | None = None,
    *,
    persist_preference: bool | None = None,
) -> AppConfig:
    config = build_app_config(data_dir)
    config.data_dir.mkdir(parents=True, exist_ok=True)
    config.patients_dir.mkdir(parents=True, exist_ok=True)
    config.backups_dir.mkdir(parents=True, exist_ok=True)
    write_config_file(config)
    should_persist = data_dir is None if persist_preference is None else persist_preference
    if should_persist:
        write_preferences(config)
    initialize_database(config.database_path)
    return config


def write_config_file(config: AppConfig) -> None:
    config_path = config.data_dir / CONFIG_FILE_NAME
    config_path.write_text(
        json.dumps(config.to_json(), indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def read_configured_data_dir() -> Path | None:
    path = preferences_path()
    if not path.is_file():
        return None

    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    data_dir = raw.get("data_dir")
    return Path(data_dir).expanduser() if data_dir else None


def write_preferences(config: AppConfig) -> None:
    path = preferences_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"data_dir": str(config.data_dir)}, indent=2, ensure_ascii=True) + "\n",
        encoding="utf-8",
    )


def change_data_dir(data_dir: Path) -> AppConfig:
    return ensure_app_config(data_dir, persist_preference=True)
