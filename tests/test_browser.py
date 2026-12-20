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


def test_alarms_fire_once_and_rearm(page_run):
    async def scenario(p: Page):
        r = await p.js("""(() => {
            const real = checkAlarms; checkAlarms = () => {};   // Live-Frames des Mocks nicht mitzählen
            const said = []; speechSynthesis.speak = (u) => said.push(u.text);
            alarmMode = "voice"; alarmState = {};
            alarmCfg = { hunger: 25, thirst: 25, quantum_arrival: 10, crimestat: true, armistice_leave: true,
                         shields: 25, hydrogen: 20, quantum_fuel: 20, missile: true, contract_expiry: 5 };
            const f = { game: { state: "GAME_STATE_IN_GAME" }, header: { game_time_unix_ms: Date.now() },
              actor: { state: { crime_stat: 0, location: { armistice_zone: true } },
                       vitals: { hunger: { current: 80, max: 100 }, thirst: { current: 80, max: 100 } } },
              vehicle: { state: { name: "Test", flight: { instruments: { hydrogen_fuel: 0.9, quantum_fuel: 0.9 } },
                annunciators: { shld: "ANNUNCIATOR_STATE_NOMINAL", misl: "ANNUNCIATOR_STATE_NOMINAL", thr: "ANNUNCIATOR_STATE_NOMINAL" },
                power: { shield_generators: true }, shields: { level: 0.9 },
                quantum_travel: { state: "QUANTUM_TRAVEL_STATE_IDLE" } } } };
            const steps = [];
            const step = (name, change) => { change(f); const n = said.length; real(f); steps.push([name, said.slice(n)]); };
            const V = f.vehicle.state, A = f.actor;
            step("start", () => {});
            step("hunger low", (x) => { A.vitals.hunger.current = 20; });
            step("hunger still low", (x) => { A.vitals.hunger.current = 22; });
            step("hunger recovers", (x) => { A.vitals.hunger.current = 40; });
            step("hunger low again", (x) => { A.vitals.hunger.current = 19; });
            step("crime + armistice", (x) => { A.state.crime_stat = 1; A.state.location.armistice_zone = false; });
            step("shields low", (x) => { V.shields.level = 0.2; });
            step("shields recover", (x) => { V.shields.level = 0.9; });
            step("shields off", (x) => { V.annunciators.shld = "ANNUNCIATOR_STATE_OFF"; V.shields.level = 0; });
            step("shields spool up", (x) => { V.annunciators.shld = "ANNUNCIATOR_STATE_NOMINAL"; V.shields.level = 0.05; });
            step("missile", (x) => { V.annunciators.misl = "ANNUNCIATOR_STATE_MAJOR_FLASHING"; });
            step("missile still", (x) => {});
            step("qt short jump", (x) => { V.quantum_travel = { state: "QUANTUM_TRAVEL_STATE_TRAVELING", eta_seconds: 0.7 }; });
            step("qt idle", (x) => { V.quantum_travel = { state: "QUANTUM_TRAVEL_STATE_IDLE" }; });
            step("qt far", (x) => { V.quantum_travel = { state: "QUANTUM_TRAVEL_STATE_TRAVELING", eta_seconds: 30 }; });
            step("qt near", (x) => { V.quantum_travel.eta_seconds = 9.4; });
            step("qt nearer", (x) => { V.quantum_travel.eta_seconds = 5; });
            step("contract", (x) => { A.state.tracked_contract = { details: { contract_id: "c1", title: "Job",
                                        ends_at_unix_ms: Date.now() + 4 * 60000 } }; });
            step("contract again", (x) => {});
            // Triebwerke aus: Das Spiel meldet Wasserstoff 0 – kein Alarm (Testflug 2026-12-20)
            step("thrusters off", (x) => { V.annunciators.thr = "ANNUNCIATOR_STATE_OFF"; V.flight.instruments.hydrogen_fuel = 0; });
            step("thrusters on", (x) => { V.annunciators.thr = "ANNUNCIATOR_STATE_NOMINAL"; V.flight.instruments.hydrogen_fuel = 0.9; });
            step("hydrogen", (x) => { V.flight.instruments.hydrogen_fuel = 0.15; });
            alarmCfg.thirst = 0;
            step("thirst disabled", (x) => { A.vitals.thirst.current = 5; });
            const banner = { text: $("alarm").textContent, cls: $("alarm").className, hidden: $("alarm").hidden };
            checkAlarms = real; alarmMode = "off";
            return { steps, banner, log: $("log").textContent };
        })()""")
        got = dict((name, said) for name, said in r["steps"])
        assert got == {
            "start": [], "hunger low": ["Hunger: Nahrung bei 20 %"], "hunger still low": [], "hunger recovers": [],
            "hunger low again": ["Hunger: Nahrung bei 19 %"],
            "crime + armistice": ["CrimeStat gestiegen auf 1", "Armistice-Zone verlassen"],
            "shields low": ["Schilde bei 20 %"], "shields recover": [], "shields off": [], "shields spool up": [],
            "missile": ["Raketenwarnung!"], "missile still": [],
            "qt short jump": [], "qt idle": [], "qt far": [], "qt near": ["Quantum-Ankunft in 9 Sekunden"], "qt nearer": [],
            "contract": ["Kontrakt läuft in 4 Minuten ab: Job"], "contract again": [],
            "thrusters off": [], "thrusters on": [], "hydrogen": ["Wasserstoff bei 15 %"], "thirst disabled": [],
        }, got
        assert r["banner"] == {"text": "Wasserstoff bei 15 %", "cls": "warn", "hidden": False}
        assert "Raketenwarnung!" in r["log"]
    page_run(scenario)


def test_alarm_button_cycles_and_is_remembered(page_run):
    async def scenario(p: Page):
        r = await p.js("""(() => {
            const said = []; speechSynthesis.speak = (u) => said.push(u.text);
            alarmMode = "off"; renderAlarmMode();
            const seen = [];
            for (let i = 0; i < 3; i++) { $("alarm-mode").click(); seen.push([$("alarm-mode").textContent, $("alarm-mode").getAttribute("aria-label"), localStorage.getItem("sc_alarm_mode")]); }
            return { seen, said };
        })()""")
        assert r["seen"] == [["🔔 Ton", "Alarme: Ton", "sound"], ["🔔 Sprache", "Alarme: Sprache", "voice"], ["🔕 aus", "Alarme: aus", "off"]]
        assert r["said"] == ["Alarme mit Sprachausgabe aktiv"]
    page_run(scenario)


def test_status_from_real_game_behaviour(page_run):
    """Verhalten aus dem Testflug vom 2026-12-20: THR vor power.engines, Standby nach dem Einsteigen, Spool im IDLE."""
    async def scenario(p: Page):
        r = await p.js("""(() => {
            const A = (x) => "ANNUNCIATOR_STATE_" + x;
            const fr = (power, ann, extra = {}) => ({ vehicle: { state: Object.assign({ name: "T", power, annunciators: ann }, extra) } });
            const boarded = fr({ powerplants: true, coolers: true }, { pwr: A("NOMINAL"), thr: A("OFF") },
                               { flight: { instruments: { hydrogen_fuel: 0 } } });
            const thrOnly = fr({ powerplants: true }, { pwr: A("NOMINAL"), thr: A("NOMINAL") });   // engines noch false
            const dark = fr({}, { pwr: A("OFF"), thr: A("OFF") });
            const q = (state, spool, cal) => ({ state: "QUANTUM_TRAVEL_STATE_" + state, spool_ratio: spool, calibration_ratio: cal });
            return {
              ready: [statusOf("flight_ready", dark), statusOf("flight_ready", boarded), statusOf("flight_ready", thrOnly)],
              engines: [statusOf("power.engines", boarded), statusOf("power.engines", thrOnly)],
              h2: [hydrogen(boarded.vehicle.state), hydrogen({ annunciators: { thr: A("NOMINAL") }, flight: { instruments: { hydrogen_fuel: 0.5 } } })],
              radar: [radarAlt({ radar_altitude: 3.4028234663852886e38 }), radarAlt({ radar_altitude: 12.5 })],
              spool: [qtSpooling(q("IDLE", 0, 0)), qtSpooling(q("IDLE", 0.4, 0)), qtSpooling(q("ALIGNING", 1, 1)), qtSpooling(q("TRAVELING", 1, 1))],
              toggle: (() => { frame = thrOnly; live.add("v_power_set_thrusters_off");
                               return resolveFav({ action: "v_power_toggle_thrusters", status: "power.engines" }).action; })(),
            };
        })()""")
        assert r["ready"] == [["aus", "off"], ["Standby", "mid"], ["bereit", "on"]]
        assert r["engines"] == [["aus", "off"], ["an", "on"]]
        assert r["h2"] == [None, 0.5]
        assert r["spool"] == [False, True, True, False]
        assert r["radar"] == [None, 12.5]  # im All: keine Radarhöhe statt 3,4·10³⁸ m (undefined → None)
        assert r["toggle"] == "v_power_set_thrusters_off"  # THR an → Ausschalten, auch wenn power.engines noch false ist
    page_run(scenario)


def test_flight_tab_shows_quantum_in_nav_and_old_tabs_still_work(page_run):
    async def scenario(p: Page):
        r = await p.js("""(() => {
            const out = {};
            showTab("quantum"); out.quantum = location.hash;
            showTab("pilot"); out.pilot = location.hash;
            showTab("flight");
            const f = JSON.parse(JSON.stringify(frame)), V = f.vehicle.state;
            V.master_mode = { mode: "VEHICLE_MASTER_MODE_SCM", spooled: true };
            V.quantum_travel = { state: "QUANTUM_TRAVEL_STATE_IDLE" };
            f.actor.state.location = { hierarchy: [{ display_name: "Stanton" }, { display_name: "microTech" }, { display_name: "New Babbage" }] };
            f.actor.state.tracked_contract = { details: { title: "Job", current_objective: { text: "Fly to the station" } } };
            renderFlight(f); out.scm = $("fl-body").textContent;
            V.master_mode.mode = "VEHICLE_MASTER_MODE_NAVIGATION";
            renderFlight(f); out.nav = $("fl-body").textContent;
            V.quantum_travel = { state: "QUANTUM_TRAVEL_STATE_IDLE", spool_ratio: 0.4, calibration_ratio: 0 };
            renderFlight(f); out.spool = $("fl-body").textContent;
            V.quantum_travel = { state: "QUANTUM_TRAVEL_STATE_TRAVELING", eta_seconds: 75, remaining_distance_m: 2.5e9,
                                 destination: { display_name: "Hurston" } };
            renderFlight(f); out.travel = $("fl-body").textContent;
            return out;
        })()""")
        assert r["quantum"] == "#flight" and r["pilot"] == "#onfoot"
        assert "Fahrwerk" in r["scm"] and "microTech › New Babbage" in r["scm"] and "Ziel: Fly to the station" in r["scm"]
        assert "Fahrwerk" not in r["nav"] and "Zustand" in r["nav"] and "Quantum-Treibstoff" in r["nav"]  # NAV im Leerlauf
        assert "Fahrwerk" not in r["spool"] and "Spool" in r["spool"] and "40 %" in r["spool"]
        assert "1:15" in r["travel"] and "Ankunft in" in r["travel"] and "Hurston" in r["travel"] and "2.50 Gm" in r["travel"]
    page_run(scenario)


def test_onfoot_tab_has_player_actions_and_emotes(page_run):
    async def scenario(p: Page):
        r = await p.js("""(() => { showTab("onfoot");
            const favs = [...document.querySelectorAll('[data-favs="onfoot"] button.act')].map((b) => [b.dataset.action, b.disabled]);
            const emotes = [...document.querySelectorAll("#emotes button")].map((b) => b.textContent);
            return { favs, emotes }; })()""")
        assert [a for a, _ in r["favs"]] == ["mobiglas", "v_starmap", "toggleEquipHelmet", "toggle_flashlight", "visor_wipe"]
        assert not any(disabled for _, disabled in r["favs"])  # alle vom (Mock-)Spiel angeboten
        assert len(r["emotes"]) == 34 and "/wave" in r["emotes"] and "/salute" in r["emotes"]
        await p.clear_log()
        await p.js('document.querySelector(\'#emotes button[data-action="emote_wave"]\').click()')
        for _ in range(30):
            if "emote_wave →" in await p.log():
                break
            await asyncio.sleep(0.1)
        assert "emote_wave → ausgelöst" in await p.log()
    page_run(scenario)
