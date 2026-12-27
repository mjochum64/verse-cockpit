"""verse-cockpit – Kommandozeile für Cockpit-Panel, Performance-Logger, Mock und Hilfswerkzeuge."""

import argparse
import asyncio
import re
import sys
import time
from pathlib import Path

import grpc

from . import config
try:
    from .client import AuthError, TelemetryClient, describe_rpc_error, status_name
    STUBS_ERROR: ImportError | None = None
except ImportError as _err:  # Stubs fehlen: erst in main() melden, damit Übersicht und Hilfe trotzdem gehen
    STUBS_ERROR = _err
    AuthError = type("AuthError", (Exception,), {})

DEFAULT_DB = config.DATA_DIR / "perf.sqlite"
DEFAULT_FAVORITES = config.favorites_file()
DEFAULT_SESSION_DB = config.DATA_DIR / "sessions.sqlite"


def _client(args) -> TelemetryClient:
    return TelemetryClient(args.addr or config.telemetry_addr(), config.passphrase())


async def cmd_check(args) -> int:
    """Einmal verbinden, ersten Frame zusammenfassen, Aktionsliste abfragen."""
    client = _client(args)
    print(f"Verbinde mit {client.addr} …")
    try:
        frame = None
        async for f in client.frames(reconnect=False):
            frame = f
            break
        if frame is None:
            print("FEHLER: Stream ohne Frame beendet")
            return 1
        from .proto import types_pb2
        print(f"OK: Frame #{frame.header.sequence}, Spielzustand {types_pb2.GameState.Name(frame.game.state)}, "
              f"Spielmodus {frame.game.game_mode or '–'}")
        print(f"  Spielfigur: {'ja' if frame.HasField('actor') else 'nein'} | "
              f"Fahrzeug: {frame.vehicle.state.name if frame.HasField('vehicle') else 'nein'} | "
              f"Debug-Info: {'ja' if frame.game.HasField('debug') else 'nein (für Performance-Logger einschalten)'}")
        try:
            actions = await client.list_actions()
            print(f"  Auslösbare Aktionen: {len(actions)}")
        except grpc.aio.AioRpcError as err:
            print(f"  Aktionsliste: {describe_rpc_error(err)}")
        return 0
    except grpc.aio.AioRpcError as err:
        print(f"FEHLER: {describe_rpc_error(err)}")
        return 1
    finally:
        await client.close()


async def _trade_context(args) -> dict:
    """Kontostand, Schiff und Standort aus einem Telemetrie-Frame; leer, wenn das Spiel nicht erreichbar ist."""
    if args.offline or STUBS_ERROR is not None or not config.passphrase():
        return {}
    client = TelemetryClient(args.addr or config.telemetry_addr(), config.passphrase())
    try:
        async def first():
            async for f in client.frames(reconnect=False):
                return f
        frame = await asyncio.wait_for(first(), timeout=5)
    except (asyncio.TimeoutError, grpc.aio.AioRpcError, AuthError):
        return {}
    finally:
        await client.close()
    if frame is None:
        return {}
    ctx: dict = {}
    if frame.HasField("actor"):
        st = frame.actor.state
        ctx["capital"] = st.uec_balance
        ctx["location"] = [l.display_name or l.id for l in st.location.hierarchy]
    if frame.HasField("vehicle") and frame.vehicle.state.name:
        ctx["ship"] = frame.vehicle.state.name
    return ctx


async def cmd_trade(args) -> int:
    from . import trade
    ctx = await _trade_context(args)
    try:
        market = await asyncio.to_thread(trade.load_market, config.DATA_DIR / "cache", args.refresh)
    except trade.MarketError as err:
        print(f"FEHLER: {err}")
        return 1
    capital = args.capital if args.capital is not None else ctx.get("capital")
    location = [x for x in re.split(r"\s*[>›]\s*", args.at.strip()) if x] if args.at else ctx.get("location", [])
    ship_name = args.ship or ctx.get("ship")
    vehicle = trade.find_vehicle(market["vehicles"], ship_name) if ship_name else None
    scu = args.scu if args.scu is not None else (int(vehicle["scu"]) if vehicle and vehicle.get("scu") else None)
    missing = []
    if capital is None:
        missing.append("Kapital (--capital, oder Spiel mit Telemetrie starten)")
    if not scu:
        missing.append(f"Frachtraum in SCU (--scu{'; Schiff ' + repr(ship_name) + ' unbekannt oder ohne Frachtraum' if ship_name else ', --ship oder im Schiff sitzen'})")
    if missing:
        print("FEHLER: Es fehlt " + " und ".join(missing) + ".")
        return 1
    system = None if args.all_systems else (args.system or trade.location_system(market["terminals"], location))
    containers = trade._sizes(vehicle.get("container_sizes")) if vehicle and not args.scu else None
    routes = trade.find_routes(market, capital, scu, location, system, containers,
                               None if args.max_age <= 0 else args.max_age)
    if args.near_first:
        routes.sort(key=lambda r: (-r.near, -r.profit))
    src = "Telemetrie" if ctx else "Eingabe"
    print(f"Kapital {trade._money(capital)} aUEC · Frachtraum {scu} SCU"
          + (f" ({vehicle['name_full']})" if vehicle and not args.scu else "")
          + f" · Standort {' › '.join(location) or 'unbekannt'} · System {system or 'alle'} · Quelle {src}")
    print(trade.format_routes(routes, args.limit))
    age = (time.time() - min(market["fetched_at"].values())) / 60
    print(f"Daten: {trade.SOURCE}; geladen vor {age:.0f} min"
          + (f" (UEX nicht erreichbar, gespeicherte Daten: {', '.join(market['stale'])})" if market["stale"] else "") + ".")
    print("Ohne Gewähr: Preise und Bestände können sich geändert haben. Vor dem Kauf im Spiel prüfen.")
    return 0


async def cmd_actions(args) -> int:
    client = _client(args)
    try:
        actions = await client.list_actions()
    except grpc.aio.AioRpcError as err:
        print(f"FEHLER: {describe_rpc_error(err)}")
        return 1
    finally:
        await client.close()
    for a in sorted(actions, key=lambda a: (a.category, a.action_name)):
        print(f"{a.category:30} {a.action_name}{'  [haltbar]' if a.holdable else ''}")
    print(f"\n{len(actions)} Aktionen")
    return 0


async def cmd_trigger(args) -> int:
    client = _client(args)
    try:
        resp = await client.trigger(args.action, args.hold)
    except grpc.aio.AioRpcError as err:
        print(f"FEHLER: {describe_rpc_error(err)}")
        return 1
    finally:
        await client.close()
    status = status_name(resp.status)
    print(f"{args.action} → {status}{(' – ' + resp.message) if resp.message else ''}")
    return 0 if status == "ok" else 2


async def cmd_record(args) -> int:
    from .recorder import record
    client = _client(args)
    try:
        await record(client, Path(args.out), args.seconds)
    finally:
        await client.close()
    return 0


async def cmd_perf_record(args) -> int:
    from .perflog import record
    client = _client(args)
    try:
        await record(client, Path(args.db), args.label, args.minutes, args.note)
    finally:
        await client.close()
    return 0


def cmd_perf_report(args) -> int:
    from .perflog import report
    print(report(Path(args.db), args.label, args.by_location, args.all))
    return 0


def cmd_perf_sessions(args) -> int:
    from .perflog import list_sessions
    print(list_sessions(Path(args.db)))
    return 0


async def cmd_panel(args) -> int:
    from .panel.server import PortInUse, run
    # ohne Passphrase trotzdem starten: sie lässt sich dann im Browser am Spiel-PC eintragen (/setup)
    client = TelemetryClient(args.addr or config.telemetry_addr(), config.passphrase(), require_passphrase=False)
    host = args.host or config.get("SC_PANEL_HOST") or "0.0.0.0"
    port = args.port or int(config.get("SC_PANEL_PORT") or 8080)
    try:
        await run(client, host, port, config.panel_token(), Path(args.favorites), Path(args.session_db), args.log,
                  args.game_dir, args.open)
    except PortInUse as err:
        print(f"FEHLER: {err}")
        return 1
    finally:
        await client.close()
    return 0


async def cmd_session_record(args) -> int:
    from .sessionlog import record
    client = _client(args)
    try:
        await record(client, Path(args.db), args.game_dir)
    finally:
        await client.close()
    return 0


def cmd_session_import(args) -> int:
    from .sessionlog import import_logs
    return import_logs(Path(args.db), args.game_dir)


def cmd_session_show(args) -> int:
    from . import sessionreport as r
    db = Path(args.db)
    if args.session_cmd == "list":
        print(r.list_sessions(db))
    elif args.session_cmd == "report":
        print(r.report(db, args.id))
    elif args.session_cmd == "contracts":
        print(r.contracts_summary(db))
    elif args.session_cmd == "timeline":
        print(r.timeline(db, args.id))
    return 0


async def cmd_mock(args) -> int:
    from .mock_server import serve
    passphrase = args.passphrase or config.passphrase()
    if not passphrase:
        print("FEHLER: --passphrase angeben oder SC_TELEMETRY_PASSPHRASE setzen")
        return 1
    await serve(args.addr or config.telemetry_addr(), passphrase, args.interval_ms, not args.no_actions,
                Path(args.replay) if args.replay else None)
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="verse-cockpit", description=__doc__)
    p.add_argument("--addr", help="Adresse des Telemetrie-Service (Default: SC_TELEMETRY_ADDR bzw. 127.0.0.1:2942)")
    sub = p.add_subparsers(dest="cmd")  # ohne Befehl: Übersicht statt argparse-Fehler (siehe overview)

    sub.add_parser("check", help="Verbindung zum Spiel testen").set_defaults(func=cmd_check)

    tr = sub.add_parser("trade", help="lohnende Handelsrouten für Kapital, Schiff und Standort (Preise: UEX)")
    tr.add_argument("--capital", type=float, help="Kapital in aUEC (Default: Kontostand aus der Telemetrie)")
    tr.add_argument("--scu", type=int, help="Frachtraum in SCU (Default: Schiff aus der Telemetrie bzw. --ship)")
    tr.add_argument("--ship", help='Schiff, z. B. "Cutlass Black" (Default: das Schiff, in dem du sitzt)')
    tr.add_argument("--at", metavar="ORT", help='Standort, z. B. "Stanton > microTech > New Babbage" (Default: Telemetrie)')
    tr.add_argument("--system", help="nur dieses Sternsystem (Default: das, in dem du bist)")
    tr.add_argument("--all-systems", action="store_true", help="alle Sternsysteme")
    tr.add_argument("--max-age", type=float, default=72, metavar="STUNDEN", help="ältere Preise ignorieren (0 = alle; Default 72)")
    tr.add_argument("--near-first", action="store_true", help="Routen mit Kaufort in deiner Nähe zuerst")
    tr.add_argument("--limit", type=int, default=10)
    tr.add_argument("--refresh", action="store_true", help="Preise neu laden, Zwischenspeicher (30 min) ignorieren")
    tr.add_argument("--offline", action="store_true", help="nicht mit dem Spiel verbinden")
    tr.set_defaults(func=cmd_trade)
    sub.add_parser("actions", help="auslösbare Aktionen auflisten").set_defaults(func=cmd_actions)

    t = sub.add_parser("trigger", help="eine Aktion einmal auslösen")
    t.add_argument("action")
    t.add_argument("--hold", type=int, metavar="MS", help="halten (nur haltbare Aktionen, max. 10000)")
    t.set_defaults(func=cmd_trigger)

    r = sub.add_parser("record", help="Rohdaten-Stream als JSON Lines mitschneiden")
    r.add_argument("out")
    r.add_argument("--seconds", type=float)
    r.set_defaults(func=cmd_record)

    perf = sub.add_parser("perf", help="Performance-Logger").add_subparsers(dest="perf_cmd", required=True)
    pr = perf.add_parser("record", help="Aufzeichnung starten (Strg+C beendet)")
    pr.add_argument("--label", required=True, help='z. B. "proton-ge-10 dxvk-async"')
    pr.add_argument("--minutes", type=float)
    pr.add_argument("--note")
    pr.add_argument("--db", default=str(DEFAULT_DB))
    pr.set_defaults(func=cmd_perf_record)
    rp = perf.add_parser("report", help="Läufe pro Label vergleichen")
    rp.add_argument("--label", action="append", help="nur diese Labels (mehrfach möglich)")
    rp.add_argument("--by-location", action="store_true", help="zusätzlich nach Ort aufschlüsseln")
    rp.add_argument("--all", action="store_true", help="auch Menü/Ladebildschirm einbeziehen")
    rp.add_argument("--db", default=str(DEFAULT_DB))
    rp.set_defaults(func=cmd_perf_report)
    ps = perf.add_parser("sessions", help="Aufzeichnungen auflisten")
    ps.add_argument("--db", default=str(DEFAULT_DB))
    ps.set_defaults(func=cmd_perf_sessions)

    pa = sub.add_parser("panel", help="Cockpit-Panel (Webserver für Mac/Handy) starten")
    pa.add_argument("--host")
    pa.add_argument("--port", type=int)
    pa.add_argument("--favorites", default=str(DEFAULT_FAVORITES))
    pa.add_argument("--log", action="store_true", help="Session-Logger mitlaufen lassen")
    pa.add_argument("--session-db", default=str(DEFAULT_SESSION_DB))
    pa.add_argument("--game-dir", help="Spielordner mit Game.log (Default: SC_GAME_DIR oder automatisch suchen)")
    pa.add_argument("--open", action="store_true", help="Browser an diesem PC öffnen und gleich koppeln")
    pa.set_defaults(func=cmd_panel)

    se = sub.add_parser("session", help="Session-Logger (Kontostand, Kontrakte, Orte)").add_subparsers(dest="session_cmd", required=True)
    sr = se.add_parser("record", help="ohne Panel aufzeichnen (Strg+C beendet)")
    sr.add_argument("--db", default=str(DEFAULT_SESSION_DB))
    sr.add_argument("--game-dir", help="Spielordner mit Game.log (Default: SC_GAME_DIR oder automatisch suchen)")
    sr.set_defaults(func=cmd_session_record)
    si = se.add_parser("import-log", help="Aufträge aus Game.log und logbackups/ nachtragen (mehrfach ausführbar)")
    si.add_argument("--db", default=str(DEFAULT_SESSION_DB))
    si.add_argument("--game-dir", help="Spielordner mit Game.log (Default: SC_GAME_DIR oder automatisch suchen)")
    si.set_defaults(func=cmd_session_import)
    for name, text, with_id in (("list", "Sitzungen auflisten", False), ("report", "Auswertung einer Sitzung (Default: letzte)", True),
                                ("contracts", "Kontrakte über alle Sitzungen", False), ("timeline", "Zeitleiste einer Sitzung", True)):
        sp = se.add_parser(name, help=text)
        if with_id:
            sp.add_argument("id", nargs="?", type=int)
        sp.add_argument("--db", default=str(DEFAULT_SESSION_DB))
        sp.set_defaults(func=cmd_session_show)

    m = sub.add_parser("mock", help="Mock-Server statt Spiel starten (zum Testen)")
    m.add_argument("--passphrase", help="Default: SC_TELEMETRY_PASSPHRASE")
    m.add_argument("--interval-ms", type=int, default=50)
    m.add_argument("--no-actions", action="store_true", help="Game Telemetry Actions = No simulieren")
    m.add_argument("--replay", help="Mitschnitt aus `record` abspielen")
    m.set_defaults(func=cmd_mock)
    return p


def overview() -> str:
    """Kurzanleitung, wenn verse-cockpit ohne Befehl aufgerufen wird; mit Hinweisen auf fehlende Einrichtung."""
    exe = r".venv\Scripts\verse-cockpit" if sys.platform == "win32" else ".venv/bin/verse-cockpit"
    py = r".venv\Scripts\python scripts\gen_proto.py" if sys.platform == "win32" else ".venv/bin/python scripts/gen_proto.py"
    lines = ["Verse Cockpit – bitte einen Befehl angeben, zum Beispiel:", "",
             f"  {exe} check          Verbindung zum laufenden Spiel testen",
             f"  {exe} panel --log    Cockpit-Panel starten (mit Session-Logger)",
             f"  {exe} session list   aufgezeichnete Sitzungen anzeigen",
             f"  {exe} -h             alle Befehle", ""]
    todo = []
    if STUBS_ERROR is not None:
        todo.append(f"Stubs erzeugen:  {py}")
    if not config.passphrase():
        todo.append(f"Passphrase eintragen: am einfachsten `{exe} panel --open` starten und im Browser einrichten, "
                    f"oder in {config.SETTINGS_FILE} als telemetry_passphrase = \"…\" "
                    "(oder SC_TELEMETRY_PASSPHRASE in .env); sie steht im Spiel unter "
                    "Options › Comms, FOIP, VR & Head Tracking")
    if todo:
        lines += ["Noch zu erledigen:"] + [f"  - {x}" for x in todo] + [""]
    lines.append("Anleitung: README.md (bzw. README.de.md)")
    return "\n".join(lines)


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        if not stream.isatty():  # Windows: umgeleitete Ausgabe wäre sonst cp1252 und bricht z. B. bei „→“ ab
            stream.reconfigure(encoding="utf-8", errors="replace")
    argv = sys.argv[1:]
    double_click = not argv and getattr(sys, "frozen", False)
    if double_click:
        # gepacktes Programm per Doppelklick: Panel mit Session-Logger starten und den Browser öffnen
        argv = ["panel", "--log", "--open"]
    args = build_parser().parse_args(argv)
    if args.cmd is None:
        print(overview())
        sys.exit(1)
    if STUBS_ERROR is not None:
        py = r".venv\Scripts\python scripts\gen_proto.py" if sys.platform == "win32" else ".venv/bin/python scripts/gen_proto.py"
        print(f"FEHLER: Die Python-Stubs fehlen. Einmalig ausführen:  {py}")
        sys.exit(1)
    sys.stdout.reconfigure(line_buffering=True)  # Server-Logs sofort sichtbar, auch bei Umleitung
    try:
        result = args.func(args)
        if asyncio.iscoroutine(result):
            result = asyncio.run(result)
    except AuthError as err:
        print(f"FEHLER: {err}")
        result = 1
    except KeyboardInterrupt:
        result = 130
    if double_click and result not in (0, 130, None):
        # sonst schließt sich das Fenster unter Windows, bevor man die Meldung lesen kann
        try:
            input("\nEnter drücken zum Schließen …")
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(result or 0)


if __name__ == "__main__":
    main()
