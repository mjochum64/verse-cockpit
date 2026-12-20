"""Game.log: Parser, Mitlesen, Pfadsuche und Zusammenführung mit der Telemetrie im Session-Logger.

Alle Logzeilen sind künstlich, nachgebaut nach dem Format von SC 5.0 (ohne echte Namen oder IDs).
"""

import os
import sqlite3
import sys
from datetime import datetime, timezone
from pathlib import Path

import pytest

if not (Path(__file__).parents[1] / "src/verse_cockpit/gen").is_dir():
    pytest.skip("Python-Stubs fehlen: zuerst `python scripts/gen_proto.py` ausführen", allow_module_level=True)

from verse_cockpit import gamelog  # noqa: E402
from verse_cockpit.proto import api_pb2, types_pb2 as T  # noqa: E402
from verse_cockpit.sessionlog import SessionLogger  # noqa: E402

MID_A = "11111111-2222-3333-4444-555555555555"
MID_B = "66666666-7777-8888-9999-aaaaaaaaaaaa"
T0 = datetime(2026, 12, 19, 12, 0, 0, tzinfo=timezone.utc).timestamp()


def stamp(sec: float) -> str:
    return "<" + datetime.fromtimestamp(T0 + sec, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f")[:-3] + "Z>"


def accepted(sec: float, title: str, mid: str) -> str:
    return (f'{stamp(sec)} [Notice] <SHUDEvent_OnNotification> Added notification "Contract Accepted:  {title}: " [7] '
            f"to queue. New queue size: 1, MissionId: [{mid}], ObjectiveId: [] [Team_CoreGameplayFeatures][Missions][Comms]")


def end_mission(sec: float, mid: str, completion: str = "Complete") -> str:
    return (f"{stamp(sec)} [Notice] <EndMission> Ending mission for player. MissionId[{mid}] Player[TestPilot] "
            f"PlayerId[123] CompletionType[{completion}] Reason[Mission Ended] [Team_MissionFeatures][Missions]")


def mission_ended(sec: float, mid: str, state: str = "COMPLETED") -> str:
    return (f"{stamp(sec)} [Notice] <MissionEnded> Received MissionEnded push message for: mission_id {mid} "
            f"- mission_state MISSION_STATE_{state} [Team_GameServices][Missions]")


# ---- Parser ---------------------------------------------------------------------
def test_parse_lines():
    ev = gamelog.parse_line(accepted(5, "ICC Special Delivery", MID_A))
    assert ev == gamelog.LogEvent(T0 + 5, "accepted", MID_A, title="ICC Special Delivery")
    ev = gamelog.parse_line(end_mission(9, MID_A, "Abandon"))
    assert (ev.kind, ev.result, ev.final) == ("ended", gamelog.ABANDONED, True)
    ev = gamelog.parse_line(mission_ended(9, MID_A, "WITHDRAWN"))
    assert (ev.kind, ev.result, ev.final) == ("ended", gamelog.WITHDRAWN, False)
    # Nachfolgezeilen derselben Meldung, andere Meldungen und Prämien ohne Auftrag werden ignoriert
    assert gamelog.parse_line(f'{stamp(6)} [Notice] <UpdateNotificationItem> Notification "Contract Accepted:  X: " [7], Action: Next') is None
    assert gamelog.parse_line(accepted(5, "Awarded", gamelog.NULL_ID)) is None
    assert gamelog.parse_line(f"{stamp(1)} Log started") is None


def test_event_has_no_player_data():
    ev = gamelog.parse_line(end_mission(9, MID_A))
    assert "TestPilot" not in repr(ev) and "123" not in repr(ev).replace(MID_A, "")


# ---- Mitlesen ------------------------------------------------------------------------
def test_reader_follows_appends_and_new_log(tmp_path):
    log = tmp_path / "Game.log"
    log.write_text(accepted(1, "A", MID_A) + "\n" + end_mission(2, MID_A)[:40])  # zweite Zeile unvollständig
    r = gamelog.LogReader(log)
    assert [e.kind for e in r.read_events()] == ["accepted"]
    with open(log, "a") as f:
        f.write(end_mission(2, MID_A)[40:] + "\n")
    assert [e.kind for e in r.read_events()] == ["ended"]
    assert r.read_events() == []
    # Spielneustart: neues Log mit neuer Datei → von vorn lesen
    new = tmp_path / "Game.log.new"
    new.write_text(accepted(3, "B", MID_B) + "\n")
    os.replace(new, log)
    assert [(e.kind, e.title) for e in r.read_events()] == [("accepted", "B")]


def test_find_log_sources(tmp_path, monkeypatch):
    live = tmp_path / "LIVE"
    live.mkdir()
    (live / "Game.log").write_text("")
    assert gamelog.find_log(str(live)) == (live / "Game.log", "--game-dir")
    assert gamelog.find_log(str(tmp_path)) == (live / "Game.log", "--game-dir")  # Ordner oberhalb von LIVE
    monkeypatch.setenv("SC_GAME_DIR", str(live))
    assert gamelog.find_log() == (live / "Game.log", "SC_GAME_DIR")
    monkeypatch.setenv("SC_GAME_DIR", str(tmp_path / "missing"))
    path, msg = gamelog.find_log()
    assert path is None and "SC_GAME_DIR" in msg


@pytest.mark.skipif(sys.platform == "win32", reason="Proton-Präfixe gibt es nur unter Linux")
def test_find_log_searches_proton_prefix(tmp_path, monkeypatch):
    monkeypatch.setenv("SC_GAME_DIR", "")
    monkeypatch.setattr(gamelog.Path, "home", lambda: tmp_path)
    live = tmp_path / "Games/umu/umu-starcitizen/drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE"
    assert gamelog.find_log()[0] is None
    live.mkdir(parents=True)
    (live / "Game.log").write_text("")
    assert gamelog.find_log() == (live / "Game.log", "gefunden")


# ---- Session-Logger ---------------------------------------------------------------------
def frame(sec: float, uec: int, contract: tuple[str, int, int] | None = None, revision: int = 1):
    f = api_pb2.TelemetryStreamResponse()
    f.header.game_time_unix_ms = int((T0 + sec) * 1000)
    f.game.state = T.GAME_STATE_IN_GAME
    s = f.actor.state
    s.uec_balance = uec
    s.location.hierarchy.add(id="loc", display_name="Port")
    if contract:
        title, done, total = contract
        c = s.tracked_contract
        c.revision = revision
        c.details.contract_id = "telemetry-id"
        c.details.title = title
        c.details.objectives_completed = done
        c.details.objectives_total = total
    return f


def ev(line: str):
    return gamelog.parse_line(line)


@pytest.fixture
def logger(tmp_path):
    lg = SessionLogger(tmp_path / "s.sqlite")
    yield lg
    lg.db.close()


def rows(lg):
    lg.db.commit()
    return lg.db.execute("SELECT title, outcome, reward_estimate, log_mission_id IS NOT NULL, contract_id "
                         "FROM contracts ORDER BY id").fetchall()


def test_log_only_contracts_get_real_outcome(logger):
    logger.feed_log(ev(accepted(1, "Retake Platforms", MID_A)))  # vor Sitzungsbeginn → wird nachgeholt
    logger.feed(frame(2, 1000))
    logger.feed_log(ev(accepted(3, "A Call to Arms", MID_B)))
    logger.feed_log(ev(mission_ended(50, MID_B, "WITHDRAWN")))
    logger.feed_log(ev(end_mission(50, MID_B, "Abandon")))
    logger.feed_log(ev(mission_ended(51, MID_B, "WITHDRAWN")))  # spätere, ungenauere Zeile überschreibt nicht
    logger.close()
    db = sqlite3.connect(logger.db_path)
    got = db.execute("SELECT title, outcome FROM contracts ORDER BY id").fetchall()
    assert got == [("Retake Platforms", "offen bei Sitzungsende"), ("A Call to Arms", "abgebrochen")]


def test_tracked_contract_merges_with_log_and_gets_payout(logger):
    logger.feed(frame(0, 1000))
    logger.feed_log(ev(accepted(1, "ICC Special Delivery", MID_A)))
    logger.feed(frame(2, 1000, ("ICC Special Delivery", 0, 1)))       # Telemetrie übernimmt die Log-Zeile
    logger.feed_log(ev(end_mission(30, MID_A)))
    logger.feed(frame(30.2, 1000))                                     # verfolgter Kontrakt verschwindet
    logger.feed(frame(31, 32750))                                      # Auszahlung kurz danach
    assert rows(logger) == [("ICC Special Delivery", "abgeschlossen", 31750, 1, "telemetry-id")]


def test_telemetry_first_then_log_line_links(logger):
    logger.feed(frame(0, 1000, ("Ship In Distress", 0, 2)))
    logger.feed_log(ev(accepted(-0.3, "Ship In Distress", MID_A)))   # Logzeile kommt etwas später an
    logger.feed(frame(20, 1000))                                     # Kontrakt verschwindet, Ziele offen
    logger.feed(frame(20.5, 6000))                                   # Geld kommt vor der Logzeile an
    logger.feed_log(ev(end_mission(20.1, MID_A)))
    assert rows(logger) == [("Ship In Distress", "abgeschlossen", 5000, 1, "telemetry-id")]


def test_abandoned_contract_gets_no_money(logger):
    logger.feed(frame(0, 1000, ("Bounty", 0, 3)))
    logger.feed(frame(10, 1000))                                     # verschwindet → „beendet, unklar“
    logger.feed(frame(12, 1500))                                     # zufällige Einnahme im Zuordnungsfenster
    logger.feed_log(ev(end_mission(10.2, MID_A, "Abandon")))         # Ende ohne Annahme in diesem Log
    assert rows(logger) == [("Bounty", "abgebrochen", 0, 1, "telemetry-id")]


def test_payout_unclear_when_two_contracts_end_together(logger):
    logger.feed(frame(0, 1000))
    for mid, title in ((MID_A, "A"), (MID_B, "B")):
        logger.feed_log(ev(accepted(1, title, mid)))
        logger.feed_log(ev(end_mission(5, mid)))
    logger.feed(frame(6, 9000))
    assert [r[2] for r in rows(logger)] == [0, 0]


def test_old_log_lines_get_no_current_money(logger):
    logger.feed(frame(3600, 1000))
    logger.feed(frame(3601, 5000))                                   # aktuelle Einnahme
    logger.feed_log(ev(accepted(1, "Old", MID_A)))                   # beim Start nachgelesen: eine Stunde alt
    logger.feed_log(ev(end_mission(5, MID_A)))
    assert rows(logger) == [("Old", "abgeschlossen", 0, 1, None)]


def test_restart_does_not_duplicate(tmp_path):
    for _ in range(2):  # Panel zweimal gestartet, Log jeweils von vorn gelesen
        lg = SessionLogger(tmp_path / "s.sqlite")
        lg.feed(frame(0, 1000))
        lg.feed_log(ev(accepted(1, "A", MID_A)))
        lg.feed_log(ev(end_mission(5, MID_A)))
        lg.close()
    db = sqlite3.connect(tmp_path / "s.sqlite")
    assert db.execute("SELECT COUNT(*), MIN(outcome) FROM contracts").fetchone() == (1, "abgeschlossen")


def test_old_database_is_migrated(tmp_path):
    path = tmp_path / "old.sqlite"
    db = sqlite3.connect(path)
    db.execute("CREATE TABLE contracts (id INTEGER PRIMARY KEY, session_id INTEGER NOT NULL, contract_id TEXT, title TEXT, "
               "giver TEXT, first_seen REAL NOT NULL, last_seen REAL, ended_at REAL, outcome TEXT, objectives_completed INTEGER, "
               "objectives_total INTEGER, ends_at REAL, uec_start INTEGER, uec_end INTEGER, "
               "reward_estimate INTEGER NOT NULL DEFAULT 0, location_start TEXT, location_end TEXT)")
    db.commit()
    db.close()
    lg = SessionLogger(path)
    cols = {r[1] for r in lg.db.execute("PRAGMA table_info(contracts)")}
    assert {"log_mission_id", "log_final"} <= cols
    lg.db.close()


# ---- Import alter Logs -------------------------------------------------------------------
def write_logs(live: Path, runs: dict[str, list[str]]) -> None:
    (live / "logbackups").mkdir(parents=True, exist_ok=True)
    for name, lines in runs.items():
        target = live / name if name == "Game.log" else live / "logbackups" / name
        target.write_text("\n".join(lines) + "\n")
    (live / "logbackups" / "PSOCacheGen Build(1).log").write_text(accepted(1, "Never", MID_B) + "\n")


def test_import_backups_into_own_and_telemetry_sessions(tmp_path):
    from verse_cockpit.sessionlog import import_logs
    db_path, live = tmp_path / "s.sqlite", tmp_path / "LIVE"
    lg = SessionLogger(db_path)  # Telemetrie-Sitzung ab 1000 s, verfolgter Kontrakt ab 1300 s (nach der Annahme)
    lg.feed(frame(1000, 500))
    lg.feed(frame(1300, 500, ("Tracked Later", 0, 2)))
    lg.feed(frame(1500, 500))
    lg.feed(frame(1501, 9500))
    lg.close()
    sqlite3.connect(db_path).execute("UPDATE sessions SET ended_at = 548").connection.commit()  # kaputtes Ende (alter Fehler)
    write_logs(live, {
        "Game Build(1) 01 Aug 26 (10 00 00).log": [f"{stamp(-9000)} Log started", accepted(-8000, "Old Job", MID_A),
                                                   f"{stamp(-7000)} Log end"],
        "Game.log": [f"{stamp(1100)} Log started", accepted(1200, "Tracked Later", MID_B),
                     end_mission(1500, MID_B), f"{stamp(1600)} quit"],
    })
    assert import_logs(db_path, str(live)) == 0
    assert import_logs(db_path, str(live)) == 0  # zweiter Lauf ändert nichts
    db = sqlite3.connect(db_path)
    got = db.execute("SELECT s.source, c.title, c.outcome, c.reward_estimate FROM contracts c "
                     "JOIN sessions s ON s.id = c.session_id ORDER BY c.first_seen").fetchall()
    assert got == [("log", "Old Job", "offen bei Sitzungsende", 0),
                   (None, "Tracked Later", "abgeschlossen", 9000)]


def test_import_reaccepted_contract_is_open_again(tmp_path):
    from verse_cockpit.sessionlog import import_logs
    db_path, live = tmp_path / "s.sqlite", tmp_path / "LIVE"
    write_logs(live, {"Game.log": [accepted(1, "Retake", MID_A), end_mission(100, MID_A, "Abandon"),
                                   accepted(200, "Retake", MID_A), f"{stamp(300)} quit"]})
    import_logs(db_path, str(live))
    db = sqlite3.connect(db_path)
    assert db.execute("SELECT COUNT(*), MIN(outcome) FROM contracts").fetchone() == (1, "offen bei Sitzungsende")


def test_invalid_frame_time_is_replaced(logger):
    logger.feed(frame(0, 1000))
    f = frame(0, 1000)
    f.header.game_time_unix_ms = 548_000  # Zeit seit Spielstart statt Unix-Zeit
    logger.feed(f)
    assert logger.last_ts > 1_500_000_000
