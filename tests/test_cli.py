"""Kommandozeile: Verhalten ohne Befehl und bei unvollständiger Einrichtung."""
from __future__ import annotations

import subprocess
import sys

from verse_cockpit import cli


def test_no_command_shows_overview_instead_of_argparse_error():
    r = subprocess.run([sys.executable, "-c", "from verse_cockpit.cli import main; main()"],
                       capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 1
    assert "panel --log" in r.stdout and "check" in r.stdout
    assert "error" not in r.stderr and "required" not in r.stderr


def test_overview_lists_missing_setup(monkeypatch):
    monkeypatch.setattr(cli, "STUBS_ERROR", ImportError("x"))
    monkeypatch.setattr(cli.config, "passphrase", lambda: "")
    text = cli.overview()
    assert "Noch zu erledigen" in text and "gen_proto.py" in text and "SC_TELEMETRY_PASSPHRASE" in text
    assert str(cli.config.SETTINGS_FILE) in text and "telemetry_passphrase" in text


def test_overview_without_todo_when_set_up(monkeypatch):
    monkeypatch.setattr(cli, "STUBS_ERROR", None)
    monkeypatch.setattr(cli.config, "passphrase", lambda: "secret-placeholder")
    assert "Noch zu erledigen" not in cli.overview()


def test_windows_paths_in_overview(monkeypatch):
    monkeypatch.setattr(cli.sys, "platform", "win32")
    monkeypatch.setattr(cli, "STUBS_ERROR", ImportError("x"))
    text = cli.overview()
    assert r".venv\Scripts\verse-cockpit panel --log" in text and r".venv\Scripts\python scripts\gen_proto.py" in text


def test_packaged_app_without_command_starts_panel(monkeypatch):
    seen = {}
    monkeypatch.setattr(cli.sys, "frozen", True, raising=False)
    monkeypatch.setattr(cli.sys, "argv", ["verse-cockpit"])
    monkeypatch.setattr(cli, "STUBS_ERROR", None)
    monkeypatch.setattr(cli, "cmd_panel", lambda args: seen.update(vars(args)) or 0)
    try:
        cli.main()
    except SystemExit as e:
        assert e.code == 0
    assert seen["cmd"] == "panel" and seen["log"] and seen["open"]
