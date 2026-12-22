"""Konfiguration: Benutzerordner, settings.toml und die Wahl der panel.toml (nur synthetische Werte)."""
from __future__ import annotations

from pathlib import Path

import pytest

from verse_cockpit import config


@pytest.fixture
def settings_file(tmp_path, monkeypatch):
    """settings.toml in einem leeren Testordner; Cache und echte Umgebungsvariablen aus dem Spiel nehmen."""
    path = tmp_path / "settings.toml"
    monkeypatch.setattr(config, "SETTINGS_FILE", path)
    monkeypatch.setattr(config, "_settings", None)
    monkeypatch.setattr(config, "_loaded", True)  # keine .env aus dem Projektordner einlesen
    for env in config.SETTINGS_KEYS.values():
        monkeypatch.delenv(env, raising=False)
    return path


def test_settings_file_supplies_values(settings_file):
    settings_file.write_text('telemetry_passphrase = "from-settings"\ngame_dir = "/games/sc"\npanel_port = 8090\n',
                             encoding="utf-8")
    assert config.passphrase() == "from-settings"
    assert config.get("SC_GAME_DIR") == "/games/sc"
    assert config.get("SC_PANEL_PORT") == "8090"
    assert config.telemetry_addr() == config.DEFAULT_ADDR  # nicht gesetzt → Vorgabe


def test_environment_wins_over_settings_file(settings_file, monkeypatch):
    settings_file.write_text('telemetry_passphrase = "from-settings"\n', encoding="utf-8")
    monkeypatch.setenv("SC_TELEMETRY_PASSPHRASE", "from-env")
    assert config.passphrase() == "from-env"


def test_missing_or_broken_settings_file(settings_file, capsys):
    assert config.passphrase() == ""
    settings_file.write_text("telemetry_passphrase = \n", encoding="utf-8")
    config._settings = None
    assert config.passphrase() == ""
    assert "settings.toml" in capsys.readouterr().err


def test_user_dirs_per_platform(monkeypatch):
    monkeypatch.setattr(config.sys, "platform", "linux")
    monkeypatch.setenv("XDG_CONFIG_HOME", "/x/config")
    monkeypatch.setenv("XDG_DATA_HOME", "/x/data")
    assert config._user_dir("config") == Path("/x/config/verse-cockpit")
    assert config._user_dir("data") == Path("/x/data/verse-cockpit")
    monkeypatch.setattr(config.sys, "platform", "win32")
    monkeypatch.setenv("APPDATA", r"C:\Users\pilot\AppData\Roaming")
    monkeypatch.setenv("LOCALAPPDATA", r"C:\Users\pilot\AppData\Local")
    assert config._user_dir("config") == Path(r"C:\Users\pilot\AppData\Roaming") / "verse-cockpit"
    assert config._user_dir("data") == Path(r"C:\Users\pilot\AppData\Local") / "verse-cockpit"


def test_source_checkout_keeps_project_folders():
    # Die Tests laufen im Quellcode-Checkout: Daten und Favoriten bleiben dort, wo sie bisher lagen
    assert config.SOURCE_CHECKOUT
    assert config.DATA_DIR == config.PROJECT_ROOT / "data"
    assert config.favorites_file() == config.PROJECT_ROOT / "config" / "panel.toml"


def test_installed_app_prefers_own_panel_toml(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "SOURCE_CHECKOUT", False)
    monkeypatch.setattr(config, "CONFIG_DIR", tmp_path)
    monkeypatch.setattr(config, "BUNDLE_DIR", tmp_path / "bundle")
    assert config.favorites_file() == tmp_path / "bundle" / "config" / "panel.toml"  # noch keine eigene
    (tmp_path / "panel.toml").write_text("", encoding="utf-8")
    assert config.favorites_file() == tmp_path / "panel.toml"


def test_save_settings_keeps_other_keys_and_escapes(settings_file):
    settings_file.write_text('game_dir = "D:\\\\Games\\\\RSI"\n', encoding="utf-8")
    tricky = 'a"b\\c ü'
    config.save_settings(telemetry_passphrase=tricky)
    assert config.passphrase() == tricky
    assert config.get("SC_GAME_DIR") == "D:\\Games\\RSI"
    if config.sys.platform != "win32":
        assert settings_file.stat().st_mode & 0o077 == 0  # nur für den Benutzer lesbar
    with pytest.raises(ValueError):
        config.save_settings(password="x")


def test_passphrase_source(settings_file, monkeypatch):
    assert config.passphrase_source() == ""
    config.save_settings(telemetry_passphrase="from-settings")
    assert config.passphrase_source() == "settings"
    monkeypatch.setenv("SC_TELEMETRY_PASSPHRASE", "<placeholder>")
    assert config.passphrase_source() == "settings"
    monkeypatch.setenv("SC_TELEMETRY_PASSPHRASE", "from-env")
    assert config.passphrase_source() == "env"
