"""Auswertungen für den Session-Logger (Textausgabe)."""

import sqlite3
from datetime import datetime
from pathlib import Path


def _t(ts: float | None, fmt: str = "%H:%M:%S") -> str:
    return datetime.fromtimestamp(ts).strftime(fmt) if ts else "–"


def _dur(seconds: float | None) -> str:
    if seconds is None or seconds < 0:
        return "–"
    s = int(seconds)
    return f"{s // 3600}:{s % 3600 // 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def _uec(v: int | float | None, sign: bool = False) -> str:
    if v is None:
        return "–"
    return (f"{v:+,.0f}" if sign else f"{v:,.0f}").replace(",", ".")


def _per_hour(amount: int | None, seconds: float | None) -> str:
    if not amount or not seconds or seconds < 60:
        return "–"
    return _uec(amount * 3600 / seconds, sign=True)


def _table(rows: list[list[str]], right: set[int]) -> str:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(c.rjust(w) if i in right else c.ljust(w) for i, (c, w) in enumerate(zip(r, widths))).rstrip()
             for r in rows]
    lines.insert(1, "-" * max(len(l) for l in lines))
    return "\n".join(lines)


def _db(path: Path) -> sqlite3.Connection | None:
    if not path.is_file():
        return None
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    return db


def list_sessions(path: Path) -> str:
    db = _db(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    rows = db.execute(
        """SELECT s.*, (SELECT COUNT(*) FROM contracts c WHERE c.session_id = s.id) AS n_contracts,
                  (SELECT COUNT(*) FROM events e WHERE e.session_id = s.id AND e.type = 'ACTOR_DEAD') AS deaths
           FROM sessions s ORDER BY s.id"""
    ).fetchall()
    if not rows:
        return "Noch keine Sitzungen."
    table = [["ID", "Start", "Dauer", "aUEC Start", "Bilanz", "pro Stunde", "Kontrakte", "Tode", "Shard"]]
    for r in rows:
        dur = (r["ended_at"] or r["started_at"]) - r["started_at"]
        delta = (r["uec_end"] - r["uec_start"]) if r["uec_start"] is not None and r["uec_end"] is not None else None
        table.append([str(r["id"]), _t(r["started_at"], "%Y-%m-%d %H:%M"), _dur(dur), _uec(r["uec_start"]),
                      _uec(delta, sign=True), _per_hour(delta, dur), str(r["n_contracts"]), str(r["deaths"]), r["shard"] or "–"])
    return _table(table, right={0, 2, 3, 4, 5, 6, 7})


def _resolve(db: sqlite3.Connection, session_id: int | None) -> sqlite3.Row | None:
    if session_id is None:
        return db.execute("SELECT * FROM sessions ORDER BY id DESC LIMIT 1").fetchone()
    return db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()


def report(path: Path, session_id: int | None) -> str:
    db = _db(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    s = _resolve(db, session_id)
    if s is None:
        return "Sitzung nicht gefunden."
    sid = s["id"]
    dur = (s["ended_at"] or s["started_at"]) - s["started_at"]
    delta = (s["uec_end"] - s["uec_start"]) if s["uec_start"] is not None and s["uec_end"] is not None else None
    attributed = db.execute("SELECT COALESCE(SUM(reward_estimate), 0) FROM contracts WHERE session_id = ?", (sid,)).fetchone()[0]
    other_in = db.execute(
        "SELECT COALESCE(SUM(delta), 0) FROM balance WHERE session_id = ? AND delta > 0 AND contract_row IS NULL", (sid,)
    ).fetchone()[0]
    out_sum = db.execute("SELECT COALESCE(SUM(delta), 0) FROM balance WHERE session_id = ? AND delta < 0", (sid,)).fetchone()[0]
    counts = {r[0]: r[1] for r in db.execute("SELECT type, COUNT(*) FROM events WHERE session_id = ? GROUP BY type", (sid,))}
    qt = db.execute("SELECT COUNT(*), COALESCE(SUM(distance_m), 0) FROM quantum_jumps WHERE session_id = ?", (sid,)).fetchone()

    lines = [
        f"Sitzung {sid}  ·  {_t(s['started_at'], '%Y-%m-%d %H:%M')} – {_t(s['ended_at'], '%H:%M')}  ·  Dauer {_dur(dur)}"
        + (f"  ·  Shard {s['shard']}" if s["shard"] else ""),
        "",
        f"Kontostand      {_uec(s['uec_start'])} → {_uec(s['uec_end'])} aUEC   Bilanz {_uec(delta, True)}   pro Stunde {_per_hour(delta, dur)}",
        f"  Kontrakten zugeordnet   {_uec(attributed, True)}",
        f"  sonstige Einnahmen      {_uec(other_in, True)}   (Verkäufe o. Ä., nicht zuordenbar)",
        f"  Ausgaben                {_uec(out_sum, True)}",
        f"Quantum-Sprünge {qt[0]} ({qt[1] / 1e9:.1f} Gm)   Tode {counts.get('ACTOR_DEAD', 0)}   Downs {counts.get('ACTOR_DOWNED', 0)}",
        "",
    ]

    contracts = db.execute("SELECT * FROM contracts WHERE session_id = ? ORDER BY first_seen", (sid,)).fetchall()
    lines.append("Kontrakte")
    if contracts:
        table = [["Start", "Dauer", "Titel", "Auftraggeber", "Ziele", "Ergebnis", "Ertrag (geschätzt)", "pro Stunde"]]
        for c in contracts:
            cdur = (c["ended_at"] or c["last_seen"]) - c["first_seen"]
            table.append([_t(c["first_seen"], "%H:%M"), _dur(cdur), c["title"] or "–", c["giver"] or "–",
                          f"{c['objectives_completed'] or 0}/{c['objectives_total'] or 0}", c["outcome"] or "läuft",
                          _uec(c["reward_estimate"], True) if c["reward_estimate"] else "–",
                          _per_hour(c["reward_estimate"], cdur)])
        lines.append(_table(table, right={1, 4, 6, 7}))
    else:
        lines.append("  (keine verfolgten Kontrakte)")
    lines.append("")

    locs = db.execute(
        """SELECT location, SUM(COALESCE(left_at, ?) - entered) AS secs FROM locations WHERE session_id = ?
           GROUP BY location ORDER BY secs DESC LIMIT 10""",
        (s["ended_at"] or s["started_at"], sid),
    ).fetchall()
    lines.append("Zeit nach Ort")
    if locs:
        lines.append(_table([["Ort", "Dauer"]] + [[l["location"], _dur(l["secs"])] for l in locs], right={1}))
    else:
        lines.append("  –")
    lines.append("")
    lines.append("Ergebnis und Ertrag sind Schätzungen: Die API meldet weder Abschluss noch Belohnung (siehe README).")
    return "\n".join(lines)


def contracts_summary(path: Path) -> str:
    db = _db(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    rows = db.execute(
        f"""SELECT title, COALESCE(giver, '–') AS giver, COUNT(*) AS n,
                  SUM(outcome = '{"vermutlich abgeschlossen"}') AS done,
                  SUM(COALESCE(ended_at, last_seen) - first_seen) AS secs,
                  SUM(reward_estimate) AS reward
           FROM contracts GROUP BY title, giver ORDER BY reward DESC, n DESC"""
    ).fetchall()
    if not rows:
        return "Noch keine Kontrakte."
    table = [["Titel", "Auftraggeber", "Anzahl", "abgeschl.", "Ø Dauer", "Ertrag gesamt", "Ø Ertrag", "pro Stunde"]]
    for r in rows:
        table.append([r["title"] or "–", r["giver"], str(r["n"]), str(r["done"]), _dur(r["secs"] / r["n"]),
                      _uec(r["reward"], True), _uec(r["reward"] / r["n"], True) if r["reward"] else "–",
                      _per_hour(r["reward"], r["secs"])])
    return _table(table, right={2, 3, 4, 5, 6, 7}) + "\n\nErtrag = geschätzt aus Kontostand-Anstiegen rund ums Kontraktende."


def timeline(path: Path, session_id: int | None) -> str:
    db = _db(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    s = _resolve(db, session_id)
    if s is None:
        return "Sitzung nicht gefunden."
    sid = s["id"]
    items: list[tuple[float, str]] = []
    for r in db.execute("SELECT * FROM locations WHERE session_id = ?", (sid,)):
        armi = " (Armistice)" if r["armistice"] else ""
        items.append((r["entered"], f"Ort: {r['location']}{armi}"))
    for r in db.execute("SELECT * FROM balance WHERE session_id = ? AND delta IS NOT NULL", (sid,)):
        tag = " (Kontrakt)" if r["contract_row"] else ""
        items.append((r["ts"], f"{_uec(r['delta'], True)} aUEC → {_uec(r['uec'])}{tag}"))
    for r in db.execute("SELECT * FROM contracts WHERE session_id = ?", (sid,)):
        items.append((r["first_seen"], f"Kontrakt verfolgt: {r['title']}" + (f" ({r['giver']})" if r["giver"] else "")))
        if r["ended_at"]:
            items.append((r["ended_at"], f"Kontrakt beendet – {r['outcome']}: {r['title']}"))
    for r in db.execute(
        "SELECT cs.* FROM contract_steps cs JOIN contracts c ON c.id = cs.contract_row WHERE c.session_id = ?", (sid,)
    ):
        if r["objective"]:
            items.append((r["ts"], f"  Ziel {r['completed']}/{r['total']}: {r['objective']}"))
    for r in db.execute("SELECT * FROM quantum_jumps WHERE session_id = ?", (sid,)):
        dist = f", {r['distance_m'] / 1e9:.1f} Gm" if r["distance_m"] else ""
        items.append((r["started"], f"Quantum → {r['destination'] or '?'}{dist}"))
    for r in db.execute("SELECT * FROM events WHERE session_id = ?", (sid,)):
        items.append((r["ts"], f"Ereignis: {r['type']}"))
    for r in db.execute("SELECT * FROM crimestat WHERE session_id = ? AND old IS NOT NULL", (sid,)):
        items.append((r["ts"], f"CrimeStat {r['old']} → {r['new']}" + (f" ({r['jurisdiction']})" if r["jurisdiction"] else "")))
    items.sort(key=lambda x: x[0])
    head = f"Zeitleiste Sitzung {sid} ({_t(s['started_at'], '%Y-%m-%d')})"
    return "\n".join([head, "-" * len(head)] + [f"{_t(ts)}  {text}" for ts, text in items])
