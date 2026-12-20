"""Session-Logger: protokolliert Kontostand, verfolgte Kontrakte, Orte, Quantum-Sprünge, Ereignisse und CrimeStat.

Gespeichert wird nur bei Änderungen, in SQLite (lokal, Lizenz §5). Der Spielername wird bewusst nicht gespeichert.

Grenzen der API (siehe docs/api-overview.md):
- Nur der *verfolgte* Kontrakt ist sichtbar.
- Ob ein Kontrakt abgeschlossen oder abgebrochen wurde, meldet die API nicht. Der Logger schätzt das.
  Liest das Panel das Game.log mit (feed_log), kommen alle angenommenen Aufträge und ihr echtes Ergebnis dazu.
  Log und Telemetrie werden über Titel und Zeit zusammengeführt; die IDs unterscheiden sich.
- Belohnungen werden nicht gemeldet. Der Logger ordnet Kontostand-Anstiege rund um das Kontraktende zu
  (CONTRACT_PAY_BEFORE s davor bis CONTRACT_PAY_AFTER s danach), aber nur, wenn genau ein Kontrakt in Frage kommt.
"""

import sqlite3
import time
from dataclasses import dataclass, field
from pathlib import Path

from . import gamelog
from .proto import types_pb2

T = types_pb2
CONTRACT_PAY_BEFORE = 10.0
CONTRACT_PAY_AFTER = 60.0
COMMIT_INTERVAL = 5.0
VALID_SINCE = 1_500_000_000  # 2017: kleinere Werte sind keine Unix-Zeit

OUTCOME_DONE = "vermutlich abgeschlossen"
OUTCOME_UNCLEAR = "beendet, unklar"
OUTCOME_OPEN = "offen bei Sitzungsende"
# Aus dem Game.log, also sicher
OUTCOME_COMPLETED = "abgeschlossen"
OUTCOME_ABANDONED = "abgebrochen"
OUTCOME_FAILED = "fehlgeschlagen"
OUTCOME_WITHDRAWN = "zurückgezogen"
LOG_OUTCOMES = {gamelog.COMPLETED: OUTCOME_COMPLETED, gamelog.ABANDONED: OUTCOME_ABANDONED,
                gamelog.FAILED: OUTCOME_FAILED, gamelog.WITHDRAWN: OUTCOME_WITHDRAWN}
FINAL_OUTCOMES = tuple(LOG_OUTCOMES.values())
_FINAL_SQL = "(" + ",".join(f"'{o}'" for o in FINAL_OUTCOMES) + ")"
MATCH_WINDOW = 15.0  # s: Log-Ende und Verschwinden des verfolgten Kontrakts gelten als dasselbe Ereignis

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id INTEGER PRIMARY KEY,
    started_at REAL NOT NULL,          -- Unix-Sekunden (Spielzeit des ersten Frames)
    ended_at REAL,
    shard TEXT,
    uec_start INTEGER,
    uec_end INTEGER,
    source TEXT                        -- NULL: Telemetrie; "log": aus einem alten Game.log importiert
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
    location_end TEXT,
    log_mission_id TEXT,               -- MissionId aus dem Game.log (nicht dieselbe wie contract_id)
    log_final INTEGER                  -- 1: Ergebnis aus EndMission (hat Vorrang vor MissionEnded)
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
    for table, col, typ in (("contracts", "log_mission_id", "TEXT"), ("contracts", "log_final", "INTEGER"),
                            ("sessions", "source", "TEXT")):  # ältere Datenbanken
        if col not in {r[1] for r in db.execute(f"PRAGMA table_info({table})")}:
            db.execute(f"ALTER TABLE {table} ADD COLUMN {col} {typ}")
    return db


def _same_title(a: str | None, b: str | None) -> bool:
    return bool(a and b) and a.strip().casefold() == b.strip().casefold()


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
        self._log_backlog: list = []  # Log-Ereignisse vor Sitzungsbeginn
        self.verbose = True

    # ---- Hilfen ------------------------------------------------------------
    def _x(self, sql: str, params: tuple = ()) -> int:
        return self.db.execute(sql, params).lastrowid

    def _loc(self) -> str | None:
        return self.s.location[0] if self.s.location else None

    def _start_session(self, ts: float) -> None:
        self.session_id = self._x("INSERT INTO sessions(started_at) VALUES (?)", (ts,))
        print(f"[session] Sitzung {self.session_id} gestartet → {self.db_path}")
        backlog, self._log_backlog = self._log_backlog, []
        for ev in backlog:
            self.feed_log(ev)

    # ---- Frame-Verarbeitung -------------------------------------------------
    def feed(self, frame) -> None:
        ts = frame.header.game_time_unix_ms / 1000
        if ts < VALID_SINCE:  # manche Frames tragen keine Uhrzeit (0 oder Zeit seit Spielstart)
            ts = time.time()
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
            rows = {p.row for p in self.s.pending}
            if len(rows) == 1:  # Einnahme kurz nach genau einem Kontraktende → diesem Kontrakt zuordnen
                self._attribute(rows.pop(), delta, row)
            elif not rows:
                self.s.recent_income.append((ts, delta, row))
        self.s.recent_income = [x for x in self.s.recent_income if ts - x[0] <= CONTRACT_PAY_BEFORE]

    def _attribute(self, contract_row: int, amount: int, balance_row: int) -> None:
        self.db.execute(
            f"""UPDATE contracts SET reward_estimate = reward_estimate + ?,
                   outcome = CASE WHEN outcome IN {_FINAL_SQL} THEN outcome ELSE ? END WHERE id = ?""",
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
        if cur is None and (row := self._log_row_for(d.title, ts)):
            self.db.execute("UPDATE contracts SET contract_id = ?, giver = ? WHERE id = ?",
                            (d.contract_id or None, d.giver_name or None, row))
            cur = self.s.contract = _Contract(row=row, key=key)
            print(f"[session] Kontrakt verfolgt: {d.title}")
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
        final = self.db.execute("SELECT outcome FROM contracts WHERE id = ?", (cur.row,)).fetchone()[0]
        if final in FINAL_OUTCOMES:  # das Log war schneller: Ergebnis steht schon fest
            self.db.execute("UPDATE contracts SET last_seen = ?, uec_end = ?, location_end = COALESCE(location_end, ?) WHERE id = ?",
                            (ts, self.s.uec, self._loc(), cur.row))
            return
        outcome = OUTCOME_DONE if cur.total and cur.completed >= cur.total else OUTCOME_UNCLEAR
        self.db.execute(
            "UPDATE contracts SET ended_at = ?, outcome = ?, uec_end = ?, location_end = ? WHERE id = ?",
            (ts, outcome, self.s.uec, self._loc(), cur.row),
        )
        self._pay_window(cur.row, ts)
        print(f"[session] Kontrakt beendet ({outcome}): {cur.key[1]}")

    def _pay_window(self, row: int, ts: float) -> None:
        """Einnahmen kurz vor dem Ende zuordnen und das Fenster für spätere Einnahmen öffnen."""
        if not any(p.row == row for p in self.s.pending):
            for its, amount, brow in self.s.recent_income:  # Auszahlung kam kurz vor dem Ende (oder vor der Logzeile)
                if -CONTRACT_PAY_AFTER <= ts - its <= CONTRACT_PAY_BEFORE:
                    self._attribute(row, amount, brow)
            self.s.recent_income.clear()
            self.s.pending.append(_Pending(row, ts))

    # ---- Game.log ------------------------------------------------------------
    def _log_row_for(self, title: str, ts: float) -> int | None:
        """Offene, aus dem Log angelegte Zeile dieser Sitzung mit gleichem Titel (noch ohne Telemetrie)."""
        rows = self.db.execute(
            "SELECT id, title FROM contracts WHERE session_id = ? AND log_mission_id IS NOT NULL AND contract_id IS NULL "
            "AND ended_at IS NULL AND first_seen <= ? ORDER BY first_seen DESC", (self.session_id, ts + MATCH_WINDOW)).fetchall()
        return next((r[0] for r in rows if _same_title(r[1], title)), None)

    def feed_log(self, ev) -> None:
        """Ereignis aus dem Game.log (gamelog.LogEvent) übernehmen."""
        if self.session_id is None:
            self._log_backlog.append(ev)
            return
        if ev.kind == "accepted":
            self._log_accepted(ev)
        elif ev.kind == "ended":
            self._log_ended(ev)

    def _log_accepted(self, ev) -> None:
        known = self.db.execute("SELECT id, ended_at FROM contracts WHERE log_mission_id = ?", (ev.mission_id,)).fetchone()
        if known:  # schon bekannt (Panel neu gestartet, Log von vorn gelesen, Meldung wiederholt)
            if known[1] is not None and ev.ts > known[1] + 1:  # nach dem Ende erneut angenommen: wieder offen
                self.db.execute("UPDATE contracts SET ended_at = NULL, outcome = NULL, log_final = NULL, reward_estimate = 0 "
                                "WHERE id = ?", (known[0],))
                self.db.execute("UPDATE balance SET contract_row = NULL WHERE contract_row = ?", (known[0],))
            return
        # Verfolgter Kontrakt ohne Log-ID mit gleichem Titel, der nicht vor der Annahme endete:
        # entweder war die Telemetrie schneller, oder der Auftrag wurde erst später verfolgt (Import).
        cands = self.db.execute(
            "SELECT id, title FROM contracts WHERE session_id = ? AND log_mission_id IS NULL AND contract_id IS NOT NULL "
            "AND first_seen >= ? AND (ended_at IS NULL OR ended_at >= ?) ORDER BY first_seen",
            (self.session_id, ev.ts - MATCH_WINDOW, ev.ts)).fetchall()
        row = next((r[0] for r in cands if _same_title(r[1], ev.title)), None)
        if row is not None:
            self.db.execute("UPDATE contracts SET log_mission_id = ?, first_seen = MIN(first_seen, ?) WHERE id = ?",
                            (ev.mission_id, ev.ts, row))
            return
        self._x("""INSERT INTO contracts(session_id, title, first_seen, last_seen, uec_start, location_start, log_mission_id)
                   VALUES (?,?,?,?,?,?,?)""",
                (self.session_id, ev.title, ev.ts, ev.ts, self.s.uec, self._loc(), ev.mission_id))
        if self.verbose:
            print(f"[session] Auftrag angenommen (Game.log): {ev.title}")

    def _log_ended(self, ev) -> None:
        r = self.db.execute("SELECT id, title, log_final, outcome FROM contracts WHERE log_mission_id = ?",
                            (ev.mission_id,)).fetchone()
        if r is None:
            r = self._adopt_unknown_end(ev)
            if r is None:
                return
        row, title, log_final, old = r
        if log_final and not ev.final:
            return  # EndMission war schon da und ist genauer
        outcome = LOG_OUTCOMES.get(ev.result, OUTCOME_UNCLEAR)
        self.db.execute(
            "UPDATE contracts SET outcome = ?, log_final = ?, ended_at = COALESCE(ended_at, ?), last_seen = MAX(COALESCE(last_seen, 0), ?), "
            "uec_end = COALESCE(uec_end, ?), location_end = COALESCE(location_end, ?) WHERE id = ?",
            (outcome, 1 if ev.final else None, ev.ts, ev.ts, self.s.uec, self._loc(), row))
        if outcome == OUTCOME_COMPLETED:  # alte, beim Start nachgelesene Zeilen fallen aus dem Zeitfenster
            self._pay_window(row, ev.ts)
        else:  # kein Geld für abgebrochene Aufträge; Zuordnung zurücknehmen, falls schon geschehen
            self.s.pending = [p for p in self.s.pending if p.row != row]
            self.db.execute("UPDATE balance SET contract_row = NULL WHERE contract_row = ?", (row,))
            self.db.execute("UPDATE contracts SET reward_estimate = 0 WHERE id = ?", (row,))
        if old != outcome and self.verbose:
            print(f"[session] Auftrag beendet (Game.log, {outcome}): {title}")

    def _adopt_unknown_end(self, ev):
        """Ende eines Auftrags, dessen Annahme nicht in diesem Log steht (z. B. aus einer früheren Spielsitzung):
        nur übernehmen, wenn genau ein verfolgter Kontrakt ohne Log-ID zur gleichen Zeit endete."""
        rows = self.db.execute(
            "SELECT id, title, log_final, outcome FROM contracts WHERE session_id = ? AND log_mission_id IS NULL "
            "AND ended_at IS NOT NULL AND ABS(ended_at - ?) <= ?", (self.session_id, ev.ts, MATCH_WINDOW)).fetchall()
        if len(rows) != 1:
            return None
        self.db.execute("UPDATE contracts SET log_mission_id = ? WHERE id = ?", (ev.mission_id, rows[0][0]))
        return rows[0]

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
            self.db.execute(
                f"UPDATE contracts SET outcome = ? WHERE session_id = ? AND ended_at IS NULL "
                f"AND (outcome IS NULL OR outcome NOT IN {_FINAL_SQL})", (OUTCOME_OPEN, sid))
            self.db.execute("UPDATE locations SET left_at = ? WHERE session_id = ? AND left_at IS NULL", (ts, sid))
            self.db.execute("UPDATE quantum_jumps SET ended = ? WHERE session_id = ? AND ended IS NULL", (ts, sid))
            print(f"[session] Sitzung {sid} gespeichert")
        self.flush()
        self.db.close()


def import_logs(db_path: Path, game_dir: str | None = None) -> int:
    """Aufträge aus Game.log und logbackups/ nachtragen. Jeder Spiellauf wird der Telemetrie-Sitzung zugeordnet,
    die sich zeitlich am meisten mit ihm überschneidet, sonst bekommt er eine eigene Sitzung (source = "log").
    Mehrfaches Importieren ändert nichts (Abgleich über die MissionId)."""
    log, source = gamelog.find_log(game_dir)
    if log is None:
        print(f"[import] {source}")
        return 1
    print(f"[import] Spielordner: {log.parent} ({source})")
    lg = SessionLogger(db_path)
    lg.verbose = False
    total_new = 0
    try:
        for path in gamelog.all_logs(log):
            first, last, events = gamelog.scan_file(path)
            if not events:
                continue
            before = lg.db.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
            # Sitzungsende robust bestimmen: ältere Datenbanken können ein falsches ended_at enthalten
            hit = lg.db.execute(
                """SELECT id, MIN(e, ?) - MAX(started_at, ?) AS overlap FROM (
                     SELECT s.id, s.started_at, MAX(s.started_at, COALESCE(s.ended_at, 0),
                       COALESCE((SELECT MAX(ts) FROM balance b WHERE b.session_id = s.id), 0),
                       COALESCE((SELECT MAX(last_seen) FROM contracts c WHERE c.session_id = s.id), 0)) AS e
                     FROM sessions s WHERE s.source IS NULL)
                   WHERE started_at <= ? AND e >= ? ORDER BY overlap DESC LIMIT 1""",
                (last, first, last, first)).fetchone()
            if hit:
                lg.session_id, target = hit[0], f"Sitzung {hit[0]} (Telemetrie)"
            else:
                row = lg.db.execute("SELECT id FROM sessions WHERE source = 'log' AND started_at = ?", (first,)).fetchone()
                lg.session_id = row[0] if row else lg._x(
                    "INSERT INTO sessions(started_at, ended_at, source) VALUES (?,?,'log')", (first, last))
                target = f"Sitzung {lg.session_id} (Game.log)"
            lg.last_ts = last
            for ev in events:
                lg.feed_log(ev)
            if not hit:  # Spiellauf vorbei: was hier nicht endete, war bei Spielende offen
                lg.db.execute(f"UPDATE contracts SET outcome = ? WHERE session_id = ? AND ended_at IS NULL "
                              f"AND (outcome IS NULL OR outcome NOT IN {_FINAL_SQL})", (OUTCOME_OPEN, lg.session_id))
            new = lg.db.execute("SELECT COUNT(*) FROM contracts").fetchone()[0] - before
            total_new += new
            accepted = sum(e.kind == "accepted" for e in events)
            print(f"[import] {path.name}: {accepted} angenommen, {new} neu → {target}")
        lg.db.commit()
    finally:
        lg.db.close()
    print(f"[import] fertig: {total_new} Aufträge neu in {db_path}")
    return 0


def start_gamelog(logger: "SessionLogger", game_dir: str | None = None):
    """Game.log suchen und mitlesen lassen; gibt die asyncio-Task zurück oder None, wenn kein Log da ist."""
    import asyncio
    path, source = gamelog.find_log(game_dir)
    if path is None:
        print(f"[gamelog] {source} – Kontrakt-Ergebnisse bleiben Schätzungen")
        return None
    print(f"[gamelog] lese {path} ({source})")

    def on_event(ev) -> None:
        try:
            logger.feed_log(ev)
        except Exception as err:  # Fehler im Log-Teil dürfen das Logging nicht stoppen
            print(f"[gamelog] FEHLER bei {ev.kind}: {err!r}")

    return asyncio.create_task(gamelog.follow(path, on_event))


async def record(client, db_path: Path, game_dir: str | None = None) -> None:
    """Eigenständiger Betrieb ohne Panel."""
    import asyncio
    logger = SessionLogger(db_path)
    log_task = start_gamelog(logger, game_dir)

    def on_status(state: str, detail: str, code: str = "") -> None:
        print(f"[session] {state}: {detail}")

    try:
        async for frame in client.frames(on_status=on_status):
            logger.feed(frame)
    except asyncio.CancelledError:
        pass
    finally:
        if log_task:
            log_task.cancel()
        logger.close()
