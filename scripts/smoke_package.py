"""Rauchtest für das gepackte Programm: Mock und Panel aus dist/verse-cockpit starten, Einrichtung durchspielen.

    python scripts/smoke_package.py [Pfad zum Programmordner]

Prüft ohne Spiel und ohne Python-Umgebung des Projekts: Panel startet ohne Passphrase, zeigt am PC die Einrichtung,
speichert die Passphrase in einem Testordner, verbindet sich mit dem Mock und lädt dessen Aktionen.
"""

import http.cookiejar
import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TOKEN = "smoke-token"
PASS = "smoke-pass"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port: int, timeout: float = 30) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.2)
    raise TimeoutError(f"Port {port} wurde nicht geöffnet")


def main() -> int:
    folder = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "dist" / "verse-cockpit"
    exe = folder / ("verse-cockpit.exe" if sys.platform == "win32" else "verse-cockpit")
    if sys.platform.startswith("linux"):
        launcher = folder / "verse-cockpit.desktop"
        assert launcher.is_file() and os.access(launcher, os.X_OK), "Starter verse-cockpit.desktop fehlt oder ist nicht ausführbar"
    tmp = Path(tempfile.mkdtemp(prefix="vc-smoke-"))
    grpc_port, panel_port = free_port(), free_port()
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "SC_PANEL_TOKEN": TOKEN, "SC_TELEMETRY_ADDR": f"127.0.0.1:{grpc_port}",
           "SC_GAME_DIR": str(tmp), "XDG_CONFIG_HOME": str(tmp / "cfg"), "XDG_DATA_HOME": str(tmp / "data"),
           "XDG_STATE_HOME": str(tmp / "state"), "APPDATA": str(tmp / "cfg"), "LOCALAPPDATA": str(tmp / "data")}
    env.pop("SC_TELEMETRY_PASSPHRASE", None)
    out = open(tmp / "panel.out", "w+", encoding="utf-8")
    mock = subprocess.Popen([str(exe), "mock"], env={**env, "SC_TELEMETRY_PASSPHRASE": PASS},
                            stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
    panel = subprocess.Popen([str(exe), "panel", "--host", "127.0.0.1", "--port", str(panel_port), "--log"], env=env,
                             stdout=out, stderr=subprocess.STDOUT)
    url = f"http://127.0.0.1:{panel_port}"
    try:
        wait_port(grpc_port)
        wait_port(panel_port)
        opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
        page = opener.open(f"{url}/?token={TOKEN}", timeout=10).read().decode()
        assert 'data-i18n="setup.title"' in page, "Einrichtungsseite fehlt"
        req = urllib.request.Request(f"{url}/setup", data=json.dumps({"passphrase": PASS}).encode(), method="POST",
                                     headers={"Content-Type": "application/json", "Origin": url})
        assert json.loads(opener.open(req, timeout=10).read())["ok"], "Speichern fehlgeschlagen"
        state = ""
        for _ in range(50):
            state = json.loads(opener.open(f"{url}/setup/info", timeout=10).read())["state"]
            if state == "connected":
                break
            time.sleep(0.2)
        assert state == "connected", f"keine Verbindung zum Mock (Zustand {state})"
        assert 'id="view-onfoot"' in opener.open(f"{url}/", timeout=10).read().decode(), "Panel-Seite fehlt"
        for _ in range(50):
            out.seek(0)
            if "auslösbare Aktionen geladen" in out.read():
                break
            time.sleep(0.2)
        else:
            raise AssertionError("Aktionsliste nicht geladen")
        settings = tmp / "cfg" / "verse-cockpit" / "settings.toml"
        assert settings.is_file(), "settings.toml nicht geschrieben"
        print("Rauchtest bestanden")
        return 0
    except Exception:
        out.seek(0)
        print("Ausgabe des Panels:\n" + "".join(l for l in out.read().splitlines(True) if "token=" not in l))
        raise
    finally:
        for p in (panel, mock):
            p.terminate()
            try:
                p.wait(10)
            except subprocess.TimeoutExpired:
                p.kill()
        out.close()


if __name__ == "__main__":
    sys.exit(main())
