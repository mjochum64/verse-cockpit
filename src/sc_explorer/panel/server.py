"""Cockpit-Panel: Webserver auf dem Spiele-PC für Browser auf Mac/Handy im Heimnetz.

Browser ──HTTP/WebSocket (Token)──► dieser Server ──gRPC (Passphrase, nur localhost)──► Spiel

Lizenz §4: Aktionen werden ausschließlich auf Klick/Tastendruck des Spielers gesendet.
Telemetrie aktualisiert nur die Anzeige und löst nie selbst eine Aktion aus.
"""

import asyncio
import hmac
import json
import socket
import tomllib
from pathlib import Path

import grpc
from aiohttp import WSMsgType, web

from ..client import AuthError, TelemetryClient, describe_rpc_error, status_name
from ..proto import frame_to_dict

STATIC = Path(__file__).parent / "static"
PUSH_INTERVAL = 0.2  # 5 Hz an die Browser


def load_favorites(path: Path) -> list[dict]:
    if not path.is_file():
        return []
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    favs = []
    for fav in data.get("favorite", []):
        if "action" not in fav:
            continue
        favs.append({
            "action": fav["action"],
            "label": fav.get("label", fav["action"]),
            "key": str(fav.get("key", "")).lower(),
            "status": fav.get("status", ""),
            "hold_ms": int(fav.get("hold_ms", 0)),
        })
    return favs


class Panel:
    def __init__(self, client: TelemetryClient, token: str, favorites: list[dict]):
        self.client = client
        self.token = token
        self.favorites = favorites
        self.sockets: set[web.WebSocketResponse] = set()
        self.frame = None
        self.frame_seq_sent = -1
        self.conn = {"state": "starting", "detail": ""}
        self.actions: list[dict] = []
        self.actions_error = ""
        self.contract_details: dict[int, dict] = {}  # revision → details (kommen nur 1× pro Revision)

    # ---- Auth -------------------------------------------------------------
    def _token_ok(self, request: web.Request) -> bool:
        given = request.query.get("token", "")
        return hmac.compare_digest(given.encode(), self.token.encode())

    @staticmethod
    def _origin_ok(request: web.Request) -> bool:
        origin = request.headers.get("Origin")
        if not origin:
            return True
        return origin.split("://", 1)[-1] == request.host

    # ---- HTTP -------------------------------------------------------------
    async def index(self, request: web.Request) -> web.StreamResponse:
        if not self._token_ok(request):
            return web.Response(status=403, text="Zugriff verweigert: URL mit ?token=… aus der Server-Ausgabe verwenden.")
        return web.FileResponse(STATIC / "index.html", headers={"Cache-Control": "no-store"})

    async def ws(self, request: web.Request) -> web.StreamResponse:
        if not self._token_ok(request) or not self._origin_ok(request):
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
            status, message = status_name(resp.status), resp.message
        except grpc.aio.AioRpcError as err:
            status, message = "error", describe_rpc_error(err)
        print(f"[panel] {peer}: {action}{f' (hold {hold_ms} ms)' if hold_ms else ''} → {status} {message}".rstrip())
        return {"type": "result", "action": action, "status": status, "message": message}

    async def load_actions(self) -> None:
        try:
            actions = await self.client.list_actions()
            self.actions = sorted(
                ({"action": a.action_name, "category": a.category, "holdable": a.holdable} for a in actions),
                key=lambda a: (a["category"], a["action"]),
            )
            self.actions_error = ""
            print(f"[panel] {len(self.actions)} auslösbare Aktionen geladen")
        except grpc.aio.AioRpcError as err:
            self.actions_error = describe_rpc_error(err)
            print(f"[panel] Aktionsliste nicht ladbar: {self.actions_error}")
        await self._broadcast(self._actions_msg())

    def _actions_msg(self) -> dict:
        return {"type": "actions", "actions": self.actions, "favorites": self.favorites, "error": self.actions_error}

    def _set_conn(self, state: str, detail: str) -> None:
        self.conn = {"state": state, "detail": detail}
        print(f"[panel] Spiel: {state} {detail}")
        asyncio.get_running_loop().create_task(self._broadcast({"type": "conn", **self.conn}))
        if state == "connected":
            asyncio.get_running_loop().create_task(self.load_actions())

    async def stream_task(self) -> None:
        try:
            async for frame in self.client.frames(on_status=self._set_conn):
                self.frame = frame
                # Details kommen nur in einem Frame pro Revision – sofort sichern, nicht erst beim 5-Hz-Push
                if frame.HasField("actor") and frame.actor.state.HasField("tracked_contract"):
                    tc = frame.actor.state.tracked_contract
                    if tc.HasField("details"):
                        self.contract_details = {tc.revision: frame_to_dict(tc.details)}
        except AuthError as err:
            self._set_conn("auth_error", str(err))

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


def _lan_ips() -> list[str]:
    ips = set()
    try:  # ermittelt die Quelladresse der Default-Route; es werden keine Pakete gesendet
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("192.0.2.1", 9))
            ips.add(s.getsockname()[0])
    except OSError:
        pass
    return sorted(ips) or ["127.0.0.1"]


async def run(client: TelemetryClient, host: str, port: int, token: str, favorites_path: Path) -> None:
    panel = Panel(client, token, load_favorites(favorites_path))
    app = web.Application()
    app.router.add_get("/", panel.index)
    app.router.add_get("/ws", panel.ws)
    runner = web.AppRunner(app, access_log=None)
    await runner.setup()
    await web.TCPSite(runner, host, port).start()

    print(f"[panel] Cockpit-Panel läuft auf {host}:{port}  ({len(panel.favorites)} Favoriten aus {favorites_path})")
    hosts = _lan_ips() if host in ("0.0.0.0", "") else [host]
    for ip in hosts:
        print(f"[panel] Im Browser öffnen:  http://{ip}:{port}/?token={token}")
    print("[panel] Die URL enthält das Zugangstoken – nur auf eigenen Geräten verwenden.")

    tasks = [asyncio.create_task(panel.stream_task()), asyncio.create_task(panel.push_task())]
    try:
        await asyncio.gather(*tasks)
    finally:
        for t in tasks:
            t.cancel()
        await runner.cleanup()
