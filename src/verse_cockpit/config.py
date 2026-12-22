"""Konfiguration aus Umgebungsvariablen, der lokalen .env im Projektverzeichnis und settings.toml im Benutzerordner.

Zwei Betriebsarten:
- Quellcode-Checkout (pyproject.toml liegt im Projektordner): Daten in data/, Favoriten in config/panel.toml – wie bisher.
- Installiertes oder gepacktes Programm: Daten und eigene panel.toml in den üblichen Benutzerordnern des Systems,
  die mitgelieferte panel.toml als Vorgabe.
"""

import json
import os
import secrets
import sys
import tomllib
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
# Gepacktes Programm (PyInstaller): mitgelieferte Dateien liegen unter sys._MEIPASS, nicht neben dem Quellcode
BUNDLE_DIR = Path(getattr(sys, "_MEIPASS", PROJECT_ROOT))
SOURCE_CHECKOUT = not getattr(sys, "frozen", False) and (PROJECT_ROOT / "pyproject.toml").is_file()


def _user_dir(kind: str) -> Path:
    """Benutzerordner für "config" oder "data": unter Windows %APPDATA% bzw. %LOCALAPPDATA%, sonst XDG."""
    if sys.platform == "win32":
        var, fallback = ("APPDATA", "Roaming") if kind == "config" else ("LOCALAPPDATA", "Local")
        return Path(os.environ.get(var) or Path.home() / "AppData" / fallback) / "verse-cockpit"
    var, fallback = ("XDG_CONFIG_HOME", ".config") if kind == "config" else ("XDG_DATA_HOME", ".local/share")
    return Path(os.environ.get(var) or Path.home() / fallback) / "verse-cockpit"


# settings.toml liegt immer im Benutzerordner, nie im Projektordner: so landet die Passphrase nicht versehentlich im Repo
CONFIG_DIR = _user_dir("config")
SETTINGS_FILE = CONFIG_DIR / "settings.toml"
DATA_DIR = PROJECT_ROOT / "data" if SOURCE_CHECKOUT else _user_dir("data")
# Schlüssel in settings.toml → Umgebungsvariable mit gleicher Bedeutung (die Umgebungsvariable hat Vorrang)
SETTINGS_KEYS = {"telemetry_passphrase": "SC_TELEMETRY_PASSPHRASE", "telemetry_addr": "SC_TELEMETRY_ADDR",
                 "game_dir": "SC_GAME_DIR", "panel_host": "SC_PANEL_HOST", "panel_port": "SC_PANEL_PORT"}
_STATE_BASE = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state"))
STATE_DIR = _STATE_BASE / "verse-cockpit"
_OLD_STATE_DIR = _STATE_BASE / "sc-explorer"  # Name vor der Umbenennung des Projekts
DEFAULT_ADDR = "127.0.0.1:2942"

_loaded = False
_settings: dict[str, str] | None = None


def settings() -> dict[str, str]:
    """settings.toml als {Umgebungsvariable: Wert}; fehlende oder kaputte Datei → leer (mit Hinweis)."""
    global _settings
    if _settings is None:
        _settings = {}
        if SETTINGS_FILE.is_file():
            try:
                data = tomllib.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
            except (tomllib.TOMLDecodeError, UnicodeDecodeError) as err:
                print(f"WARNUNG: {SETTINGS_FILE} ist nicht lesbar und wird ignoriert ({err})", file=sys.stderr)
                data = {}
            _settings = {env: str(data[key]) for key, env in SETTINGS_KEYS.items() if key in data}
    return _settings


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


def save_settings(**values: str) -> Path:
    """Schlüssel aus SETTINGS_KEYS in settings.toml setzen (übrige Einträge bleiben), Datei nur für den Benutzer."""
    global _settings
    unknown = set(values) - set(SETTINGS_KEYS)
    if unknown:
        raise ValueError(f"unbekannte Einstellungen: {sorted(unknown)}")
    data: dict = {}
    if SETTINGS_FILE.is_file():
        try:
            data = tomllib.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (tomllib.TOMLDecodeError, UnicodeDecodeError):
            data = {}  # kaputte Datei wird ersetzt
    data.update(values)
    lines = ["# Verse Cockpit – Einstellungen (enthält die Telemetrie-Passphrase: nicht weitergeben)"]
    for key, value in data.items():
        if key in SETTINGS_KEYS and isinstance(value, (str, int)) and not isinstance(value, bool):
            lines.append(f"{key} = {json.dumps(value, ensure_ascii=False)}")  # JSON-Strings sind gültige TOML-Strings
    SETTINGS_FILE.parent.mkdir(parents=True, exist_ok=True)
    SETTINGS_FILE.touch(mode=0o600)
    os.chmod(SETTINGS_FILE, 0o600)  # auch eine schon vorhandene Datei, bevor die Passphrase hineinkommt
    SETTINGS_FILE.write_text("\n".join(lines) + "\n", encoding="utf-8")
    _settings = None
    return SETTINGS_FILE


def passphrase_source() -> str:
    """Woher die Passphrase kommt: "env" (Umgebung oder .env), "settings" oder "" (fehlt)."""
    load_env()
    env = os.environ.get("SC_TELEMETRY_PASSPHRASE", "")
    if env and not env.startswith("<"):  # "<…>" ist der Platzhalter aus .env.example
        return "env"
    return "settings" if settings().get("SC_TELEMETRY_PASSPHRASE") else ""


def get(name: str, default: str = "") -> str:
    """Umgebungsvariable (auch aus .env), sonst Wert aus settings.toml, sonst default."""
    load_env()
    return os.environ.get(name) or settings().get(name) or default


def favorites_file() -> Path:
    """Eigene panel.toml im Benutzerordner (nur außerhalb des Quellcode-Checkouts), sonst die mitgelieferte."""
    own = CONFIG_DIR / "panel.toml"
    if not SOURCE_CHECKOUT and own.is_file():
        return own
    return BUNDLE_DIR / "config" / "panel.toml"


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
