"""Mock des GameTelemetryService zum Entwickeln und Testen ohne laufendes Spiel.

Simuliert: Schiffsflug, Quantum-Zyklus (~70 s), Pilot-Vitalwerte, Ort, Kontrakt,
Debug-Statistiken (1×/s) und einige auslösbare Aktionen. Alternativ spielt
--replay einen Mitschnitt von `verse-cockpit record` in Schleife ab.

Die Aktionen sind eine Teilmenge der echten Liste des Spiels (Namen und Kategorien).
"""

import asyncio
import json
import math
import random
import time
from pathlib import Path

import grpc

from .proto import api_pb2, api_pb2_grpc, dict_to_frame, types_pb2

T = types_pb2
S = api_pb2.TriggerGameActionStatus

# (action_name, category, holdable) – Teilmenge der echten Liste (SC Alpha 5.0.0, 2026-12-19)
MOCK_ACTIONS = [
    ("v_lights", "lights_controller", False),
    ("v_toggle_all_doors", "seat_general", False),
    ("v_toggle_all_doorlocks", "seat_general", False),
    ("v_light_amplification_toggle", "seat_general", False),
    ("v_self_destruct", "spaceship_general", False),
    ("v_flightready", "spaceship_general", False),
    ("v_toggle_landing_system", "spaceship_movement", False),
    ("v_deploy_landing_system", "spaceship_movement", False),
    ("v_vtol_toggle", "spaceship_movement", False),
    ("v_ifcs_reset_gmeter_max", "spaceship_movement", False),
    ("v_ifcs_vector_decoupling_toggle", "spaceship_movement", False),
    ("v_master_mode_set_nav", "spaceship_movement", False),
    ("v_master_mode_set_scm", "spaceship_movement", False),
    ("v_atc_request", "spaceship_movement", False),
    ("v_power_toggle_shields", "spaceship_power", False),
    ("v_power_toggle_weapons", "spaceship_power", False),
    ("v_power_toggle_thrusters", "spaceship_power", False),
    ("v_power_set_thrusters_on", "spaceship_power", False),
    ("v_power_set_thrusters_off", "spaceship_power", False),
    ("v_power_set_shields_on", "spaceship_power", False),
    ("v_power_set_shields_off", "spaceship_power", False),
    ("v_power_set_weapons_on", "spaceship_power", False),
    ("v_power_set_weapons_off", "spaceship_power", False),
    ("v_toggle_qdrive_engagement", "spaceship_quantum", False),
    ("v_toggle_docking_request", "spaceship_docking", False),
    ("v_invoke_ping", "spaceship_radar", True),
    ("mobiglas", "player", False),
    ("toggleEquipHelmet", "player", False),
    ("toggle_flashlight", "player", False),
    ("v_starmap", "player", False),
    ("visor_wipe", "player", False),
    ("emote_agree", "player_emotes", False),
    ("emote_angry", "player_emotes", False),
    ("emote_atease", "player_emotes", False),
    ("emote_attention", "player_emotes", False),
    ("emote_blah", "player_emotes", False),
    ("emote_bored", "player_emotes", False),
    ("emote_bow", "player_emotes", False),
    ("emote_burp", "player_emotes", False),
    ("emote_cheer", "player_emotes", False),
    ("emote_chicken", "player_emotes", False),
    ("emote_clap", "player_emotes", False),
    ("emote_come", "player_emotes", False),
    ("emote_cry", "player_emotes", False),
    ("emote_dance", "player_emotes", False),
    ("emote_disagree", "player_emotes", False),
    ("emote_failure", "player_emotes", False),
    ("emote_flex", "player_emotes", False),
    ("emote_flirt", "player_emotes", False),
    ("emote_gasp", "player_emotes", False),
    ("emote_gloat", "player_emotes", False),
    ("emote_greet", "player_emotes", False),
    ("emote_laugh", "player_emotes", False),
    ("emote_launch", "player_emotes", False),
    ("emote_point", "player_emotes", False),
    ("emote_rude", "player_emotes", False),
    ("emote_salute", "player_emotes", False),
    ("emote_sit", "player_emotes", False),
    ("emote_sleep", "player_emotes", False),
    ("emote_smell", "player_emotes", False),
    ("emote_taunt", "player_emotes", False),
    ("emote_threaten", "player_emotes", False),
    ("emote_wait", "player_emotes", False),
    ("emote_wave", "player_emotes", False),
    ("emote_whistle", "player_emotes", False),
]

DEPLOY = T.VehicleComponentDeploymentState
QT = T.QuantumTravelState
MM = T.VehicleMasterMode


class Sim:
    """Zustand des simulierten Spiels."""

    def __init__(self) -> None:
        self.t0 = time.monotonic()
        self.sequence = 0
        self.gear_deployed = False
        self.lights = False
        self.doors_open = False
        self.doors_locked = True
        self.shields_on = True
        self.coupled = True
        self.weapons_on = True
        self.engines_on = True
        self.engines_at = -10.0  # Zeitpunkt des letzten Schaltens der Triebwerke
        self.vtol = False
        self.master_mode = MM.VEHICLE_MASTER_MODE_NAVIGATION
        self.mode_switch_at = 0.0
        self.uec = 125_000
        self.contract_revision: int | None = None
        self.emitted: set[str] = set()
        self.debug: T.GameDebugInfo | None = None
        self.debug_at = -10.0
        self.gmeter_peak = 1.0

    def elapsed(self) -> float:
        return time.monotonic() - self.t0

    def apply_action(self, name: str) -> None:
        toggles = {
            "v_toggle_landing_system": "gear_deployed", "v_lights": "lights", "v_toggle_all_doors": "doors_open",
            "v_toggle_all_doorlocks": "doors_locked", "v_power_toggle_shields": "shields_on",
            "v_power_toggle_weapons": "weapons_on", "v_power_toggle_thrusters": "engines_on",
            "v_ifcs_vector_decoupling_toggle": "coupled", "v_vtol_toggle": "vtol",
        }
        before = self.engines_on
        if name in toggles:
            setattr(self, toggles[name], not getattr(self, toggles[name]))
        elif name.startswith("v_power_set_") and name.rsplit("_", 2)[-2] in ("thrusters", "shields", "weapons"):
            # gezielte Aktionen, wie sie das Spiel anbietet (Alpha 5.0.0): v_power_set_<system>_on/off
            attr = {"thrusters": "engines_on", "shields": "shields_on", "weapons": "weapons_on"}[name.rsplit("_", 2)[-2]]
            setattr(self, attr, name.endswith("_on"))
        elif name == "v_deploy_landing_system":
            self.gear_deployed = True
        elif name == "v_ifcs_reset_gmeter_max":
            self.gmeter_peak = 1.0
        elif name == "v_master_mode_set_scm":
            self._set_mode(MM.VEHICLE_MASTER_MODE_SCM)
        elif name == "v_master_mode_set_nav":
            self._set_mode(MM.VEHICLE_MASTER_MODE_NAVIGATION)
        if self.engines_on != before:
            self.engines_at = self.elapsed()

    def _set_mode(self, mode: int) -> None:
        if mode != self.master_mode:
            self.master_mode = mode
            self.mode_switch_at = self.elapsed()

    def frame(self, sent_revision: int | None, first: bool) -> api_pb2.TelemetryStreamResponse:
        """sent_revision: zuletzt an diesen Client gesendete Kontrakt-Revision (Details nur 1× pro Revision)."""
        now = self.elapsed()
        self.sequence += 1
        f = api_pb2.TelemetryStreamResponse()
        f.header.sequence = self.sequence
        f.header.game_time_unix_ms = int(time.time() * 1000)

        f.game.state = T.GAME_STATE_IN_GAME
        f.game.game_mode = "SC_Default"
        if now - self.debug_at >= 1.0:
            self.debug_at = now
            self.debug = self._debug(now)
        f.game.debug.CopyFrom(self.debug)

        if first:
            f.events.events.add(type=T.GameEvent.GAME_EVENT_TYPE_ACTOR_ENTER_SEAT)
        for at, name, ev in ((80, "dead", T.GameEvent.GAME_EVENT_TYPE_ACTOR_DEAD),
                             (85, "respawn", T.GameEvent.GAME_EVENT_TYPE_ACTOR_RESPAWN)):
            if now >= at and name not in self.emitted:
                self.emitted.add(name)
                f.events.events.add(type=ev)

        self._actor(f.actor, now, sent_revision)
        self._vehicle(f.vehicle.state, now)
        self._weapons(f.weapons)
        return f

    def _debug(self, now: float) -> T.GameDebugInfo:
        fps = max(5.0, 55 + 12 * math.sin(now / 15) + random.gauss(0, 3))
        d = T.GameDebugInfo(
            fps=fps,
            frame_time_ms=1000 / fps,
            main_thread_ms=1000 / fps * 0.8,
            render_thread_ms=1000 / fps * 0.6,
            gpu_ms=1000 / fps * 0.7,
            universe_time_unix_ms=int(time.time() * 1000),
            shard_id="mock-shard-01",
            shard_name="MOCK-EUW-01",
        )
        d.vram.used_mb, d.vram.budget_mb = 9800, 12000
        d.network.ping_ms = max(10.0, random.gauss(45, 6))
        d.network.packet_loss_percent = max(0.0, random.gauss(0.2, 0.3))
        d.network.bits_per_second_in = 450_000
        d.network.bits_per_second_out = 60_000
        d.server.fps = max(2.0, random.gauss(18, 4))
        d.server.min_frame_time_ms = 30.0
        d.server.max_frame_time_ms = 140.0
        d.server.hitch_count = random.randint(0, 3)
        return d

    def _actor(self, a: T.ActorFrame, now: float, sent_revision: int | None) -> None:
        v = a.vitals
        v.health.current, v.health.max = 100, 100
        v.oxygen.current, v.oxygen.max = 98, 100
        v.hunger.current, v.hunger.max = max(0.0, 80 - now / 30), 100
        v.thirst.current, v.thirst.max = max(0.0, 70 - now / 20), 100
        v.body_temperature.current, v.body_temperature.max = 37.0, 42.0
        v.heart_rate = 72 + 10 * math.sin(now / 7)
        v.gravity = 0.0
        v.pressure = 1.0

        s = a.state
        s.locomotion = T.ACTOR_LOCOMOTION_STATE_SEATED
        s.crew_role = T.ACTOR_CREW_ROLE_PILOT
        s.seat_name = "Pilot Seat"
        s.operator_mode = T.ACTOR_OPERATOR_MODE_FLIGHT
        # Ablauf je 60 s: 0–40 s Kontrakt verfolgt (Fortschritt 0→3), 41 s Auszahlung +25.000, 50 s Ausgabe −1.200
        k, phase = int(now // 60), now % 60
        s.uec_balance = self.uec + 25_000 * (k + (phase >= 41)) - 1_200 * (k + (phase >= 50))
        s.player_name = "MockPilot"
        s.crime_stat = 1 if 20 < now % 150 < 90 else 0
        idx = int((now + 10) // 70) % 2  # Ortswechsel bei Quantum-Ankunft (60 s, 130 s, …)
        place = (("Stanton", "Crusader", "Daymar"), ("Stanton", "Hurston", "Lorville"))[idx]
        for name in place:
            s.location.hierarchy.add(id=f"mock_{name}", display_name=name)
        s.location.jurisdiction.id = f"mock_{place[1]}_jurisdiction"
        s.location.jurisdiction.display_name = ("Crusader Industries", "Hurston Dynamics")[idx]
        s.location.armistice_zone = place[2] == "Lorville"

        if phase < 40:
            done = min(3, int(phase // 12))
            self.contract_revision = k * 10 + done + 1
            c = s.tracked_contract
            c.revision = self.contract_revision
            if sent_revision != self.contract_revision:
                kind = k % 2
                d = c.details
                d.contract_id = ("mock_delivery", "mock_bounty")[kind]
                d.title = ("Delivery: Medical Supplies", "Bounty: Wanted Pilot")[kind]
                d.giver_name = ("Covalex Shipping", "Bounty Hunters Guild")[kind]
                if done < 3:
                    d.current_objective.text = (f"Deliver {done + 1}/3 crates to Shubin Mining SMO-18",
                                                f"Track target {done + 1}/3")[kind]
                d.objectives_completed = done
                d.objectives_total = 3
                d.ends_at_unix_ms = int((time.time() + 40 - phase + 600) * 1000)
        else:
            self.contract_revision = None

        e = a.environment
        e.external_temperature = -21.5
        e.ambient_radiation_rate = 0.02
        e.breathable_atmosphere = False

    def _vehicle(self, v: T.VehicleState, now: float) -> None:
        v.name = "Drake Cutlass Black"
        v.class_name = "DRAK_Cutlass_Black"
        v.manufacturer = "Drake Interplanetary"
        v.type = T.VEHICLE_TYPE_SPACESHIP
        v.lights_enabled = self.lights
        v.doors.open_state = (
            T.VehicleDoorState.DOOR_OPEN_STATE_OPENED if self.doors_open else T.VehicleDoorState.DOOR_OPEN_STATE_CLOSED
        )
        v.doors.lock_state = (
            T.VehicleDoorState.DOOR_LOCK_STATE_LOCKED if self.doors_locked else T.VehicleDoorState.DOOR_LOCK_STATE_UNLOCKED
        )
        A = T.VehicleAnnunciator
        for field in ("pwr", "wpn", "thr", "cool", "qdrv", "radr", "prox", "hit", "misl"):
            setattr(v.annunciators, field, A.ANNUNCIATOR_STATE_NOMINAL)
        v.annunciators.shld = A.ANNUNCIATOR_STATE_NOMINAL if self.shields_on else A.ANNUNCIATOR_STATE_OFF
        v.annunciators.thr = A.ANNUNCIATOR_STATE_NOMINAL if self.engines_on else A.ANNUNCIATOR_STATE_OFF
        if 40 < now % 90 < 44:
            v.annunciators.misl = A.ANNUNCIATOR_STATE_MAJOR_FLASHING

        p = v.power
        p.powerplants = p.coolers = p.life_support = True
        # wie im Spiel (Testflug 2026-12-20): power.engines meldet „an“ erst etwa 2 s nach dem Einschalten, THR sofort
        p.engines = self.engines_on and now - self.engines_at >= 2.0
        p.weapons = self.weapons_on
        p.gravity_generators = p.sensors = True
        p.shield_generators = p.shield_emitters = self.shields_on
        v.shields.level = 0.92 if self.shields_on else 0.0
        v.shields.faces.extend([0.95, 0.9, 1.0, 0.85] if self.shields_on else [0, 0, 0, 0])
        v.health = 0.87
        v.master_mode.mode = self.master_mode
        v.master_mode.spooled = now - self.mode_switch_at > 3.0

        cycle = now % 70
        q = v.quantum_travel
        # wie im Spiel: Spool (≈ 6 s) und Kalibrierung (≈ 6 s) laufen im Zustand IDLE, ALIGNING nur kurz vor dem Sprung
        if cycle < 27:
            q.state = QT.QUANTUM_TRAVEL_STATE_IDLE
            if cycle >= 15:
                q.spool_ratio = min(1.0, (cycle - 15) / 6)
                q.calibration_ratio = max(0.0, min(1.0, (cycle - 21) / 6))
        elif cycle < 28:
            q.state = QT.QUANTUM_TRAVEL_STATE_ALIGNING
            q.spool_ratio = q.calibration_ratio = 1.0
        elif cycle < 60:
            q.state = QT.QUANTUM_TRAVEL_STATE_TRAVELING
            q.spool_ratio = q.calibration_ratio = 1.0
            q.eta_seconds = 60 - cycle
            q.remaining_distance_m = (60 - cycle) * 2.0e8
        else:
            q.state = QT.QUANTUM_TRAVEL_STATE_COOLDOWN
        if q.state in (QT.QUANTUM_TRAVEL_STATE_ALIGNING, QT.QUANTUM_TRAVEL_STATE_TRAVELING):
            target = ("Hurston", "Daymar")[int((now + 10) // 70) % 2]
            q.destination.id = f"mock_{target}"
            q.destination.display_name = target

        fl = v.flight
        fl.state.is_landed = False
        fl.state.vtol = DEPLOY.VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED if self.vtol else DEPLOY.VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED
        fl.state.gear = DEPLOY.VEHICLE_COMPONENT_DEPLOYMENT_STATE_DEPLOYED if self.gear_deployed else DEPLOY.VEHICLE_COMPONENT_DEPLOYMENT_STATE_RETRACTED
        st = fl.settings
        for name in ("ifcs_esp", "ifcs_gravity_compensation", "ifcs_g_safe", "ifcs_stability", "ifcs_core",
                     "ifcs_proximity_assist", "ifcs_cruise_mode", "ifcs_speed_limiter"):
            getattr(st, name).enabled = True
        for name in ("ifcs_gravity_compensation", "ifcs_g_safe", "ifcs_stability", "ifcs_core", "ifcs_speed_limiter"):
            getattr(st, name).active = True
        st.ifcs_coupled.enabled = True
        st.ifcs_coupled.active = self.coupled
        ins = fl.instruments
        traveling = q.state == QT.QUANTUM_TRAVEL_STATE_TRAVELING
        ins.speed = 2.0e8 if traveling else max(0.0, 180 + 60 * math.sin(now / 9))
        # wie im Spiel: bei abgeschalteten Triebwerken meldet es Wasserstoff 0
        ins.hydrogen_fuel = max(0.0, 0.95 - now / 3000) if self.engines_on else 0.0
        ins.quantum_fuel = max(0.0, 0.8 - now / 6000)
        g = 1.0 + abs(math.sin(now / 4)) * 2.5
        self.gmeter_peak = max(self.gmeter_peak, g)
        ins.g_meter.current, ins.g_meter.max = g, self.gmeter_peak
        ins.boost.reserves = 0.7
        ins.radar_altitude = 1200 + 300 * math.sin(now / 11)
        ins.altitude = ins.radar_altitude + 150
        ins.vertical_speed_indicator = 300 / 11 * math.cos(now / 11)
        ins.atmospheric_density = 0.0
        ins.heading = (now * 3) % 360

    def _weapons(self, w: T.WeaponsFrame) -> None:
        w.preset_index = 0
        w.preset_name = "All Weapons"
        for name in ("CF-337 Panther Repeater", "CF-337 Panther Repeater", "M5A Cannon"):
            w.weapons.add(name=name, is_powered=True, ready_to_fire=True, contained_in_preset=True)
        w.countermeasures.add(type=T.Countermeasures.COUNTERMEASURE_TYPE_DECOY, amount=24)
        w.countermeasures.add(type=T.Countermeasures.COUNTERMEASURE_TYPE_NOISE, amount=12)


class MockService(api_pb2_grpc.GameTelemetryServiceServicer):
    def __init__(self, passphrase: str, interval_ms: int, actions_enabled: bool, replay: Path | None):
        self.passphrase = passphrase
        self.interval = interval_ms / 1000
        self.actions_enabled = actions_enabled
        self.sim = Sim()
        self.last_trigger: dict[str, float] = {}
        self.replay_frames = self._load_replay(replay) if replay else None

    @staticmethod
    def _load_replay(path: Path) -> list:
        frames = [dict_to_frame(json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
        if not frames:
            raise SystemExit(f"Keine Frames in {path}")
        print(f"[mock] Replay: {len(frames)} Frames aus {path}")
        return frames

    async def _check_auth(self, context) -> None:
        auth = dict(context.invocation_metadata()).get("authorization")
        if auth != f"Bearer {self.passphrase}":
            await context.abort(grpc.StatusCode.UNAUTHENTICATED, "missing or wrong passphrase")

    async def TelemetryStream(self, request, context):
        await self._check_auth(context)
        print("[mock] Client verbunden (TelemetryStream)")
        if self.replay_frames:
            i = 0
            while True:
                yield self.replay_frames[i % len(self.replay_frames)]
                i += 1
                await asyncio.sleep(self.interval)
        sent_revision = None
        first = True
        while True:
            yield self.sim.frame(sent_revision, first)
            sent_revision = self.sim.contract_revision
            first = False
            await asyncio.sleep(self.interval)

    async def ListTriggerableActions(self, request, context):
        await self._check_auth(context)
        resp = api_pb2.ListTriggerableActionsResponse()
        for name, category, holdable in MOCK_ACTIONS:
            resp.actions.add(action_name=name, category=category, holdable=holdable)
        return resp

    async def TriggerGameAction(self, request, context):
        await self._check_auth(context)
        name = request.action_name
        print(f"[mock] TriggerGameAction {name} hold_ms={request.hold_ms if request.HasField('hold_ms') else '-'}")
        if not self.actions_enabled:
            # Verhalten des echten Spiels hier undokumentiert; der Mock antwortet mit FAILED.
            return api_pb2.TriggerGameActionResponse(status=S.TRIGGER_GAME_ACTION_STATUS_FAILED, message="actions disabled")
        known = {n: h for n, _, h in MOCK_ACTIONS}
        if name not in known:
            return api_pb2.TriggerGameActionResponse(status=S.TRIGGER_GAME_ACTION_STATUS_UNKNOWN_ACTION)
        if request.HasField("hold_ms") and request.hold_ms and not known[name]:
            return api_pb2.TriggerGameActionResponse(status=S.TRIGGER_GAME_ACTION_STATUS_HOLD_NOT_ALLOWED)
        now = time.monotonic()
        if now - self.last_trigger.get(name, -1.0) < 0.2:
            return api_pb2.TriggerGameActionResponse(status=S.TRIGGER_GAME_ACTION_STATUS_RATE_LIMITED)
        self.last_trigger[name] = now
        self.sim.apply_action(name)
        return api_pb2.TriggerGameActionResponse(status=S.TRIGGER_GAME_ACTION_STATUS_OK)


async def serve(addr: str, passphrase: str, interval_ms: int = 50, actions_enabled: bool = True,
                replay: Path | None = None) -> None:
    server = grpc.aio.server()
    api_pb2_grpc.add_GameTelemetryServiceServicer_to_server(
        MockService(passphrase, interval_ms, actions_enabled, replay), server
    )
    server.add_insecure_port(addr)
    await server.start()
    print(f"[mock] GameTelemetryService-Mock lauscht auf {addr} (Intervall {interval_ms} ms)")
    await server.wait_for_termination()
