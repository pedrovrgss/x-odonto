from pathlib import Path

from x_odonto.core.config import change_data_dir, ensure_app_config


def test_ensure_app_config_creates_expected_structure(tmp_path: Path) -> None:
    config = ensure_app_config(tmp_path / "dados")

    assert config.data_dir.is_dir()
    assert config.patients_dir.is_dir()
    assert config.backups_dir.is_dir()
    assert config.database_path.is_file()
    assert (config.data_dir / "config.json").is_file()


def test_change_data_dir_persists_preference(tmp_path: Path, monkeypatch) -> None:
    preferences_file = tmp_path / "preferences.json"
    monkeypatch.setattr("x_odonto.core.config.preferences_path", lambda: preferences_file)

    config = change_data_dir(tmp_path / "clinica")
    loaded = ensure_app_config()

    assert preferences_file.is_file()
    assert loaded.data_dir == config.data_dir
