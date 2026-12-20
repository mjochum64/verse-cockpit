"""Auswertungen für den Session-Logger: Datenfunktionen (für Panel-API) und Textausgabe (für die CLI)."""

import sqlite3
from datetime import datetime
from pathlib import Path

from .sessionlog import (OUTCOME_ABANDONED, OUTCOME_COMPLETED, OUTCOME_DONE, OUTCOME_FAILED, OUTCOME_OPEN,
                         OUTCOME_UNCLEAR, OUTCOME_WITHDRAWN)

# In der Datenbank stehen die Ergebnisse als deutscher Text; nach außen gehen sprachneutrale Codes.
OUTCOME_CODES = {OUTCOME_DONE: "done", OUTCOME_UNCLEAR: "unclear", OUTCOME_OPEN: "open", None: "running",
                 OUTCOME_COMPLETED: "completed", OUTCOME_ABANDONED: "abandoned", OUTCOME_FAILED: "failed",
                 OUTCOME_WITHDRAWN: "withdrawn"}
_DONE_SQL = f"('{OUTCOME_DONE}', '{OUTCOME_COMPLETED}')"  # sicher oder vermutlich abgeschlossen

MIN_RATE_SECONDS = 60  # darunter wird kein „pro Stunde“ berechnet


# ---- Datenbank ----------------------------------------------------------------
def connect(path: Path) -> sqlite3.Connection | None:
    """Nur lesend öffnen; None, wenn es noch keine Datenbank gibt."""
    if not path.is_file():
        return None
    db = sqlite3.connect(f"file:{path}?mode=ro", uri=True, timeout=5)
    db.row_factory = sqlite3.Row
    return db


def _rate(amount: float | None, seconds: float | None) -> float | None:
    if amount is None or not seconds or seconds < MIN_RATE_SECONDS:
        return None
    return amount * 3600 / seconds


# ---- Datenfunktionen ---------------------------------------------------------
def sessions_data(db: sqlite3.Connection) -> list[dict]:
    rows = db.execute(
        f"""SELECT s.*,
              (SELECT COUNT(*) FROM contracts c WHERE c.session_id = s.id) AS contracts,
              (SELECT COUNT(*) FROM contracts c WHERE c.session_id = s.id AND c.outcome IN {_DONE_SQL}) AS contracts_done,
              (SELECT COUNT(*) FROM events e WHERE e.session_id = s.id AND e.type = 'ACTOR_DEAD') AS deaths
           FROM sessions s ORDER BY s.started_at, s.id"""
    ).fetchall()
    out = []
    for r in rows:
        dur = (r["ended_at"] or r["started_at"]) - r["started_at"]
        delta = r["uec_end"] - r["uec_start"] if r["uec_start"] is not None and r["uec_end"] is not None else None
        out.append({
            "id": r["id"], "started_at": r["started_at"], "ended_at": r["ended_at"], "duration": dur,
            "shard": r["shard"], "uec_start": r["uec_start"], "uec_end": r["uec_end"], "delta": delta,
            "per_hour": _rate(delta, dur), "contracts": r["contracts"], "contracts_done": r["contracts_done"],
            "deaths": r["deaths"], "source": r["source"],
        })
    return out


def session_data(db: sqlite3.Connection, session_id: int | None) -> dict | None:
    ordered = sessions_data(db)
    sessions = {s["id"]: s for s in ordered}
    if not sessions:
        return None
    sid = session_id if session_id is not None else ordered[-1]["id"]  # zuletzt begonnene, nicht höchste ID
    if sid not in sessions:
        return None
    summary = dict(sessions[sid])
    q = lambda sql: db.execute(sql, (sid,)).fetchone()[0]  # noqa: E731
    summary["income_contracts"] = q("SELECT COALESCE(SUM(reward_estimate), 0) FROM contracts WHERE session_id = ?")
    summary["income_other"] = q("SELECT COALESCE(SUM(delta), 0) FROM balance WHERE session_id = ? AND delta > 0 AND contract_row IS NULL")
    summary["expenses"] = q("SELECT COALESCE(SUM(delta), 0) FROM balance WHERE session_id = ? AND delta < 0")
    summary["quantum_jumps"] = q("SELECT COUNT(*) FROM quantum_jumps WHERE session_id = ?")
    summary["quantum_distance_m"] = q("SELECT COALESCE(SUM(distance_m), 0) FROM quantum_jumps WHERE session_id = ?")
    summary["downs"] = q("SELECT COUNT(*) FROM events WHERE session_id = ? AND type = 'ACTOR_DOWNED'")

    contracts = []
    for c in db.execute("SELECT * FROM contracts WHERE session_id = ? ORDER BY first_seen", (sid,)):
        dur = (c["ended_at"] or c["last_seen"]) - c["first_seen"]
        contracts.append({
            "first_seen": c["first_seen"], "ended_at": c["ended_at"], "duration": dur, "title": c["title"],
            "giver": c["giver"], "completed": c["objectives_completed"] or 0, "total": c["objectives_total"] or 0,
            "outcome": c["outcome"] or "läuft", "outcome_code": OUTCOME_CODES.get(c["outcome"], "unclear"),
            "reward": c["reward_estimate"] or 0,
            "per_hour": _rate(c["reward_estimate"] or None, dur),
        })

    end = summary["ended_at"] or summary["started_at"]
    locations = [
        {"location": r["location"], "seconds": r["secs"]}
        for r in db.execute(
            """SELECT location, SUM(COALESCE(left_at, ?) - entered) AS secs FROM locations WHERE session_id = ?
               GROUP BY location ORDER BY secs DESC""", (end, sid))
    ]
    balance = [
        {"ts": r["ts"], "uec": r["uec"], "delta": r["delta"], "contract": r["contract_row"] is not None}
        for r in db.execute("SELECT * FROM balance WHERE session_id = ? ORDER BY ts", (sid,))
    ]
    return {"summary": summary, "contracts": contracts, "locations": locations, "balance": balance,
            "timeline": _timeline_items(db, sid)}


def contracts_data(db: sqlite3.Connection) -> list[dict]:
    rows = db.execute(
        f"""SELECT title, giver, COUNT(*) AS n, SUM(outcome IN {_DONE_SQL}) AS done,
                  SUM(COALESCE(ended_at, last_seen) - first_seen) AS secs, SUM(reward_estimate) AS reward
           FROM contracts GROUP BY title, giver ORDER BY reward DESC, n DESC"""
    ).fetchall()
    return [{
        "title": r["title"], "giver": r["giver"], "count": r["n"], "done": r["done"],
        "avg_duration": r["secs"] / r["n"], "reward": r["reward"], "avg_reward": r["reward"] / r["n"],
        "per_hour": _rate(r["reward"] or None, r["secs"]),
    } for r in rows]


def _timeline_items(db: sqlite3.Connection, sid: int) -> list[dict]:
    """Sprachneutrale Einträge: ts, kind und Felder je Art (Texte baut die CLI bzw. der Browser)."""
    items: list[dict] = []
    for r in db.execute("SELECT * FROM locations WHERE session_id = ?", (sid,)):
        items.append({"ts": r["entered"], "kind": "location", "location": r["location"], "armistice": bool(r["armistice"])})
    for r in db.execute("SELECT * FROM balance WHERE session_id = ? AND delta IS NOT NULL", (sid,)):
        items.append({"ts": r["ts"], "kind": "balance", "delta": r["delta"], "uec": r["uec"], "contract": r["contract_row"] is not None})
    for r in db.execute("SELECT * FROM contracts WHERE session_id = ?", (sid,)):
        items.append({"ts": r["first_seen"], "kind": "contract_start", "title": r["title"], "giver": r["giver"]})
        if r["ended_at"]:
            items.append({"ts": r["ended_at"], "kind": "contract_end", "title": r["title"],
                          "outcome": r["outcome"], "outcome_code": OUTCOME_CODES.get(r["outcome"], "unclear")})
    for r in db.execute(
        "SELECT cs.* FROM contract_steps cs JOIN contracts c ON c.id = cs.contract_row WHERE c.session_id = ?", (sid,)
    ):
        if r["objective"]:
            items.append({"ts": r["ts"], "kind": "objective", "completed": r["completed"], "total": r["total"], "text": r["objective"]})
    for r in db.execute("SELECT * FROM quantum_jumps WHERE session_id = ?", (sid,)):
        items.append({"ts": r["started"], "kind": "quantum", "destination": r["destination"], "distance_m": r["distance_m"]})
    for r in db.execute("SELECT * FROM events WHERE session_id = ?", (sid,)):
        items.append({"ts": r["ts"], "kind": "event", "event": r["type"]})
    for r in db.execute("SELECT * FROM crimestat WHERE session_id = ? AND old IS NOT NULL", (sid,)):
        items.append({"ts": r["ts"], "kind": "crime", "old": r["old"], "new": r["new"], "jurisdiction": r["jurisdiction"]})
    items.sort(key=lambda x: x["ts"])
    return items


def _timeline_text(i: dict) -> str:
    k = i["kind"]
    if k == "location":
        return f"Ort: {i['location']}" + (" (Armistice)" if i["armistice"] else "")
    if k == "balance":
        return f"{_uec(i['delta'], True)} aUEC → {_uec(i['uec'])}" + (" (Kontrakt)" if i["contract"] else "")
    if k == "contract_start":
        return f"Kontrakt verfolgt: {i['title']}" + (f" ({i['giver']})" if i["giver"] else "")
    if k == "contract_end":
        return f"Kontrakt beendet – {i['outcome']}: {i['title']}"
    if k == "objective":
        return f"  Ziel {i['completed']}/{i['total']}: {i['text']}"
    if k == "quantum":
        return f"Quantum → {i['destination'] or '?'}" + (f", {i['distance_m'] / 1e9:.1f} Gm" if i["distance_m"] else "")
    if k == "event":
        return f"Ereignis: {i['event']}"
    if k == "crime":
        return f"CrimeStat {i['old']} → {i['new']}" + (f" ({i['jurisdiction']})" if i["jurisdiction"] else "")
    return k


# ---- Textausgabe (CLI) ----------------------------------------------------------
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


def _table(rows: list[list[str]], right: set[int]) -> str:
    widths = [max(len(r[i]) for r in rows) for i in range(len(rows[0]))]
    lines = ["  ".join(c.rjust(w) if i in right else c.ljust(w) for i, (c, w) in enumerate(zip(r, widths))).rstrip()
             for r in rows]
    lines.insert(1, "-" * max(len(l) for l in lines))
    return "\n".join(lines)


def list_sessions(path: Path) -> str:
    db = connect(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    data = sessions_data(db)
    if not data:
        return "Noch keine Sitzungen."
    table = [["ID", "Start", "Dauer", "aUEC Start", "Bilanz", "pro Stunde", "Kontrakte", "Tode", "Shard"]]
    for s in data:
        table.append([str(s["id"]), _t(s["started_at"], "%Y-%m-%d %H:%M"), _dur(s["duration"]), _uec(s["uec_start"]),
                      _uec(s["delta"], True), _uec(s["per_hour"], True), str(s["contracts"]), str(s["deaths"]),
                      s["shard"] or ("Game.log" if s["source"] == "log" else "–")])
    return _table(table, right={0, 2, 3, 4, 5, 6, 7})


def report(path: Path, session_id: int | None) -> str:
    db = connect(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    d = session_data(db, session_id)
    if d is None:
        return "Sitzung nicht gefunden."
    s = d["summary"]
    lines = [
        f"Sitzung {s['id']}  ·  {_t(s['started_at'], '%Y-%m-%d %H:%M')} – {_t(s['ended_at'], '%H:%M')}  ·  Dauer {_dur(s['duration'])}"
        + (f"  ·  Shard {s['shard']}" if s["shard"] else ""),
        "",
        f"Kontostand      {_uec(s['uec_start'])} → {_uec(s['uec_end'])} aUEC   Bilanz {_uec(s['delta'], True)}   pro Stunde {_uec(s['per_hour'], True)}",
        f"  Kontrakten zugeordnet   {_uec(s['income_contracts'], True)}",
        f"  sonstige Einnahmen      {_uec(s['income_other'], True)}   (Verkäufe o. Ä., nicht zuordenbar)",
        f"  Ausgaben                {_uec(s['expenses'], True)}",
        f"Quantum-Sprünge {s['quantum_jumps']} ({s['quantum_distance_m'] / 1e9:.1f} Gm)   Tode {s['deaths']}   Downs {s['downs']}",
        "",
        "Kontrakte",
    ]
    if d["contracts"]:
        table = [["Start", "Dauer", "Titel", "Auftraggeber", "Ziele", "Ergebnis", "Ertrag (geschätzt)", "pro Stunde"]]
        for c in d["contracts"]:
            table.append([_t(c["first_seen"], "%H:%M"), _dur(c["duration"]), c["title"] or "–", c["giver"] or "–",
                          f"{c['completed']}/{c['total']}" if c["total"] else "–", c["outcome"], _uec(c["reward"], True) if c["reward"] else "–",
                          _uec(c["per_hour"], True)])
        lines.append(_table(table, right={1, 4, 6, 7}))
    else:
        lines.append("  (keine verfolgten Kontrakte)")
    lines += ["", "Zeit nach Ort"]
    if d["locations"]:
        lines.append(_table([["Ort", "Dauer"]] + [[l["location"], _dur(l["seconds"])] for l in d["locations"][:10]], right={1}))
    else:
        lines.append("  –")
    lines += ["", "Der Ertrag ist eine Schätzung. Ergebnisse mit „vermutlich“ oder „unklar“ sind geschätzt, die übrigen stammen aus dem Game.log (siehe README)."]
    return "\n".join(lines)


def contracts_summary(path: Path) -> str:
    db = connect(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    data = contracts_data(db)
    if not data:
        return "Noch keine Kontrakte."
    table = [["Titel", "Auftraggeber", "Anzahl", "abgeschl.", "Ø Dauer", "Ertrag gesamt", "Ø Ertrag", "pro Stunde"]]
    for r in data:
        table.append([r["title"] or "–", r["giver"] or "–", str(r["count"]), str(r["done"]), _dur(r["avg_duration"]),
                      _uec(r["reward"], True), _uec(r["avg_reward"], True) if r["reward"] else "–", _uec(r["per_hour"], True)])
    return _table(table, right={2, 3, 4, 5, 6, 7}) + "\n\nErtrag = geschätzt aus Kontostand-Anstiegen rund ums Kontraktende."


def timeline(path: Path, session_id: int | None) -> str:
    db = connect(path)
    if db is None:
        return f"Keine Datenbank unter {path}"
    d = session_data(db, session_id)
    if d is None:
        return "Sitzung nicht gefunden."
    s = d["summary"]
    head = f"Zeitleiste Sitzung {s['id']} ({_t(s['started_at'], '%Y-%m-%d')})"
    return "\n".join([head, "-" * len(head)] + [f"{_t(i['ts'])}  {_timeline_text(i)}" for i in d["timeline"]])
