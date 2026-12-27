"""Panel gegen den Mock-Server: Kopplung, Zugriffsschutz, WebSocket-Protokoll und Aktionen."""
from __future__ import annotations

import asyncio
import json
import time

import aiohttp
import pytest

from conftest import PANEL_TOKEN

COOKIE = "sc_panel_auth"


def run(coro):
    return asyncio.run(coro)


def session(authed: bool) -> aiohttp.ClientSession:
    jar = aiohttp.CookieJar(unsafe=True)
    if authed:
        jar.update_cookies({COOKIE: PANEL_TOKEN})
    return aiohttp.ClientSession(cookie_jar=jar)


async def open_ws(s: aiohttp.ClientSession, stack):
    return await s.ws_connect(stack.url.replace("http", "ws") + "/ws", headers={"Origin": stack.url})


async def next_msg(ws, kind: str, timeout: float = 10, cond=lambda m: True) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        msg = await ws.receive(timeout=max(0.1, end - time.monotonic()))
        if msg.type != aiohttp.WSMsgType.TEXT:
            raise AssertionError(f"WebSocket: {msg.type}")
        data = json.loads(msg.data)
        if data.get("type") == kind and cond(data):
            return data
    raise TimeoutError(kind)


def test_unpaired_device_sees_only_pairing(stack):
    async def go():
        async with session(False) as s:
            html = await (await s.get(stack.url + "/")).text()
            assert 'data-i18n="pair.title"' in html
            assert (await s.get(stack.url + "/session")).status == 401
            assert (await s.get(stack.url + "/api/stats/sessions")).status == 401
            assert (await s.get(stack.url + "/i18n.js")).status == 200  # die Kopplungsseite braucht die Texte
            try:
                await open_ws(s, stack)
            except aiohttp.WSServerHandshakeError as err:
                assert err.status == 403
            else:
                raise AssertionError("WebSocket ohne Kopplung angenommen")
    run(go())


def test_foreign_origin_is_rejected(stack):
    async def go():
        async with session(True) as s:
            r = await s.post(stack.url + "/pair/start", headers={"Origin": "http://evil.example"})
            assert r.status == 403
            try:
                await s.ws_connect(stack.url.replace("http", "ws") + "/ws", headers={"Origin": "http://evil.example"})
            except aiohttp.WSServerHandshakeError as err:
                assert err.status == 403
            else:
                raise AssertionError("WebSocket mit fremdem Origin angenommen")
    run(go())


def test_token_url_sets_cookie(stack):
    async def go():
        async with session(False) as s:
            r = await s.get(stack.url + f"/?token={PANEL_TOKEN}", allow_redirects=False)
            assert r.status == 303 and r.headers["Location"] == "/"
            assert COOKIE in r.cookies
    run(go())


def test_pairing_with_pin(stack):
    async def go():
        async with session(False) as s:
            assert (await (await s.post(stack.url + "/pair/start")).json())["ok"]
            pin = stack.panel.wait_for(r"PIN für [^:]*:\s+(\d{3} \d{3})").group(1).replace(" ", "")
            wrong = "000000" if pin != "000000" else "111111"
            r = await s.post(stack.url + "/pair/confirm", json={"pin": wrong})
            assert r.status == 400 and await r.json() == {"ok": False, "code": "pin_wrong", "remaining": 4}
            r = await s.post(stack.url + "/pair/confirm", json={"pin": pin})
            assert (await r.json())["code"] == "too_fast"  # Mindestabstand zwischen zwei Versuchen
            await asyncio.sleep(1.1)
            r = await s.post(stack.url + "/pair/confirm", json={"pin": pin[:3] + " " + pin[3:]})
            assert r.status == 200 and await r.json() == {"ok": True, "code": "ok"}
            assert (await s.get(stack.url + "/session")).status == 200
            await asyncio.sleep(1.1)
            r = await s.post(stack.url + "/pair/confirm", json={"pin": pin})
            assert (await r.json())["code"] == "no_pin"  # die PIN gilt nur einmal
    run(go())


def test_websocket_sends_state_actions_and_frames(stack):
    async def go():
        async with session(True) as s:
            ws = await open_ws(s, stack)
            conn = await next_msg(ws, "conn", cond=lambda m: m["state"] == "connected")
            assert set(conn) == {"type", "state", "detail", "code"}
            acts = await next_msg(ws, "actions", cond=lambda m: m["actions"])
            names = {a["action"] for a in acts["actions"]}
            assert {"v_lights", "v_power_toggle_thrusters", "v_power_set_thrusters_on", "v_power_set_shields_off"} <= names
            assert acts["error_code"] == ""
            fav = {f["action"]: f for f in acts["favorites"]}
            assert fav["v_master_mode_set_nav"]["tabs"] == ["flight"]
            assert isinstance(fav["v_toggle_landing_system"]["label"], dict)  # zweisprachig
            frame = (await next_msg(ws, "frame"))["frame"]
            assert frame["vehicle"]["state"]["name"]
            assert frame["vehicle"]["state"]["annunciators"]["pwr"].startswith("ANNUNCIATOR_STATE_")
            await ws.close()
    run(go())


def test_trigger_reports_status_and_code(stack):
    async def go():
        async with session(True) as s:
            ws = await open_ws(s, stack)
            await next_msg(ws, "actions", cond=lambda m: m["actions"])
            await ws.send_json({"type": "trigger", "action": "v_lights"})
            ok = await next_msg(ws, "result")
            assert ok == {"type": "result", "action": "v_lights", "status": "ok", "message": ok["message"], "code": ""}
            await asyncio.sleep(0.25)  # Rate-Limit des Spiels: 200 ms
            await ws.send_json({"type": "trigger", "action": "v_does_not_exist"})
            bad = await next_msg(ws, "result")
            assert bad["status"] == "unknown_action" and "code" in bad
            await ws.close()
    run(go())


def test_gamelog_contract_reaches_stats(stack):
    async def go():
        async with session(True) as s:
            for _ in range(40):  # der Logger schreibt alle 5 s
                body = await (await s.get(stack.url + "/api/stats/session")).json()
                found = [c for c in (body.get("data") or {}).get("contracts", []) if c["title"] == "Log Test Contract"]
                if found:
                    assert found[0]["outcome_code"] == "completed"
                    return
                await asyncio.sleep(0.25)
            raise AssertionError("Auftrag aus dem Game.log nicht in der Statistik")
    run(go())


def test_stats_api_when_logging(stack):
    async def go():
        async with session(True) as s:
            r = await s.get(stack.url + "/api/stats/sessions")
            assert r.status == 200
            body = await r.json()
            assert body["logging"] is True and isinstance(body["data"], (list, dict))
            assert (await s.get(stack.url + "/api/stats/session?id=abc")).status == 400
    run(go())


async def setup_state(s: aiohttp.ClientSession, url: str, want: str, timeout: float = 10) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        d = await (await s.get(url + "/setup/info")).json()
        if d["state"] == want:
            return d
        await asyncio.sleep(0.2)
    raise TimeoutError(f"Zustand {want} nicht erreicht, zuletzt {d}")


def test_setup_without_passphrase_saves_it_and_connects(setup_stack):
    st = setup_stack
    async def go():
        async with session(False) as s:  # ungekoppelt: keine Einrichtung, nur Kopplung
            assert 'data-i18n="pair.title"' in await (await s.get(st.url + "/setup")).text()
            assert (await s.get(st.url + "/setup/info")).status == 403
            r = await s.post(st.url + "/setup", json={"passphrase": "x"}, headers={"Origin": st.url})
            assert r.status == 403
        async with session(True) as s:
            assert 'data-i18n="setup.title"' in await (await s.get(st.url + "/")).text()  # erst einrichten
            d = await setup_state(s, st.url, "setup")
            assert d["source"] == "" and d["file"] == str(st.settings)
            foreign = await s.post(st.url + "/setup", json={"passphrase": "x"}, headers={"Origin": "http://evil.example"})
            assert foreign.status == 403
            bad = await s.post(st.url + "/setup", json={"passphrase": " "}, headers={"Origin": st.url})
            assert bad.status == 400 and (await bad.json())["code"] == "invalid"
            assert not st.settings.exists()
            # falsche Passphrase: gespeichert, aber vom Spiel abgelehnt
            r = await s.post(st.url + "/setup", json={"passphrase": "wrong-pass"}, headers={"Origin": st.url})
            assert (await r.json())["ok"]
            await setup_state(s, st.url, "auth_error")
            # richtige Passphrase: Panel verbindet ohne Neustart
            r = await s.post(st.url + "/setup", json={"passphrase": "mock-setup-pass"}, headers={"Origin": st.url})
            d = await r.json()
            assert d["ok"] and d["source"] == "settings"
            await setup_state(s, st.url, "connected")
            assert 'telemetry_passphrase = "mock-setup-pass"' in st.settings.read_text(encoding="utf-8")
            assert 'data-i18n="setup.title"' not in await (await s.get(st.url + "/")).text()  # jetzt das Panel
    run(go())


def test_setup_refused_from_other_devices(setup_stack):
    st = setup_stack
    from verse_cockpit.panel.server import _lan_ips
    ip = _lan_ips()[0]
    if ip.startswith("127."):
        pytest.skip("kein Netzwerk-Interface außer Loopback")
    url = f"http://{ip}:{st.port}"
    async def go():
        async with session(True) as s:
            assert (await s.get(url + "/setup")).status == 403
            assert (await s.get(url + "/setup/info")).status == 403
            r = await s.post(url + "/setup", json={"passphrase": "mock-setup-pass"}, headers={"Origin": url})
            assert r.status == 403
            html = await (await s.get(url + "/")).text()
            assert 'data-i18n="setup.title"' not in html  # Tablet sieht das Panel (mit Hinweis), nie die Einrichtung
    run(go())
    assert not st.settings.exists()


def test_second_panel_on_same_port_reports_port_in_use(stack):
    import subprocess, sys
    r = subprocess.run([sys.executable, "-c", "from verse_cockpit.cli import main; main()", "panel",
                        "--host", "127.0.0.1", "--port", str(stack.port)],
                       capture_output=True, text=True, encoding="utf-8", timeout=30,
                       env={**__import__("os").environ, "SC_TELEMETRY_PASSPHRASE": "", "SC_PANEL_TOKEN": "x"})
    assert r.returncode == 1
    assert "belegt" in r.stdout and "Traceback" not in r.stdout + r.stderr


def test_trade_api_uses_ship_location_and_balance_from_the_game(stack):
    async def go():
        async with session(False) as s:
            assert (await s.get(stack.url + "/api/trade")).status == 401
        async with session(True) as s:
            async with s.ws_connect(stack.url.replace("http", "ws") + "/ws", headers={"Origin": stack.url}) as ws:
                await next_msg(ws, "frame")  # Panel hat einen Frame vom Mock
            body = await (await s.get(stack.url + "/api/trade")).json()
            assert body["ship_full"] == "Drake Cutlass Black" and body["scu"] == 46 and body["system"] == "Stanton"
            assert body["capital"] > 0 and body["live"] and not body["missing"]
            r = body["routes"][0]
            assert (r["commodity"], r["buy_terminal"], r["sell_terminal"], r["near"]) == \
                ("Testium", "Test Outpost Daymar", "Test Market Area18", 3)  # Mock steht bei Daymar: gleicher Mond
            assert r["units"] == min(46, body["capital"] // 100)
            body = await (await s.get(stack.url + "/api/trade?scu=10")).json()
            assert body["scu"] == 10 and body["routes"][0]["units"] <= 10
            body = await (await s.get(stack.url + "/api/trade?scu=abc&capital=-5")).json()
            assert body["scu"] == 46 and body["capital"] > 0  # ungültige Eingaben werden ignoriert
    run(go())
