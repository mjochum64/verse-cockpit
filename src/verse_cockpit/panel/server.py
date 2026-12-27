"""Cockpit-Panel: Webserver auf dem Spiele-PC für Browser auf Mac/Handy im Heimnetz.

Browser ──HTTP/WebSocket (Cookie)──► dieser Server ──gRPC (Passphrase, nur localhost)──► Spiel

Lizenz §4: Aktionen werden ausschließlich auf Klick/Tastendruck des Spielers gesendet.
Telemetrie aktualisiert nur die Anzeige und löst nie selbst eine Aktion aus.

Zugang: Ein Gerät bekommt einen Cookie (Wert = Panel-Token), entweder über die Token-URL
oder über eine Kopplungs-PIN, die im Terminal auf dem PC erscheint.

Einrichtung (/setup): Passphrase eintragen, nur gekoppelt und nur am Spiel-PC selbst (Loopback-Adresse).
"""

import asyncio
import dataclasses
import hmac
import json
import secrets
import socket
import sqlite3
import time
import tomllib
import webbrowser
from pathlib import Path

import grpc
from aiohttp import WSMsgType, web

from .. import config
from ..client import AuthError, TelemetryClient, describe_rpc_error, status_name
from ..proto import frame_to_dict

STATIC = Path(__file__).parent / "static"
PUSH_INTERVAL = 0.2  # 5 Hz an die Browser
COOKIE = "sc_panel_auth"
COOKIE_MAX_AGE = 365 * 24 * 3600
PIN_TTL = 300          # Sekunden, die eine PIN gilt
PIN_MAX_ATTEMPTS = 5   # danach verfällt die PIN
PIN_MIN_INTERVAL = 1.0  # Mindestabstand zwischen zwei Versuchen
LOOPBACK = {"127.0.0.1", "::1", "::ffff:127.0.0.1"}
TRADE_ROUTES = 12        # so viele Routen zeigt der Tab „Handel“
TRADE_REFRESH_MIN = 60   # Sekunden zwischen zwei erzwungenen Neuladungen bei UEX
PASSPHRASE_MAX = 512


class Pairing:
    """Eine Kopplungs-PIN zur Zeit; gebunden an die IP, die sie angefordert hat."""

    def __init__(self) -> None:
        self.pin: str | None = None
        self.ip: str | None = None
        self.expires = 0.0
        self.attempts = 0
        self.last_try = 0.0

    def start(self, ip: str) -> None:
        self.pin = f"{secrets.randbelow(1_000_000):06d}"
        self.ip, self.expires, self.attempts = ip, time.monotonic() + PIN_TTL, 0
        print("\n" + "=" * 52)
        print(f"[panel]  Kopplungs-PIN für {ip}:  {self.pin[:3]} {self.pin[3:]}")
        print(f"[panel]  gültig {PIN_TTL // 60} Minuten. Nicht angefordert? Ignorieren.")
        print("=" * 52 + "\n")

    def confirm(self, ip: str, pin: str) -> dict:
        """Ergebnis als Code für die (übersetzte) Oberfläche: ok, too_fast, no_pin, other_device, pin_wrong, too_many."""
        now = time.monotonic()
        if now - self.last_try < PIN_MIN_INTERVAL:
            return {"ok": False, "code": "too_fast"}
        self.last_try = now
        if not self.pin or now > self.expires:
            self._clear()
            return {"ok": False, "code": "no_pin"}
        if ip != self.ip:
            return {"ok": False, "code": "other_device"}
        if hmac.compare_digest(pin.replace(" ", "").encode(), self.pin.encode()):
            self._clear()
            print(f"[panel] Gerät gekoppelt: {ip}")
            return {"ok": True, "code": "ok"}
        self.attempts += 1
        if self.attempts >= PIN_MAX_ATTEMPTS:
            print(f"[panel] PIN nach {PIN_MAX_ATTEMPTS} Fehlversuchen von {ip} verworfen")
            self._clear()
            return {"ok": False, "code": "too_many"}
        return {"ok": False, "code": "pin_wrong", "remaining": PIN_MAX_ATTEMPTS - self.attempts}

    def _clear(self) -> None:
        self.pin = self.ip = None


# Tabs bis 0.5.1: Quantum gehört jetzt zum Flug-Tab, Pilot heißt „Zu Fuß“
TAB_ALIASES = {"quantum": "flight", "pilot": "onfoot"}


def load_favorites(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    def _as_list(v) -> list[str]:  # tab = "flight" oder tab = ["flight", "systems"]
        tabs = [str(x) for x in v] if isinstance(v, list) else ([str(v)] if v else [])
        return list(dict.fromkeys(TAB_ALIASES.get(x, x) for x in tabs))  # frühere Tab-Namen umsetzen, doppelte weg

    favs = []
    for fav in data.get("favorite", []):
        if "action" not in fav:
            continue
        favs.append({
            "action": fav["action"],
            "label": fav.get("label", fav["action"]),  # Text oder {de = "…", en = "…"}
            "key": str(fav.get("key", "")).lower(),
            "status": fav.get("status", ""),
            "hold_ms": int(fav.get("hold_ms", 0)),
            "tabs": _as_list(fav.get("tab", "")),  # optional: zusätzlich in diesen Tabs anzeigen
        })
    return favs


# Alarm-Schwellen: Prozent (0 = aus), Sekunden, Minuten oder an/aus. Überschreibbar unter [alarms] in panel.toml.
ALARM_DEFAULTS = {
    "hunger": 25, "thirst": 25,               # % – Warnung, wenn der Wert darunter fällt
    "quantum_arrival": 10,                    # s vor der Ankunft
    "crimestat": True, "armistice_leave": True,
    "shields": 25,                            # % Gesamtschild
    "hydrogen": 20, "quantum_fuel": 20,       # % Treibstoff
    "missile": True,                          # Warnlicht Rakete
    "contract_expiry": 5,                     # min vor Ablauf des verfolgten Kontrakts
}


def load_alarms(path: Path) -> dict:
    """[alarms] aus panel.toml mit Defaults zusammenführen; unbekannte Schlüssel und falsche Typen werden ignoriert."""
    alarms = dict(ALARM_DEFAULTS)
    data = tomllib.loads(path.read_text(encoding="utf-8")).get("alarms", {}) if path.is_file() else {}
    for key, value in data.items():
        default = ALARM_DEFAULTS.get(key)
        if isinstance(default, bool) and isinstance(value, bool):
            alarms[key] = value
        elif isinstance(default, int) and not isinstance(default, bool) and isinstance(value, (int, float)) \
                and not isinstance(value, bool) and value >= 0:
            alarms[key] = value
        else:
            print(f"[panel] [alarms] {key} = {value!r} ignoriert")
    return alarms


class Panel:
    def __init__(self, client: TelemetryClient, token: str, favorites: list[dict], logger=None,
                 session_db: Path | None = None, alarms: dict | None = None):
        self.client = client
        self.session_db = session_db  # Quelle der Statistik-Seite (auch ohne --log lesbar)
        self.logger = logger  # optional: SessionLogger, bekommt jeden Frame
        self.token = token
        self.favorites = favorites
        self.alarms = alarms if alarms is not None else dict(ALARM_DEFAULTS)
        self.sockets: set[web.WebSocketResponse] = set()
        self.frame = None
        self.frame_seq_sent = -1
        self.conn = {"state": "starting", "detail": "", "code": ""}
        self.actions: list[dict] = []
        self.actions_error = ""
        self.actions_error_code = ""
        self.contract_details: dict[int, dict] = {}  # revision → details (kommen nur 1× pro Revision)
        self.pairing = Pairing()
        self.trade_cache: Path | None = None  # Zwischenspeicher der UEX-Daten (Handelsrouten)
        self.trade_lock = asyncio.Lock()
        self.trade_refreshed = 0.0
        self.lan_urls: list[str] = []  # Adressen für Tablet/Handy, zeigt die Einrichtung an
        self.passphrase_changed = asyncio.Event()  # gesetzt, wenn die Einrichtung eine neue Passphrase speichert

    # ---- Auth -------------------------------------------------------------
    def _matches(self, given: str | None) -> bool:
        return bool(given) and hmac.compare_digest(given.encode(), self.token.encode())

    def _authed(self, request: web.Request) -> bool:
        return self._matches(request.cookies.get(COOKIE)) or self._matches(request.query.get("token"))

    def _set_cookie(self, resp: web.StreamResponse) -> None:
        resp.set_cookie(COOKIE, self.token, max_age=COOKIE_MAX_AGE, path="/", httponly=True, samesite="Strict")

    @staticmethod
    def _origin_ok(request: web.Request) -> bool:
        origin = request.headers.get("Origin")
        if not origin:
            return True
        return origin.split("://", 1)[-1] == request.host

    # ---- HTTP -------------------------------------------------------------
    async def index(self, request: web.Request) -> web.StreamResponse:
        if self._matches(request.query.get("token")):
            # Token-URL: Cookie setzen und auf / umleiten, damit das Token nicht im Verlauf bleibt
            resp = web.HTTPSeeOther("/")
            self._set_cookie(resp)
            return resp
        page = "index.html" if self._authed(request) else "pair.html"
        if page == "index.html" and not self.client.has_passphrase and self._local(request):
            page = "setup.html"
        return web.FileResponse(STATIC / page, headers={"Cache-Control": "no-store"})

    @staticmethod
    def _local(request: web.Request) -> bool:
        return (request.remote or "") in LOOPBACK

    async def setup_page(self, request: web.Request) -> web.StreamResponse:
        if not self._local(request):
            return web.Response(status=403, text="Die Einrichtung geht nur im Browser am Spiel-PC (http://127.0.0.1:…/setup).")
        page = "setup.html" if self._authed(request) else "pair.html"
        return web.FileResponse(STATIC / page, headers={"Cache-Control": "no-store"})

    async def setup_info(self, request: web.Request) -> web.Response:
        if not self._local(request) or not self._authed(request):
            return web.json_response({"error": "forbidden"}, status=403)
        return web.json_response({"source": config.passphrase_source(), "file": str(config.SETTINGS_FILE),
                                  "state": self.conn["state"], "urls": self.lan_urls}, headers={"Cache-Control": "no-store"})

    async def setup_save(self, request: web.Request) -> web.Response:
        if not self._local(request) or not self._authed(request) or not self._origin_ok(request):
            return web.json_response({"ok": False, "code": "forbidden"}, status=403)
        try:
            value = str((await request.json()).get("passphrase", "")).strip()
        except (json.JSONDecodeError, AttributeError):
            value = ""
        if not value or len(value) > PASSPHRASE_MAX or any(ord(c) < 32 for c in value):
            return web.json_response({"ok": False, "code": "invalid"}, status=400)
        try:
            path = await asyncio.to_thread(config.save_settings, telemetry_passphrase=value)
        except OSError as err:
            return web.json_response({"ok": False, "code": "write_failed", "detail": str(err)}, status=500)
        self.client.set_passphrase(value)
        self.passphrase_changed.set()
        print(f"[panel] Passphrase gespeichert in {path}; verbinde neu")
        return web.json_response({"ok": True, "file": str(path), "source": config.passphrase_source()})

    async def i18n(self, request: web.Request) -> web.StreamResponse:
        # Übersetzungen auch ohne Kopplung (die Kopplungsseite braucht sie); enthält keine Daten
        return web.FileResponse(STATIC / "i18n.js", headers={"Cache-Control": "no-cache"})

    async def stats_page(self, request: web.Request) -> web.StreamResponse:
        page = "stats.html" if self._authed(request) else "pair.html"
        return web.FileResponse(STATIC / page, headers={"Cache-Control": "no-store"})

    async def stats_api(self, request: web.Request) -> web.Response:
        if not self._authed(request):
            return web.json_response({"error": "nicht gekoppelt"}, status=401)
        what = request.match_info["what"]
        sid = request.query.get("id")
        if sid is not None and not sid.isdigit():
            return web.json_response({"error": "ungültige id"}, status=400)

        def query():
            from .. import sessionreport as r
            db = r.connect(self.session_db) if self.session_db else None
            if db is None:
                return None
            try:
                if what == "sessions":
                    return r.sessions_data(db)
                if what == "session":
                    return r.session_data(db, int(sid) if sid else None)
                if what == "contracts":
                    return r.contracts_data(db)
            finally:
                db.close()
            raise web.HTTPNotFound()

        try:
            data = await asyncio.to_thread(query)
        except sqlite3.Error as err:
            return web.json_response({"error": f"Datenbank: {err}"}, status=503)
        return web.json_response({"data": data, "logging": self.logger is not None},
                                 headers={"Cache-Control": "no-store"})

    async def trade_api(self, request: web.Request) -> web.Response:
        """Handelsrouten für Kontostand, Schiff und Standort aus dem letzten Frame (Preise: UEX, lokal gerechnet)."""
        if not self._authed(request):
            return web.json_response({"error": "nicht gekoppelt"}, status=401)
        from .. import trade
        q = request.query

        def number(name: str, high: int) -> int | None:
            v = q.get(name, "")
            return int(v) if v.isdigit() and 0 < int(v) <= high else None

        refresh = q.get("refresh") == "1" and time.monotonic() - self.trade_refreshed > TRADE_REFRESH_MIN
        async with self.trade_lock:  # gleichzeitige Anfragen laden die Daten nur einmal
            try:
                market = await asyncio.to_thread(trade.load_market, self.trade_cache or Path("."), refresh)
            except trade.MarketError as err:
                return web.json_response({"error": str(err)}, status=503)
            if refresh:
                self.trade_refreshed = time.monotonic()
        ctx = trade.context_from_frame(self.frame)
        capital = number("capital", 10**12)
        res = trade.suggest(market, capital=capital if capital is not None else ctx.get("capital"),
                            scu=number("scu", 100_000), ship=ctx.get("ship"), location=ctx.get("location", []),
                            all_systems=q.get("all") == "1", near_first=q.get("near") == "1")
        res["routes"] = [dataclasses.asdict(r) for r in res["routes"][:TRADE_ROUTES]]
        res.update(source="UEX Corp (uexcorp.space)", fetched_at=min(market["fetched_at"].values()), stale=market["stale"],
                   live=self.frame is not None)
        return web.json_response(res, headers={"Cache-Control": "no-store"})

    async def session(self, request: web.Request) -> web.Response:
        return web.json_response({"ok": self._authed(request)}, status=200 if self._authed(request) else 401)

    async def pair_start(self, request: web.Request) -> web.Response:
        if not self._origin_ok(request):
            return web.Response(status=403, text="forbidden")
        self.pairing.start(request.remote or "?")
        return web.json_response({"ok": True, "ttl": PIN_TTL})

    async def pair_confirm(self, request: web.Request) -> web.Response:
        if not self._origin_ok(request):
            return web.Response(status=403, text="forbidden")
        try:
            pin = str((await request.json()).get("pin", ""))
        except (json.JSONDecodeError, AttributeError):
            pin = ""
        result = self.pairing.confirm(request.remote or "?", pin)
        resp = web.json_response(result, status=200 if result["ok"] else 400)
        if result["ok"]:
            self._set_cookie(resp)
        return resp

    async def ws(self, request: web.Request) -> web.StreamResponse:
        if not self._authed(request) or not self._origin_ok(request):
            return web.Response(status=403, text="forbidden")
        ws = web.WebSocketResponse(heartbeat=20)
        await ws.prepare(request)
        self.sockets.add(ws)
        peer = request.remote
        print(f"[panel] Browser verbunden: {peer}")
        try:
            await ws.send_json({"type": "conn", **self.conn})
            await ws.send_json(self._actions_msg())
            if self.frame is not None:
                await ws.send_json({"type": "frame", "frame": self._frame_dict()})
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except json.JSONDecodeError:
                    continue
                if data.get("type") == "trigger" and isinstance(data.get("action"), str):
                    hold = data.get("hold_ms")
                    await ws.send_json(await self._trigger(data["action"], int(hold) if hold else None, peer))
                elif data.get("type") == "refresh_actions":
                    await self.load_actions()
        finally:
            self.sockets.discard(ws)
            print(f"[panel] Browser getrennt: {peer}")
        return ws

    # ---- Spiel ------------------------------------------------------------
    async def _trigger(self, action: str, hold_ms: int | None, peer: str | None) -> dict:
        try:
            resp = await self.client.trigger(action, hold_ms)
            status, message, code = status_name(resp.status), resp.message, ""
        except grpc.aio.AioRpcError as err:
            status, message, code = "error", describe_rpc_error(err), err.code().name
        print(f"[panel] {time.strftime('%H:%M:%S')} {peer}: {action}{f' (hold {hold_ms} ms)' if hold_ms else ''} → {status} {message}".rstrip())
        # message: Text des Spiels (unübersetzt) bzw. deutscher Fehlertext; code: für die Übersetzung im Browser
        return {"type": "result", "action": action, "status": status, "message": message, "code": code}

    async def load_actions(self) -> None:
        try:
            actions = await self.client.list_actions()
            self.actions = sorted(
                ({"action": a.action_name, "category": a.category, "holdable": a.holdable} for a in actions),
                key=lambda a: (a["category"], a["action"]),
            )
            self.actions_error = self.actions_error_code = ""
            print(f"[panel] {len(self.actions)} auslösbare Aktionen geladen")
        except grpc.aio.AioRpcError as err:
            self.actions_error = describe_rpc_error(err)
            self.actions_error_code = err.code().name
            print(f"[panel] Aktionsliste nicht ladbar: {self.actions_error}")
        await self._broadcast(self._actions_msg())

    def _actions_msg(self) -> dict:
        return {"type": "actions", "actions": self.actions, "favorites": self.favorites, "alarms": self.alarms,
                "error": self.actions_error, "error_code": self.actions_error_code}

    def _set_conn(self, state: str, detail: str, code: str = "") -> None:
        self.conn = {"state": state, "detail": detail, "code": code}
        print(f"[panel] Spiel: {state} {detail}")
        asyncio.get_running_loop().create_task(self._broadcast({"type": "conn", **self.conn}))
        if state == "connected":
            asyncio.get_running_loop().create_task(self.load_actions())

    async def stream_task(self) -> None:
        """Telemetrie lesen; fehlt die Passphrase oder lehnt das Spiel sie ab, auf eine neue aus /setup warten."""
        while True:
            if not self.client.has_passphrase:
                self._set_conn("setup", "Passphrase fehlt – Einrichtung im Browser am Spiel-PC", "NO_PASSPHRASE")
                await self._wait_passphrase()
                continue
            try:
                await self._read_frames()
                return
            except AuthError as err:
                self._set_conn("auth_error", str(err), "UNAUTHENTICATED")
                await self._wait_passphrase()

    async def _wait_passphrase(self) -> None:
        # erst nach dem Aufwachen zurücksetzen: eine Passphrase, die schon während des Verbindens kam, geht nicht verloren
        await self.passphrase_changed.wait()
        self.passphrase_changed.clear()

    async def _read_frames(self) -> None:
        async for frame in self.client.frames(on_status=self._set_conn):
            self.frame = frame
            if self.logger:
                try:
                    self.logger.feed(frame)
                except Exception as err:  # Logger-Fehler dürfen das Panel nicht stoppen
                    print(f"[session] FEHLER, Logging deaktiviert: {err!r}")
                    self.logger = None
            # Details kommen nur in einem Frame pro Revision – sofort sichern, nicht erst beim 5-Hz-Push
            if frame.HasField("actor") and frame.actor.state.HasField("tracked_contract"):
                tc = frame.actor.state.tracked_contract
                if tc.HasField("details"):
                    self.contract_details = {tc.revision: frame_to_dict(tc.details)}

    def _frame_dict(self) -> dict:
        d = frame_to_dict(self.frame)
        contract = d.get("actor", {}).get("state", {}).get("tracked_contract")
        if contract is not None and "details" not in contract:
            rev = int(contract.get("revision", 0))
            if rev in self.contract_details:
                contract["details"] = self.contract_details[rev]
        return d

    async def push_task(self) -> None:
        while True:
            await asyncio.sleep(PUSH_INTERVAL)
            if self.frame is None or not self.sockets:
                continue
            seq = self.frame.header.sequence
            if seq == self.frame_seq_sent:
                continue
            self.frame_seq_sent = seq
            await self._broadcast({"type": "frame", "frame": self._frame_dict()})

    async def _broadcast(self, msg: dict) -> None:
        if not self.sockets:
            return
        payload = json.dumps(msg)
        for ws in list(self.sockets):
            try:
                await ws.send_str(payload)
            except (ConnectionResetError, RuntimeError):
                self.sockets.discard(ws)


class PortInUse(Exception):
    """Der Panel-Port ist schon belegt."""


def _lan_ips() -> list[str]:
    ips = set()
    try:  # ermittelt die Quelladresse der Default-Route; es werden keine Pakete gesendet
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(ips) or ["127.0.0.1"]


async def run(client: TelemetryClient, host: str, port: int, token: str, favorites_path: Path,
              session_db: Path, log: bool = False, game_dir: str | None = None, open_browser: bool = False,
              trade_cache: Path | None = None) -> None:
    logger = None
    log_task = None
    if log:
        from ..sessionlog import SessionLogger, start_gamelog
        logger = SessionLogger(session_db)
        print(f"[panel] Session-Logging aktiv → {session_db}")
        log_task = start_gamelog(logger, game_dir)
    panel = Panel(client, token, load_favorites(favorites_path), logger, session_db, load_alarms(favorites_path))
    app = web.Application()
    app.router.add_get("/", panel.index)
    app.router.add_get("/ws", panel.ws)
    app.router.add_get("/session", panel.session)
    app.router.add_get("/i18n.js", panel.i18n)
    app.router.add_get("/stats", panel.stats_page)
    app.router.add_get("/api/stats/{what}", panel.stats_api)
    app.router.add_get("/api/trade", panel.trade_api)
    panel.trade_cache = trade_cache
    app.router.add_post("/pair/start", panel.pair_start)
    app.router.add_post("/pair/confirm", panel.pair_confirm)
    app.router.add_get("/setup", panel.setup_page)
    app.router.add_get("/setup/info", panel.setup_info)
    app.router.add_post("/setup", panel.setup_save)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    try:
        await web.TCPSite(runner, host, port).start()
    except OSError as err:
        await runner.cleanup()
        if open_browser:  # läuft das Panel schon (z. B. zweiter Doppelklick), einfach dessen Seite öffnen
            webbrowser.open(f"http://127.0.0.1:{port}/")
        raise PortInUse(f"Port {port} ist belegt ({err.strerror or err}). Läuft Verse Cockpit schon? "
                        "Sonst einen anderen Port wählen: --port oder panel_port in settings.toml.") from err

    print(f"[panel] Verse Cockpit läuft auf {host}:{port}  ({len(panel.favorites)} Favoriten aus {favorites_path})")
    hosts = _lan_ips() if host in ("0.0.0.0", "") else [host]
    panel.lan_urls = [f"http://{ip}:{port}/" for ip in hosts if ip not in LOOPBACK]
    for ip in hosts:
        print(f"[panel] Gekoppelte Geräte:  http://{ip}:{port}/")
    print("[panel] Neues Gerät: obige Adresse öffnen und „PIN anfordern“ – die PIN erscheint hier.")
    print(f"[panel] Alternativ direkt koppeln: http://{hosts[0]}:{port}/?token={token}")
    local = f"http://127.0.0.1:{port}/"
    if not client.has_passphrase:
        print(f"[panel] Passphrase fehlt – Einrichtung im Browser an diesem PC: {local}setup")
    if open_browser and host in ("0.0.0.0", "", "127.0.0.1", "localhost"):
        # Browser an diesem PC gleich koppeln (Token-URL leitet sofort auf / um)
        webbrowser.open(f"{local}?token={token}")

    tasks = [asyncio.create_task(panel.stream_task()), asyncio.create_task(panel.push_task())]
    try:
        await asyncio.gather(*tasks)
    finally:
        for t in tasks + ([log_task] if log_task else []):
            t.cancel()
        if panel.logger:
            panel.logger.close()
        await runner.cleanup()
