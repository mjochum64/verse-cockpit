"""Konfiguration aus Umgebungsvariablen und der lokalen .env im Projektverzeichnis."""

import os
import secrets
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
_STATE_BASE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
STATE_DIR = _STATE_BASE / "verse-cockpit"
_OLD_STATE_DIR = _STATE_BASE / "sc-explorer"  # Name vor der Umbenennung des Projekts
DEFAULT_ADDR = "127.0.0.1:2942"

_loaded = False


def load_env() -> None:
    """Liest PROJECT_ROOT/.env (KEY=VALUE). Bereits gesetzte Umgebungsvariablen haben Vorrang."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    path = PROJECT_ROOT / ".env"
    if not path.is_file():
        return
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
            value = value[1:-1]
        os.environ.setdefault(key.strip(), value)


def get(name: str, default: str = "") -> str:
    load_env()
    return os.environ.get(name, default)


def telemetry_addr() -> str:
    return get("SC_TELEMETRY_ADDR") or DEFAULT_ADDR


def passphrase() -> str:
    value = get("SC_TELEMETRY_PASSPHRASE")
    if value.startswith("<"):  # Platzhalter aus .env.example
        return ""
    return value


def panel_token() -> str:
    """Token aus SC_PANEL_TOKEN, sonst einmalig erzeugt und lokal (0600) gespeichert."""
    token = get("SC_PANEL_TOKEN")
    if token:
        return token
    path = STATE_DIR / "panel-token"
    old = _OLD_STATE_DIR / "panel-token"
    if not path.exists() and old.is_file():
        # Token aus der Zeit vor der Umbenennung übernehmen, damit gekoppelte Geräte gekoppelt bleiben
        STATE_DIR.mkdir(parents=True, exist_ok=True)
        old.replace(path)
        try:
            _OLD_STATE_DIR.rmdir()
        except OSError:
            pass
    if path.is_file():
        return path.read_text(encoding="utf-8").strip()
    STATE_DIR.mkdir(parents=True, exist_ok=True)
    token = secrets.token_urlsafe(16)
    path.touch(mode=0o600)
    path.write_text(token, encoding="utf-8")
    return token
