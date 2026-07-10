from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DIR_NAME = "X-Odonto"
DATA_DIR_NAME = "x_odonto_dados"
PREFERENCES_FILE_NAME = "preferences.json"


def default_data_dir() -> Path:
    return app_config_dir() / DATA_DIR_NAME


def app_config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / APP_DIR_NAME

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DIR_NAME

    base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / APP_DIR_NAME


def preferences_path() -> Path:
    return app_config_dir() / PREFERENCES_FILE_NAME
