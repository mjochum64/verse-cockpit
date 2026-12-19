"""Performance-Logger: zeichnet GameFrame.debug (ca. 1×/s) in SQLite auf und vergleicht Läufe per Label.

Voraussetzung im Spiel: Game Telemetry Debug Info = Yes (server.game.telemetry.debug.displayinfo = 1).
"""

import asyncio
import sqlite3
import statistics
import time
from datetime import datetime
from pathlib import Path

from .client import TelemetryClient
from .proto import types_pb2

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    label TEXT NOT NULL,
    started_at TEXT NOT NULL,
    note TEXT
);
CREATE TABLE IF NOT EXISTS samples (
    session_id INTEGER NOT NULL REFERENCES sessions(id),
    t REAL NOT NULL,                -- Sekunden seit Sitzungsstart
    game_state TEXT,
    menu_open INTEGER,
    in_vehicle INTEGER,
    location TEXT,
    shard_name TEXT,
    fps REAL, frame_time_ms REAL, main_thread_ms REAL, render_thread_ms REAL, gpu_ms REAL,
    vram_used_mb INTEGER, vram_budget_mb INTEGER,
    ping_ms REAL, packet_loss_percent REAL,
    server_fps REAL, server_max_frame_time_ms REAL, server_hitch_count INTEGER
);
CREATE INDEX IF NOT EXISTS samples_session ON samples(session_id);
"""


def open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


def _location(frame) -> str:
    if not frame.HasField("actor") or not frame.actor.state.HasField("location"):
        return ""
    return " › ".join(loc.display_name or loc.id for loc in frame.actor.state.location.hierarchy)


def _sample_row(session_id: int, t: float, frame) -> tuple:
    d = frame.game.debug
    net = d.network if d.HasField("network") else None
    srv = d.server if d.HasField("server") else None
    vram = d.vram if d.HasField("vram") else None
    return (
        session_id, round(t, 2),
        types_pb2.GameState.Name(frame.game.state).removeprefix("GAME_STATE_"),
        int(frame.game.menu_open), int(frame.HasField("vehicle")),
        _location(frame), d.shard_name if d.HasField("shard_name") else None,
        d.fps, d.frame_time_ms, d.main_thread_ms, d.render_thread_ms,
        d.gpu_ms if d.HasField("gpu_ms") else None,
        vram.used_mb if vram else None, vram.budget_mb if vram else None,
        net.ping_ms if net else None, net.packet_loss_percent if net else None,
        srv.fps if srv else None, srv.max_frame_time_ms if srv else None, srv.hitch_count if srv else None,
    )


async def record(client: TelemetryClient, db_path: Path, label: str, minutes: float | None, note: str | None) -> int:
    db = open_db(db_path)
    cur = db.execute(
        "INSERT INTO sessions(label, started_at, note) VALUES (?, ?, ?)",
        (label, datetime.now().isoformat(timespec="seconds"), note),
    )
    session_id = cur.lastrowid
    db.commit()
    print(f"[perf] Sitzung {session_id} „{label}“ → {db_path}  (Strg+C beendet)")

    start = time.monotonic()
    deadline = start + minutes * 60 if minutes else None
    last_key = None
    last_print = 0.0
    warned = False
    count = 0

    def on_status(state: str, detail: str, code: str = "") -> None:
        print(f"[perf] {state}: {detail}")

    try:
        async for frame in client.frames(on_status=on_status):
            now = time.monotonic()
            if deadline and now >= deadline:
                break
            if not frame.game.HasField("debug"):
                if not warned and now - start > 5:
                    print("[perf] WARNUNG: keine Debug-Daten im Stream. Im Spiel „Game Telemetry Debug Info“ einschalten.")
                    warned = True
                continue
            d = frame.game.debug
            key = (d.fps, d.frame_time_ms, d.main_thread_ms, d.render_thread_ms)
            if key == last_key:  # Debug-Werte werden nur ~1×/s aktualisiert
                continue
            last_key = key
            db.execute(f"INSERT INTO samples VALUES ({','.join('?' * 19)})", _sample_row(session_id, now - start, frame))
            count += 1
            if count % 10 == 0:
                db.commit()
            if now - last_print >= 5:
                last_print = now
                ping = f"{d.network.ping_ms:.0f} ms" if d.HasField("network") else "–"
                print(f"[perf] {count:5d} Samples | {d.fps:5.1f} FPS | {d.frame_time_ms:5.1f} ms | Ping {ping} | {_location(frame) or '–'}")
    except asyncio.CancelledError:
        pass
    finally:
        db.commit()
        db.close()
    print(f"[perf] Sitzung {session_id} beendet: {count} Samples")
    return count


def _pct(values: list[float], p: int) -> float | None:
    if len(values) < 2:
        return values[0] if values else None
    return statistics.quantiles(values, n=100, method="inclusive")[p - 1]


def _fmt(v: float | None, digits: int = 1) -> str:
    return "–" if v is None else f"{v:.{digits}f}"


def report(db_path: Path, labels: list[str] | None, by_location: bool, include_menu: bool) -> str:
    if not db_path.is_file():
        return f"Keine Datenbank unter {db_path}"
    db = sqlite3.connect(db_path)
    where = ["1=1"] if include_menu else ["s.game_state = 'IN_GAME'", "s.menu_open = 0"]
    params: list = []
    if labels:
        where.append(f"x.label IN ({','.join('?' * len(labels))})")
        params += labels
    group_cols = "x.label" + (", s.location" if by_location else "")
    rows = db.execute(
        f"""SELECT x.label, {'s.location' if by_location else "''"}, COUNT(DISTINCT x.id),
                   group_concat(s.fps), group_concat(s.frame_time_ms), group_concat(s.ping_ms),
                   group_concat(s.packet_loss_percent), group_concat(s.server_fps), COUNT(*)
            FROM samples s JOIN sessions x ON x.id = s.session_id
            WHERE {' AND '.join(where)}
            GROUP BY {group_cols} ORDER BY {group_cols}""",
        params,
    ).fetchall()
    db.close()
    if not rows:
        return "Keine passenden Samples."

    def nums(csv: str | None) -> list[float]:
        return [float(x) for x in csv.split(",")] if csv else []

    header = ["Label"] + (["Ort"] if by_location else []) + [
        "Sitz.", "Samples", "FPS Med", "FPS P5", "FPS P1", "Frame ms Med", "Frame ms P95",
        "Ping Med", "Verlust Ø%", "Server-FPS Med",
    ]
    table = [header]
    for label, loc, sessions, fps, ft, ping, loss, sfps, n in rows:
        fps_v, ft_v, ping_v, loss_v, sfps_v = map(nums, (fps, ft, ping, loss, sfps))
        table.append(
            [label] + ([loc or "–"] if by_location else []) + [
                str(sessions), str(n),
                _fmt(statistics.median(fps_v) if fps_v else None), _fmt(_pct(fps_v, 5)), _fmt(_pct(fps_v, 1)),
                _fmt(statistics.median(ft_v) if ft_v else None), _fmt(_pct(ft_v, 95)),
                _fmt(statistics.median(ping_v) if ping_v else None, 0),
                _fmt(statistics.fmean(loss_v) if loss_v else None, 2),
                _fmt(statistics.median(sfps_v) if sfps_v else None),
            ]
        )
    widths = [max(len(r[i]) for r in table) for i in range(len(header))]
    lines = ["  ".join(c.ljust(w) if i < (2 if by_location else 1) else c.rjust(w) for i, (c, w) in enumerate(zip(r, widths)))
             for r in table]
    lines.insert(1, "-" * len(lines[0]))
    lines.append("")
    lines.append("Hinweis: Jedes Sample ist ein ~1-s-Mittelwert des Spiels. P1/P5 sind Perzentile dieser")
    lines.append("Sekundenmittel, keine echten „1 % lows“ einzelner Frames. Standardmäßig nur IN_GAME ohne Menü.")
    return "\n".join(lines)


def list_sessions(db_path: Path) -> str:
    if not db_path.is_file():
        return f"Keine Datenbank unter {db_path}"
    db = sqlite3.connect(db_path)
    rows = db.execute(
        """SELECT x.id, x.started_at, x.label, COUNT(s.t), COALESCE(MAX(s.t), 0), COALESCE(x.note, '')
           FROM sessions x LEFT JOIN samples s ON s.session_id = x.id GROUP BY x.id ORDER BY x.id"""
    ).fetchall()
    db.close()
    lines = [f"{'ID':>4}  {'Start':19}  {'Samples':>7}  {'Dauer':>7}  Label / Notiz"]
    for sid, started, label, n, dur, note in rows:
        lines.append(f"{sid:>4}  {started:19}  {n:>7}  {dur / 60:6.1f}m  {label}" + (f"  ({note})" if note else ""))
    return "\n".join(lines)
