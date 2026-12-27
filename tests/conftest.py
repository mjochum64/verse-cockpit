"""Gemeinsame Fixtures: Mock-Server und Panel als eigene Prozesse auf freien Ports.

Die Tests brauchen weder das Spiel noch Zugangsdaten. Zustand (Token, Datenbanken) landet in einem
temporären Ordner, nicht in ~/.local/state.
"""
from __future__ import annotations

import json
import os
import queue
import re
import socket
import subprocess
import sys
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PANEL_TOKEN = "panel-test-token"


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def wait_port(port: int, timeout: float = 15) -> None:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        with socket.socket() as s:
            if s.connect_ex(("127.0.0.1", port)) == 0:
                return
        time.sleep(0.1)
    raise TimeoutError(f"Port {port} wurde nicht geöffnet")


@dataclass
class Proc:
    """Laufender Prozess, dessen Ausgabe zeilenweise mitgelesen wird."""

    popen: subprocess.Popen
    lines: queue.Queue = field(default_factory=queue.Queue)

    def __post_init__(self) -> None:
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self) -> None:
        for line in self.popen.stdout:
            self.lines.put(line)

    def wait_for(self, pattern: str, timeout: float = 10) -> re.Match:
        """Wartet auf eine Ausgabezeile, die zum Muster passt."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                line = self.lines.get(timeout=0.2)
            except queue.Empty:
                continue
            if m := re.search(pattern, line):
                return m
        raise TimeoutError(f"Keine Ausgabe passend zu {pattern!r}")

    def stop(self) -> None:
        self.popen.terminate()
        try:
            self.popen.wait(5)
        except subprocess.TimeoutExpired:
            self.popen.kill()


def _start(args: list[str], env: dict) -> Proc:
    cmd = [sys.executable, "-c", "from verse_cockpit.cli import main; raise SystemExit(main())", *args]
    return Proc(subprocess.Popen(cmd, env=env, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                 text=True, encoding="utf-8"))


@dataclass
class Stack:
    url: str
    port: int
    panel: Proc
    mock: Proc


GAME_LOG_TEMPLATE = (
    '<{ts}> [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  Log Test Contract: " [1] to queue. '
    "New queue size: 1, MissionId: [0f0f0f0f-1111-2222-3333-444444444444], ObjectiveId: []\n"
    "<{ts}> [Notice] <EndMission> Ending mission for player. MissionId[0f0f0f0f-1111-2222-3333-444444444444] "
    "Player[TestPilot] PlayerId[1] CompletionType[Complete] Reason[Mission Ended]\n"
)


def write_trade_cache(cache: Path) -> None:
    """Künstliche, frische UEX-Daten passend zum Mock (Cutlass Black bei Daymar), damit das Panel nicht ins Netz geht."""
    cache.mkdir(parents=True, exist_ok=True)
    now = time.time()

    def term(id, name, planet, moon=None):
        return {"id": id, "name": name, "nickname": name, "type": "commodity", "star_system_name": "Stanton",
                "planet_name": planet, "orbit_name": planet, "moon_name": moon, "space_station_name": None,
                "city_name": None, "outpost_name": name, "max_container_size": 32, "is_available_live": 1}

    data = {
        "terminals": [term(1, "Test Outpost Daymar", "Crusader", "Daymar"), term(2, "Test Market Area18", "ArcCorp")],
        "commodities_prices_all": [
            {"id_terminal": 1, "id_commodity": 7, "commodity_name": "Testium", "price_buy": 100, "price_sell": 0,
             "scu_buy": 1000, "scu_sell": 0, "container_sizes": "1,2,4,8,16,32", "date_modified": now - 3600},
            {"id_terminal": 2, "id_commodity": 7, "commodity_name": "Testium", "price_buy": 0, "price_sell": 150,
             "scu_buy": 0, "scu_sell": 0, "container_sizes": "1,2,4,8,16,32", "date_modified": now - 3600}],
        "vehicles": [{"name": "Cutlass Black", "name_full": "Drake Cutlass Black", "slug": "drake-cutlass-black",
                      "scu": 46, "container_sizes": "1,2,4,8,16"}],
    }
    for name, rows in data.items():
        (cache / f"uex-{name}.json").write_text(json.dumps({"fetched_at": now, "data": rows}))


@pytest.fixture(scope="session")
def stack(tmp_path_factory) -> Stack:
    """Mock-Server und Panel (mit Session-Logger) für alle Tests einer Sitzung."""
    if not (ROOT / "src/verse_cockpit/gen").is_dir():
        pytest.skip("Python-Stubs fehlen: zuerst `python scripts/gen_proto.py` ausführen")
    state = tmp_path_factory.mktemp("state")
    grpc_port, panel_port = free_port(), free_port()
    game_dir = tmp_path_factory.mktemp("LIVE")  # künstliches Game.log statt des echten aus der .env
    (game_dir / "Game.log").write_text(GAME_LOG_TEMPLATE.format(ts=time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime())))
    env = {**os.environ, "PYTHONUNBUFFERED": "1", "XDG_STATE_HOME": str(state),
           # keine echte settings.toml des Benutzers lesen
           "XDG_CONFIG_HOME": str(state / "config"), "APPDATA": str(state / "config"),
           "SC_TELEMETRY_PASSPHRASE": "mock-test-pass", "SC_TELEMETRY_ADDR": f"127.0.0.1:{grpc_port}",
           "SC_PANEL_TOKEN": PANEL_TOKEN, "SC_GAME_DIR": str(game_dir)}
    write_trade_cache(state / "cache")
    mock = _start(["mock"], env)
    wait_port(grpc_port)
    panel = _start(["panel", "--host", "127.0.0.1", "--port", str(panel_port), "--log",
                    "--session-db", str(state / "sessions.sqlite"), "--trade-cache", str(state / "cache")], env)
    try:
        wait_port(panel_port)
    except TimeoutError:
        mock.stop(); panel.stop()
        out = []
        while not panel.lines.empty():
            out.append(panel.lines.get())
        raise TimeoutError("Panel nicht gestartet. Ausgabe:\n" + "".join(out)) from None
    yield Stack(f"http://127.0.0.1:{panel_port}", panel_port, panel, mock)
    panel.stop()
    mock.stop()


@dataclass
class SetupStack:
    url: str
    port: int
    panel: Proc
    mock: Proc
    settings: Path  # settings.toml, die das Panel schreibt


@pytest.fixture
def setup_stack(tmp_path) -> SetupStack:
    """Panel ohne Passphrase (wie beim ersten Start eines Pakets) gegen einen Mock mit Passphrase."""
    if not (ROOT / "src/verse_cockpit/gen").is_dir():
        pytest.skip("Python-Stubs fehlen: zuerst `python scripts/gen_proto.py` ausführen")
    grpc_port, panel_port = free_port(), free_port()
    config_home = tmp_path / "config"
    base = {**os.environ, "PYTHONUNBUFFERED": "1", "XDG_STATE_HOME": str(tmp_path / "state"),
            "XDG_CONFIG_HOME": str(config_home), "APPDATA": str(config_home),
            "SC_TELEMETRY_ADDR": f"127.0.0.1:{grpc_port}", "SC_PANEL_TOKEN": PANEL_TOKEN, "SC_GAME_DIR": str(tmp_path)}
    mock = _start(["mock"], {**base, "SC_TELEMETRY_PASSPHRASE": "mock-setup-pass"})
    wait_port(grpc_port)
    # leer gesetzt: verhindert, dass die .env des Projektordners eine Passphrase nachlädt
    panel = _start(["panel", "--host", "0.0.0.0", "--port", str(panel_port)], {**base, "SC_TELEMETRY_PASSPHRASE": ""})
    try:
        wait_port(panel_port)
    except TimeoutError:
        mock.stop(); panel.stop()
        raise
    yield SetupStack(f"http://127.0.0.1:{panel_port}", panel_port, panel, mock, config_home / "verse-cockpit" / "settings.toml")
    panel.stop()
    mock.stop()
