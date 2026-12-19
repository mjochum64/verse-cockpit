"""Session-Logger: protokolliert Kontostand, verfolgte Kontrakte, Orte, Quantum-Sprünge, Ereignisse und CrimeStat.

Gespeichert wird nur bei Änderungen, in SQLite (lokal, Lizenz §5). Der Spielername wird bewusst nicht gespeichert.

Grenzen der API (siehe docs/api-overview.md):
- Nur der *verfolgte* Kontrakt ist sichtbar.
- Ob ein Kontrakt abgeschlossen oder abgebrochen wurde, meldet die API nicht. Der Logger schätzt das.
- Belohnungen werden nicht gemeldet. Der Logger ordnet Kontostand-Anstiege rund um das Kontraktende zu
  (CONTRACT_PAY_BEFORE s davor bis CONTRACT_PAY_AFTER s danach).
"""

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from .proto import types_pb2

T = types_pb2
CONTRACT_PAY_BEFORE = 10.0
CONTRACT_PAY_AFTER = 60.0
COMMIT_INTERVAL = 5.0

OUTCOME_DONE = "vermutlich abgeschlossen"
OUTCOME_UNCLEAR = "beendet, unklar"
OUTCOME_OPEN = "offen bei Sitzungsende"

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    started_at REAL NOT NULL,          -- Unix-Sekunden (Spielzeit des ersten Frames)
    ended_at REAL,
    shard TEXT,
    uec_start INTEGER,
    uec_end INTEGER
);
CREATE TABLE IF NOT EXISTS balance (
    session_id INTEGER NOT NULL,
    ts REAL NOT NULL,
    uec INTEGER NOT NULL,
    delta INTEGER,                     -- NULL beim ersten Wert der Sitzung
    location TEXT,
    contract_row INTEGER               -- einem Kontrakt zugeordnete Einnahme
);
CREATE TABLE IF NOT EXISTS contracts (
    id INTEGER PRIMARY KEY,
    session_id INTEGER NOT NULL,
    contract_id TEXT,
    title TEXT,
    giver TEXT,
    first_seen REAL NOT NULL,
    last_seen REAL,
    ended_at REAL,
    outcome TEXT,
    objectives_completed INTEGER,
    objectives_total INTEGER,
    ends_at REAL,                      -- Zeitlimit des Kontrakts (Unix-Sekunden), falls vorhanden
    uec_start INTEGER,
    uec_end INTEGER,
    reward_estimate INTEGER NOT NULL DEFAULT 0,
    location_start TEXT,
    location_end TEXT
);
CREATE TABLE IF NOT EXISTS contract_steps (
    contract_row INTEGER NOT NULL,
    ts REAL NOT NULL,
    objective TEXT,
    completed INTEGER,
    total INTEGER
);
CREATE TABLE IF NOT EXISTS locations (
    session_id INTEGER NOT NULL,
    entered REAL NOT NULL,
    left_at REAL,
    location TEXT,
    jurisdiction TEXT,
    armistice INTEGER
);
CREATE TABLE IF NOT EXISTS quantum_jumps (
    session_id INTEGER NOT NULL,
    started REAL NOT NULL,
    ended REAL,
    destination TEXT,
    distance_m REAL,
    location_start TEXT
);
CREATE TABLE IF NOT EXISTS events (
    session_id INTEGER NOT NULL,
    ts REAL NOT NULL,
    type TEXT NOT NULL,
    location TEXT
);
CREATE TABLE IF NOT EXISTS crimestat (
    session_id INTEGER NOT NULL,
    ts REAL NOT NULL,
    old INTEGER,
    new INTEGER NOT NULL,
    jurisdiction TEXT
);
"""


def open_db(path: Path) -> sqlite3.Connection:
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path)
    db.executescript(SCHEMA)
    return db


@dataclass
class _Contract:
    row: int
    key: tuple
    completed: int = 0
    total: int = 0
    last_step: tuple | None = None


@dataclass
class _Pending:
    row: int
    ended: float


@dataclass
class _State:
    uec: int | None = None
    location: tuple | None = None     # (ort, jurisdiktion, armistice)
    crime: int | None = None
    contract: _Contract | None = None
    pending: list[_Pending] = field(default_factory=list)   # beendete Kontrakte im Zuordnungsfenster
    recent_income: list[tuple[float, int, int]] = field(default_factory=list)  # (ts, betrag, rowid der balance-Zeile)
    qt_traveling: bool = False
    shard: str | None = None


def _loc_text(state) -> str:
    if not state.HasField("location"):
        return ""
    return " › ".join(l.display_name or l.id for l in state.location.hierarchy)


class SessionLogger:
    def __init__(self, db_path: Path):
        self.db = open_db(db_path)
        self.db_path = db_path
        self.session_id: int | None = None
        self.s = _State()
        self.last_ts = 0.0
        self.last_commit = time.monotonic()

    # ---- Hilfen ------------------------------------------------------------
    def _x(self, sql: str, params: tuple = ()) -> int:
        return self.db.execute(sql, params).lastrowid

    def _loc(self) -> str | None:
        return self.s.location[0] if self.s.location else None

    def _start_session(self, ts: float) -> None:
        self.session_id = self._x("INSERT INTO sessions(started_at) VALUES (?)", (ts,))
        print(f"[session] Sitzung {self.session_id} gestartet → {self.db_path}")

    # ---- Frame-Verarbeitung -------------------------------------------------
    def feed(self, frame) -> None:
        ts = frame.header.game_time_unix_ms / 1000 or time.time()
        self.last_ts = ts
        if frame.game.state != T.GAME_STATE_IN_GAME:
            return
        if self.session_id is None:
            self._start_session(ts)
        sid = self.session_id

        if frame.game.HasField("debug") and frame.game.debug.HasField("shard_name"):
            shard = frame.game.debug.shard_name
            if shard != self.s.shard:
                self.s.shard = shard
                self.db.execute("UPDATE sessions SET shard = COALESCE(shard, ?) WHERE id = ?", (shard, sid))

        self._expire_pending(ts)
        loc_now = None
        if frame.HasField("actor"):
            st = frame.actor.state
            self._location(sid, ts, st)
            loc_now = self._loc()
            self._balance(sid, ts, st.uec_balance)
            self._crimestat(sid, ts, st)
            self._contract(sid, ts, st)

        for ev in frame.events.events:
            name = T.GameEvent.GameEventType.Name(ev.type).removeprefix("GAME_EVENT_TYPE_")
            self._x("INSERT INTO events VALUES (?,?,?,?)", (sid, ts, name, loc_now))

        self._quantum(sid, ts, frame)

        if time.monotonic() - self.last_commit >= COMMIT_INTERVAL:
            self.flush()

    def _location(self, sid: int, ts: float, st) -> None:
        loc = _loc_text(st)
        if not loc:
            return
        jur = st.location.jurisdiction.display_name if st.location.HasField("jurisdiction") else None
        key = (loc, jur, int(st.location.armistice_zone))
        if key == self.s.location:
            return
        self.db.execute("UPDATE locations SET left_at = ? WHERE session_id = ? AND left_at IS NULL", (ts, sid))
        self._x("INSERT INTO locations VALUES (?,?,?,?,?,?)", (sid, ts, None, *key))
        self.s.location = key

    def _balance(self, sid: int, ts: float, uec: int) -> None:
        if uec == self.s.uec:
            return
        delta = None if self.s.uec is None else uec - self.s.uec
        if self.s.uec is None:
            self.db.execute("UPDATE sessions SET uec_start = ? WHERE id = ?", (uec, sid))
        self.s.uec = uec
        row = self._x("INSERT INTO balance VALUES (?,?,?,?,?,NULL)", (sid, ts, uec, delta, self._loc()))
        self.db.execute("UPDATE sessions SET uec_end = ? WHERE id = ?", (uec, sid))
        if delta and delta > 0:
            if self.s.pending:  # Einnahme kurz nach einem Kontraktende → diesem Kontrakt zuordnen
                self._attribute(self.s.pending[-1].row, delta, row)
            else:
                self.s.recent_income.append((ts, delta, row))
        self.s.recent_income = [x for x in self.s.recent_income if ts - x[0] <= CONTRACT_PAY_BEFORE]

    def _attribute(self, contract_row: int, amount: int, balance_row: int) -> None:
        self.db.execute(
            "UPDATE contracts SET reward_estimate = reward_estimate + ?, outcome = ? WHERE id = ?",
            (amount, OUTCOME_DONE, contract_row),
        )
        self.db.execute("UPDATE balance SET contract_row = ? WHERE rowid = ?", (contract_row, balance_row))

    def _crimestat(self, sid: int, ts: float, st) -> None:
        if st.crime_stat == self.s.crime:
            return
        jur = self.s.location[1] if self.s.location else None
        self._x("INSERT INTO crimestat VALUES (?,?,?,?,?)", (sid, ts, self.s.crime, st.crime_stat, jur))
        self.s.crime = st.crime_stat

    def _contract(self, sid: int, ts: float, st) -> None:
        cur = self.s.contract
        if not st.HasField("tracked_contract"):
            if cur:
                self._end_contract(ts)
            return
        tc = st.tracked_contract
        if not tc.HasField("details"):  # Details kommen nur 1× pro Revision – bis dahin letzten Stand behalten
            if cur:
                self.db.execute("UPDATE contracts SET last_seen = ? WHERE id = ?", (ts, cur.row))
            return
        d = tc.details
        key = (d.contract_id, d.title, d.giver_name)
        if cur and cur.key != key:
            self._end_contract(ts)
            cur = None
        if cur is None:
            row = self._x(
                """INSERT INTO contracts(session_id, contract_id, title, giver, first_seen, last_seen,
                       uec_start, location_start) VALUES (?,?,?,?,?,?,?,?)""",
                (sid, d.contract_id or None, d.title, d.giver_name or None, ts, ts, self.s.uec, self._loc()),
            )
            cur = self.s.contract = _Contract(row=row, key=key)
            print(f"[session] Kontrakt verfolgt: {d.title}")
        cur.completed, cur.total = d.objectives_completed, d.objectives_total
        self.db.execute(
            "UPDATE contracts SET last_seen = ?, objectives_completed = ?, objectives_total = ?, ends_at = ? WHERE id = ?",
            (ts, cur.completed, cur.total, d.ends_at_unix_ms / 1000 if d.HasField("ends_at_unix_ms") else None, cur.row),
        )
        step = (d.current_objective.text if d.HasField("current_objective") else None, cur.completed, cur.total)
        if step != cur.last_step:
            self._x("INSERT INTO contract_steps VALUES (?,?,?,?,?)", (cur.row, ts, *step))
            cur.last_step = step

    def _end_contract(self, ts: float) -> None:
        cur = self.s.contract
        self.s.contract = None
        outcome = OUTCOME_DONE if cur.total and cur.completed >= cur.total else OUTCOME_UNCLEAR
        self.db.execute(
            "UPDATE contracts SET ended_at = ?, outcome = ?, uec_end = ?, location_end = ? WHERE id = ?",
            (ts, outcome, self.s.uec, self._loc(), cur.row),
        )
        for its, amount, brow in self.s.recent_income:  # Auszahlung kam kurz *vor* dem Verschwinden
            if ts - its <= CONTRACT_PAY_BEFORE:
                self._attribute(cur.row, amount, brow)
        self.s.recent_income.clear()
        self.s.pending.append(_Pending(cur.row, ts))
        print(f"[session] Kontrakt beendet ({outcome}): {cur.key[1]}")

    def _expire_pending(self, ts: float) -> None:
        self.s.pending = [p for p in self.s.pending if ts - p.ended <= CONTRACT_PAY_AFTER]

    def _quantum(self, sid: int, ts: float, frame) -> None:
        q = frame.vehicle.state.quantum_travel if frame.HasField("vehicle") and frame.vehicle.state.HasField("quantum_travel") else None
        traveling = q is not None and q.state == T.QUANTUM_TRAVEL_STATE_TRAVELING
        if traveling and not self.s.qt_traveling:
            self._x(
                "INSERT INTO quantum_jumps VALUES (?,?,?,?,?,?)",
                (sid, ts, None, q.destination.display_name if q.HasField("destination") else None,
                 q.remaining_distance_m if q.HasField("remaining_distance_m") else None, self._loc()),
            )
        elif self.s.qt_traveling and not traveling:
            self.db.execute("UPDATE quantum_jumps SET ended = ? WHERE session_id = ? AND ended IS NULL", (ts, sid))
        self.s.qt_traveling = traveling

    # ---- Abschluss -----------------------------------------------------------
    def flush(self) -> None:
        if self.session_id is not None:
            self.db.execute("UPDATE sessions SET ended_at = ? WHERE id = ?", (self.last_ts, self.session_id))
        self.db.commit()
        self.last_commit = time.monotonic()

    def close(self) -> None:
        if self.session_id is not None:
            ts, sid = self.last_ts, self.session_id
            if self.s.contract:
                self.db.execute("UPDATE contracts SET outcome = ? WHERE id = ?", (OUTCOME_OPEN, self.s.contract.row))
            self.db.execute("UPDATE locations SET left_at = ? WHERE session_id = ? AND left_at IS NULL", (ts, sid))
            self.db.execute("UPDATE quantum_jumps SET ended = ? WHERE session_id = ? AND ended IS NULL", (ts, sid))
            print(f"[session] Sitzung {sid} gespeichert")
        self.flush()
        self.db.close()


async def record(client, db_path: Path) -> None:
    """Eigenständiger Betrieb ohne Panel."""
    import asyncio
    logger = SessionLogger(db_path)

    def on_status(state: str, detail: str, code: str = "") -> None:
        print(f"[session] {state}: {detail}")

    try:
        async for frame in client.frames(on_status=on_status):
            logger.feed(frame)
    except asyncio.CancelledError:
        pass
    finally:
        logger.close()
