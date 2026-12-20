"""Panel im echten Browser: Halten zum Bestätigen, gezielte Ein/Aus-Aktionen, Schutz beim Einsteigen.

Steuert ein headless Chromium über das DevTools-Protokoll mit echten Maus-Ereignissen.
Wird übersprungen, wenn kein Chromium/Chrome installiert ist.
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import tempfile

import aiohttp
import pytest

from conftest import PANEL_TOKEN, free_port

BROWSER = os.environ.get("VC_TEST_BROWSER") or next(  # VC_TEST_BROWSER: Pfad, falls der Browser nicht im PATH liegt
    (b for b in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable") if shutil.which(b)), None)
pytestmark = pytest.mark.skipif(BROWSER is None, reason="kein Chromium/Chrome gefunden")


class Page:
    """Minimaler DevTools-Client für eine Seite."""

    def __init__(self, ws):
        self.ws, self.n = ws, 0

    async def cmd(self, method: str, **params):
        self.n += 1
        my = self.n
        await self.ws.send_json({"id": my, "method": method, "params": params})
        while True:
            m = json.loads((await self.ws.receive()).data)
            if m.get("id") == my:
                return m.get("result", {})

    async def js(self, expr: str):
        r = await self.cmd("Runtime.evaluate", expression=expr, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in r:
            raise AssertionError(r["exceptionDetails"])
        return r.get("result", {}).get("value")

    async def press(self, action: str, hold: float, release_elsewhere: bool = False) -> None:
        x, y = await self.js(f'(() => {{ const r = document.querySelector(`#favs button[data-action="{action}"]`)'
                             '.getBoundingClientRect(); return [r.x + r.width / 2, r.y + r.height / 2]; })()')
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(hold)
        if release_elsewhere:
            x, y = 5, 1000
            await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(1.2)  # Ergebnis vom Spiel und nächste Frames abwarten

    async def log(self) -> str:
        return await self.js('[...document.querySelectorAll("#log div")].map(d => d.textContent).join("\\n")')

    async def clear_log(self) -> None:
        await self.js('document.getElementById("log").innerHTML = ""')

    async def status(self, action: str) -> str:
        return await self.js(f'document.querySelector(`#favs button[data-action="{action}"] .s`).textContent')


@pytest.fixture(scope="module")
def page_run(stack):
    """Startet Chromium und liefert eine Funktion, die einen Test-Ablauf mit einer Page ausführt."""
    port = free_port()
    profile = tempfile.mkdtemp(prefix="vc-chrome-")
    # GitHub-Runner (Ubuntu 24.04) erlauben Chromes Sandbox nicht; lokal bleibt sie an
    sandbox = ["--no-sandbox"] if os.environ.get("CI") else []
    chrome = subprocess.Popen([BROWSER, *sandbox, "--headless=new", "--disable-gpu", "--no-first-run", "--lang=de-DE",
                               f"--remote-debugging-port={port}", f"--user-data-dir={profile}",
                               "--window-size=1440,1080", "about:blank"],
                              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                              env={**os.environ, "LANG": "de_DE.UTF-8", "LANGUAGE": "de"})  # Linux-Chrome ignoriert --lang

    def run(scenario):
        async def go():
            async with aiohttp.ClientSession() as s:
                for _ in range(300):  # Kaltstart auf CI-Runnern dauert teils über 10 s
                    try:
                        tabs = await (await s.get(f"http://127.0.0.1:{port}/json")).json()
                        break
                    except aiohttp.ClientError:
                        await asyncio.sleep(0.1)
                else:
                    raise RuntimeError(f"Browser {BROWSER} hat seinen DevTools-Port nicht geöffnet "
                                       f"(läuft noch: {chrome.poll() is None})")
                target = next(t for t in tabs if t["type"] == "page")
                async with s.ws_connect(target["webSocketDebuggerUrl"], max_msg_size=0) as ws:
                    page = Page(ws)
                    await page.cmd("Page.navigate", url=f"{stack.url}/?token={PANEL_TOKEN}#overview")
                    for _ in range(100):  # bis Aktionsliste und erste Frames da sind
                        if await page.js('!!document.querySelector(`#favs button[data-action="v_lights"]:not(:disabled)`) && !!frame'):
                            break
                        await asyncio.sleep(0.1)
                    await asyncio.sleep(0.5)
                    await scenario(page)
        asyncio.run(go())

    yield run
    chrome.terminate()
    chrome.wait(5)
    shutil.rmtree(profile, ignore_errors=True)


def test_power_off_needs_hold_and_uses_dedicated_actions(page_run):
    async def scenario(p: Page):
        assert (await p.status("v_power_toggle_thrusters")).startswith("an · 1 s halten")
        await p.clear_log(); await p.press("v_power_toggle_thrusters", 0.1)
        log = await p.log()
        assert "halten" in log and "→" not in log, log  # kurzer Tipp schaltet nicht aus
        await p.clear_log(); await p.press("v_power_toggle_thrusters", 1.3)
        assert "v_power_set_thrusters_off →" in await p.log()
        assert (await p.status("v_power_toggle_thrusters")).startswith("aus")
        await p.clear_log(); await p.press("v_power_toggle_thrusters", 0.1)
        assert "v_power_set_thrusters_on →" in await p.log()  # Einschalten ohne Halten
        await p.clear_log(); await p.press("v_power_toggle_thrusters", 0.1)
        assert "→" not in await p.log()  # zweiter schneller Tipp schaltet nicht zurück
        await p.clear_log(); await p.press("v_power_toggle_shields", 1.3)
        assert "v_power_set_shields_off →" in await p.log()
        await p.clear_log(); await p.press("v_power_toggle_shields", 0.1)
        assert "v_power_set_shields_on →" in await p.log()
    page_run(scenario)


def test_release_outside_cancels_and_normal_buttons_fire(page_run):
    async def scenario(p: Page):
        await p.clear_log(); await p.press("v_power_toggle_weapons", 1.3, release_elsewhere=True)
        assert "→" not in await p.log()
        await p.clear_log(); await p.press("v_flightready", 0.1)
        assert "v_flightready →" in await p.log()
        await p.clear_log(); await p.press("v_lights", 0.1)
        assert "v_lights →" in await p.log()
    page_run(scenario)


def test_toggle_fallback_and_boarding_guard(page_run):
    async def scenario(p: Page):
        r = await p.js("""(() => {
            const had = [...live].filter(a => a.startsWith("v_power_set_weapons")); had.forEach(a => live.delete(a));
            const fallback = resolveFav({ action: "v_power_toggle_weapons", status: "power.weapons" });
            had.forEach(a => live.add(a));
            const real = frame, f = structuredClone(frame);
            f.vehicle.state.annunciators.pwr = "ANNUNCIATOR_STATE_OFF"; f.vehicle.state.power.powerplants = true; frame = f;
            const out = { fallback, shown: statusOf("power.powerplants", f)[0],
                          toggle: resolveFav({ action: "v_power_toggle", status: "power.powerplants" }),
                          ready: resolveFav({ action: "v_flightready", status: "power.powerplants" }) };
            live.add("v_power_set_on"); out.set_on = resolveFav({ action: "v_power_toggle", status: "power.powerplants" });
            live.delete("v_power_set_on"); frame = real;
            return out; })()""")
        assert r["fallback"] == {"action": "v_power_toggle_weapons", "off": True}  # ohne gezielte Aktion: umschalten mit Halten
        assert r["shown"] == "aus"                                              # Warnlicht hat Vorrang
        assert r["toggle"] == {"blocked": True}                                 # nie umschalten
        assert r["ready"]["action"] == "v_flightready"                          # Flight Ready bleibt möglich
        assert r["set_on"]["action"] == "v_power_set_on"
    page_run(scenario)


def test_context_menu_blocked_on_buttons_only(page_run):
    async def scenario(p: Page):
        r = await p.js("""(() => ['#favs button[data-action="v_power_toggle_thrusters"] .t', '#favs button[data-action="v_lights"]',
                                  '#rail .tab[data-tab="flight"]', '#log'].map(sel => {
            const ev = new MouseEvent("contextmenu", { bubbles: true, cancelable: true });
            document.querySelector(sel).dispatchEvent(ev); return ev.defaultPrevented; }))()""")
        assert r == [True, True, True, False]
    page_run(scenario)


def test_feedback_confirms_change_or_reports_none(page_run):
    async def scenario(p: Page):
        await p.clear_log(); await p.press("v_lights", 0.1)
        log = await p.log()
        assert "v_lights →" in log and "Licht" in log and "bestätigt, jetzt" in log, log  # Telemetrie zeigt die Änderung
        await p.clear_log(); await p.press("v_power_toggle_thrusters", 1.3)
        assert "bestätigt, jetzt aus" in await p.log()
        await p.clear_log(); await p.press("v_power_toggle_thrusters", 0.1)
        assert "bestätigt, jetzt an" in await p.log()
        # Der Mock ändert bei Flight Ready nichts: nach 1,7 s „keine Änderung gemeldet“, ohne erneutes Senden
        await p.clear_log(); await p.press("v_flightready", 0.1)
        assert "keine Änderung" not in await p.log()
        await asyncio.sleep(1.0)
        log = await p.log()
        assert "keine Änderung gemeldet" in log and log.count("v_flightready →") == 1, log
        # Aktionen ohne Statusanzeige werden nicht beobachtet
        await p.clear_log(); await p.press("v_invoke_ping", 0.1)
        await asyncio.sleep(2.0)
        log = await p.log()
        assert "v_invoke_ping →" in log and "bestätigt" not in log and "keine Änderung" not in log, log
    page_run(scenario)
