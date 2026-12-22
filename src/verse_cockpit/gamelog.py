"""Game.log des Spiels lesen: Annahme und Ende von Aufträgen.

Das Log liegt im Spielordner (z. B. …/StarCitizen/LIVE/Game.log) und wird bei jedem Spielstart neu angelegt.
Ausgewertet werden nur wenige Zeilenarten (Stand SC 5.0):

- ``Added notification "Contract Accepted:  <Titel>: " … MissionId: [<uuid>]``
- ``<EndMission> Ending mission for player. MissionId[<uuid>] … CompletionType[Complete|Abandon|…]``
- ``<MissionEnded> … mission_id <uuid> - mission_state MISSION_STATE_<…>``

Spielername und Spieler-ID stehen ebenfalls in diesen Zeilen; sie werden nie übernommen.
Zeitstempel im Log sind UTC und passen zur Spielzeit der Telemetrie.
"""

import asyncio
import glob
import os
import re
import sys
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from . import config

LOG_NAME = "Game.log"
_RSI = os.path.join("Roberts Space Industries", "StarCitizen", "LIVE")

# Ergebnis-Codes (sprachneutral); Reihenfolge = Vorrang von EndMission vor MissionEnded
COMPLETED, ABANDONED, FAILED, WITHDRAWN = "completed", "abandoned", "failed", "withdrawn"

_TS = re.compile(r"^<(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?)Z>")
_ACCEPTED = re.compile(r'Added notification "Contract Accepted:\s+(.+?): "\s*\[\d+\].*?MissionId: \[([0-9a-f-]{36})\]')
_END = re.compile(r"<EndMission> .*?MissionId\[([0-9a-f-]{36})\].*?CompletionType\[(\w+)\]")
_ENDED = re.compile(r"<MissionEnded> .*?mission_id ([0-9a-f-]{36}) - mission_state MISSION_STATE_(\w+)")

_COMPLETION = {"complete": COMPLETED, "abandon": ABANDONED, "fail": FAILED, "failed": FAILED}
_STATE = {"COMPLETED": COMPLETED, "WITHDRAWN": WITHDRAWN, "FAILED": FAILED, "ABANDONED": ABANDONED}
NULL_ID = "00000000-0000-0000-0000-000000000000"


@dataclass(frozen=True)
class LogEvent:
    ts: float              # Unix-Sekunden
    kind: str              # "accepted" | "ended"
    mission_id: str
    title: str | None = None
    result: str | None = None
    final: bool = False    # True: aus EndMission (hat Vorrang vor MissionEnded)


def _ts(line: str) -> float | None:
    m = _TS.match(line)
    if not m:
        return None
    return datetime.fromisoformat(m.group(1) + "+00:00").timestamp()


def parse_line(line: str) -> LogEvent | None:
    """Eine Logzeile → LogEvent, oder None für alle anderen Zeilen."""
    if "Contract Accepted" not in line and "<EndMission>" not in line and "<MissionEnded>" not in line:
        return None
    ts = _ts(line)
    if ts is None:
        return None
    if m := _ACCEPTED.search(line):
        if m.group(2) == NULL_ID:
            return None
        return LogEvent(ts, "accepted", m.group(2), title=m.group(1).strip())
    if m := _END.search(line):
        return LogEvent(ts, "ended", m.group(1), result=_COMPLETION.get(m.group(2).lower(), m.group(2).lower()), final=True)
    if m := _ENDED.search(line):
        return LogEvent(ts, "ended", m.group(1), result=_STATE.get(m.group(2), m.group(2).lower()))
    return None


# ---- Pfad ---------------------------------------------------------------------
def _candidates() -> list[str]:
    if sys.platform == "win32":
        return [os.path.join(os.environ.get("ProgramFiles", r"C:\Program Files"), _RSI)]
    home = str(Path.home())
    prefixes = [
        f"{home}/Games/*/drive_c",                 # Lutris
        f"{home}/Games/*/*/drive_c",               # umu (z. B. ~/Games/umu/umu-starcitizen)
        f"{home}/.wine/drive_c",
        f"{home}/.local/share/Steam/steamapps/compatdata/*/pfx/drive_c",
        f"{home}/.steam/steam/steamapps/compatdata/*/pfx/drive_c",
    ]
    return [os.path.join(p, "Program Files", _RSI) for p in prefixes]


def _log_in(directory: Path) -> Path | None:
    """Game.log im Ordner; ein Ordner oberhalb von LIVE wird ebenfalls akzeptiert."""
    for p in (directory / LOG_NAME, directory / "LIVE" / LOG_NAME):
        if p.is_file():
            return p
    return None


def find_log(game_dir: str | None = None) -> tuple[Path | None, str]:
    """Pfad zum Game.log und Herkunft ("--game-dir", "SC_GAME_DIR", "gefunden" oder Fehlertext)."""
    explicit = [(game_dir, "--game-dir"), (config.get("SC_GAME_DIR"), "SC_GAME_DIR")]
    for value, source in explicit:
        if value:
            path = _log_in(Path(value).expanduser())
            if path:
                return path, source
            return None, f"{source} zeigt auf {value}, dort liegt kein {LOG_NAME}"
    found = [Path(p) / LOG_NAME for pattern in _candidates() for p in glob.glob(pattern)]
    found = [p for p in found if p.is_file()]
    if found:
        return max(found, key=lambda p: p.stat().st_mtime), "gefunden"
    return None, f"kein {LOG_NAME} gefunden (game_dir in settings.toml bzw. SC_GAME_DIR setzen oder --game-dir angeben)"


def scan_file(path: Path) -> tuple[float | None, float | None, list[LogEvent]]:
    """Ganze Logdatei: erster und letzter Zeitstempel sowie alle Ereignisse."""
    first = last = None
    events = []
    with open(path, "rb") as f:
        for raw in f:
            line = raw.decode("utf-8", "replace")
            ts = _ts(line)
            if ts is None:
                continue
            first = first if first is not None else ts
            last = ts
            if ev := parse_line(line):
                events.append(ev)
    return first, last, events


def all_logs(log: Path) -> list[Path]:
    """Game.log und die Sicherungen früherer Spielläufe in logbackups/ (ohne PSOCacheGen-Logs)."""
    backups = sorted((log.parent / "logbackups").glob("Game*.log"))
    return backups + [log]


# ---- Mitlesen -------------------------------------------------------------------
class LogReader:
    """Liest neue vollständige Zeilen; erkennt ein neu angelegtes Log (Spielneustart) und beginnt dann von vorn."""

    def __init__(self, path: Path):
        self.path = path
        self._ino: int | None = None
        self._pos = 0
        self._rest = b""

    def read_events(self) -> list[LogEvent]:
        try:
            st = self.path.stat()
        except FileNotFoundError:
            return []
        if st.st_ino != self._ino or st.st_size < self._pos:
            self._ino, self._pos, self._rest = st.st_ino, 0, b""
        if st.st_size == self._pos:
            return []
        with open(self.path, "rb") as f:
            f.seek(self._pos)
            data = f.read()
        self._pos += len(data)
        *lines, self._rest = (self._rest + data).split(b"\n")
        events = []
        for raw in lines:
            ev = parse_line(raw.decode("utf-8", "replace"))
            if ev:
                events.append(ev)
        return events


async def follow(path: Path, on_event, interval: float = 1.0) -> None:
    """Game.log laufend lesen (von Anfang an) und jedes Ereignis an on_event geben."""
    reader = LogReader(path)
    while True:
        for ev in reader.read_events():
            on_event(ev)
        await asyncio.sleep(interval)
