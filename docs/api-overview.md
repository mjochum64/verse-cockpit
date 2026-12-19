# Star Citizen SDK – API-Übersicht (Phase 1)

Stand: 2026-12-19 · SDK-Release **sc-5.0.4** (einziges veröffentlichtes Release) · Spielversion **Star Citizen Alpha 5.0.0** · Schema `sc.game.telemetry.v1`

## Quellen

| Quelle | Inhalt |
|---|---|
| https://developers.robertsspaceindustries.com/ | Portal: „Development Resources for Star Citizen“ (SDK + StarDeck-Plugin für Stream Deck) |
| https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/ | SDK-Übersicht |
| https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/telemetry/ | Anleitung Telemetry-Service |
| https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/api/ | Generierte API-Referenz („Telemetry API 5.0.4“) |
| https://developers.robertsspaceindustries.com/sc/sdk/5.0.0/download/ | Download-Seite → GitHub |
| https://github.com/cig-oss/starcitizen-sdk/releases (`starcitizen-sdk-sc-5.0.4.zip`) | **Maßgebliche Quelle**: `.proto`-Dateien, Doku, Rust-Crates, Telemetry Viewer |

Alle Seiten sind **ohne Login** erreichbar (HTTP 200). Detailseiten der Referenz verwenden kleingeschriebene Slugs, z. B. `.../messages/vehicleframe/`, `.../enums/gameevent-gameeventtype/`.
Die Feldtabellen unten stammen direkt aus `api.proto` und `types.proto` im Release-ZIP.

## Was diese API ist – und was nicht

- **Keine Web-/Cloud-API.** Es gibt keine REST-Endpunkte, keine Server von RSI und keinen Zugriff auf Account-, Hangar-, Org- oder Marktdaten.
- Es ist ein **lokaler gRPC-Server im Spielclient** (`GameTelemetryService`). Er liefert Live-Telemetrie des **eigenen** laufenden Spiels und kann einige wenige Spielaktionen auslösen.
- Zielgruppe laut RSI: Hardware-Integrationen (Cockpit-Displays, Stream Deck, Force Feedback) und Companion-Apps.

## Verbindung und Aktivierung

| Punkt | Wert |
|---|---|
| Protokoll | gRPC (HTTP/2), Protobuf proto3, **unverschlüsselt** (kein TLS) |
| Adresse | `127.0.0.1:2942` (Port über `grpc.client.server.port` einstellbar, 1024–65535) |
| Standard | **aus**. Einschalten im Spiel unter *Options → Comms, FOIP, VR & Head Tracking → Game Telemetry = Yes* |
| Mehrere Clients | erlaubt |

Console-Variablen, in `user.cfg` im Installationsordner oder in der Spielkonsole:

| CVar | Default | Wirkung |
|---|---|---|
| `server.game.telemetry.enabled` | `0` | Service an/aus |
| `server.game.telemetry.passphrase` | leer | Passphrase (≤ 128 druckbare ASCII-Zeichen). Ist sie leer, erzeugt das Spiel eine. |
| `server.game.telemetry.trigger.actions.enabled` | `0` | erlaubt `TriggerGameAction` |
| `server.game.telemetry.debug.displayinfo` | `0` | füllt `GameFrame.debug` (FPS, Ping, VRAM, Shard), 1×/s aktualisiert |
| `server.game.telemetry.stream.interval.ms` | `50` | Frame-Intervall pro Client (50 ms ≈ 20 Hz) |
| `grpc.client.server.external` | `0` | `0` = nur localhost, `1` = alle Interfaces (`0.0.0.0`). RSI warnt: Passphrase und Daten laufen dann im Klartext übers Netz. |
| `grpc.client.server.port` | `2942` | TCP-Port |

## Authentifizierung

- **Kein Developer-Account, kein API-Key, kein OAuth.** Die API ist ohne Freischaltung nutzbar. Man braucht nur ein laufendes Spiel mit aktivierter Telemetrie.
- Einziger Mechanismus ist eine **Passphrase** aus den Spieloptionen. Sie wird bei jedem Call als gRPC-Metadata mitgeschickt:
  `authorization: Bearer <passphrase>` (wobei `Bearer ` case-sensitiv ist).
- Fehlercodes:

| gRPC-Status | Ursache |
|---|---|
| `UNAUTHENTICATED` | Passphrase fehlt oder ist falsch. Kommt auch, wenn der Spieler die Passphrase neu erzeugt: Offene Streams werden dann geschlossen. |
| `RESOURCE_EXHAUSTED` | Nach mehreren falschen Passphrasen schlägt bis zu 1 s lang jeder Call fehl, auch mit der richtigen. |
| `UNAVAILABLE` | Das Spiel hat noch keine Passphrase. |

→ Für unsere Tools: Die Passphrase kommt als `SC_TELEMETRY_PASSPHRASE` in eine lokale `.env`. Ins Repo kommt nur ein Platzhalter in `.env.example`.

## Rate Limits

| Bereich | Limit |
|---|---|
| Stream | 1 Frame pro `stream.interval.ms` (Default 50 ms ≈ 20 Hz). ⚠ Die Web-Referenz sagt „~30Hz“, `api.proto` und die Anleitung sagen ~20 Hz. Maßgeblich ist das Proto. |
| `TriggerGameAction` | dieselbe Aktion frühestens nach **200 ms** wieder, sonst `RATE_LIMITED`. Ebenso `RATE_LIMITED`, solange ein Hold derselben Aktion läuft. RSI: „heavily rate limited“, nur auf Spieleraktion auslösen, nicht in Schleifen oder per Timer. |
| Debug-Info | 1×/s aktualisiert |
| Clients pro Spiel | keine Angabe gefunden |

## Endpunkte (RPCs)

`service GameTelemetryService`:

| RPC | Typ | Request → Response |
|---|---|---|
| `TelemetryStream` | Server-Streaming | `TelemetryStreamRequest {}` → `stream TelemetryStreamResponse` |
| `ListTriggerableActions` | Unary | `ListTriggerableActionsRequest {}` → `ListTriggerableActionsResponse { repeated TriggerableAction actions }` |
| `TriggerGameAction` | Unary | `TriggerGameActionRequest { action_name, optional hold_ms }` → `TriggerGameActionResponse { status, message }` |

### Spielaktionen auslösen

- `TriggerableAction { string action_name; string category; bool holdable }`
- `hold_ms`: Taste halten (max. 10 s), nur bei `holdable`
- Laut Doku umfasst die Liste Lichter, mobiGlas, Emotes, Sitz- und Operator-Modi, Türen, Schiffs-Energie sowie Flugsteuerung (Fahrwerk, VTOL, Flugassistenten). **Keine Kampfaktionen.**
- Bekannte Namen aus Doku und Code: `v_deploy_landing_system`, `v_toggle_landing_system`, `v_invoke_ping`, `v_master_mode_set_scm`, `v_master_mode_set_stealth`, `v_ifcs_reset_gmeter_max`. Die vollständige Liste gibt es nur zur Laufzeit über `ListTriggerableActions`.
- Statuswerte (`TriggerGameActionStatus`): `OK`, `UNKNOWN_ACTION`, `MAP_INACTIVE` (Aktion passt nicht zur Situation, z. B. Schiffsaktion zu Fuß), `RATE_LIMITED`, `FAILED`, `HOLD_NOT_ALLOWED`, `FILTERED` (Cutscene, Menü, Pilot außer Gefecht)

## Datenmodell: Telemetrie-Frame

`TelemetryStreamResponse`. Jeder Sub-Frame ist nur vorhanden, solange er zutrifft.

| Feld | Typ | Vorhanden |
|---|---|---|
| `header` | `FrameHeader { uint64 sequence; int64 game_time_unix_ms }` | immer. `sequence` steigt um 1; bleibt sie stehen, ist der Stream eingefroren. |
| `game` | `GameFrame` | immer |
| `actor` | `ActorFrame` | solange eine Spielfigur existiert |
| `vehicle` | `VehicleFrame` | wenn man ein Fahrzeug steuert |
| `weapons` | `WeaponsFrame` | wenn Waffensteuerung verfügbar ist |
| `turret` | `TurretFrame` | in einem bemannten Turm |
| `events` | `EventsFrame` | diskrete Events seit dem letzten Frame |
| `force_feedback` | `ForceFeedbackFrame` | laut Website „Not filled yet“ |

### GameFrame
`state` (GameState: `FRONT_END`, `LOADING`, `IN_GAME`) · `menu_open` · `game_mode` (z. B. `"SC_Default"`, `"EA_Duel"`) · `optional debug: GameDebugInfo`

`GameDebugInfo`: `fps`, `frame_time_ms`, `main_thread_ms`, `render_thread_ms`, `gpu_ms?`, `vram? {used_mb, budget_mb}`, `network? {ping_ms, packet_loss_percent, bits_per_second_in/out}`, `server? {fps, min/max_frame_time_ms, hitch_count}`, `universe_time_unix_ms`, `shard_id?`, `shard_name?`

### ActorFrame (Spielfigur)
- **`vitals`** (`ActorVitals`): `health`, `oxygen`, `hunger`, `thirst`, `body_temperature` (°C), jeweils als `Gauge {current, max}`; außerdem `heart_rate` (BPM), `gravity` (G), `pressure` (atm), `intoxication_level` (0–3)
- **`state`** (`ActorState`): `locomotion` (`ON_FOOT`/`EVA`/`SEATED`), `crew_role` (`PILOT`/`GUNNER`/`CREW`), `seat_name`, **`uec_balance`** (int64), `operator_mode?` (`FLIGHT`, `COMBAT`, `TURRET`, `MISSILE`, `SCANNING`, `MINING`, `QUANTUM_NAVIGATION`, `REFUEL`, `SALVAGE`, …), **`location?`**, **`tracked_contract?`**, **`crime_stat`**, `player_name`
  - `ActorLocation`: `hierarchy` (Liste `LocationName {id, display_name}` von außen nach innen: System → Planet → Mond → Ort), `jurisdiction?`, `armistice_zone`
  - `ActorContract`: `revision`; `details?` kommt nur einmal pro Revision und muss im Client zwischengespeichert werden. Inhalt von `ContractDetails`: `contract_id`, `title`, `giver_name`, `current_objective? {text}`, `objectives_completed`, `objectives_total`, `ends_at_unix_ms?`
- **`environment`** (`ActorEnvironment`): `external_temperature` (°C), `ambient_radiation_rate`, `breathable_atmosphere`

### VehicleFrame → VehicleState (Fahrzeug)
- Identität: `name` (z. B. „RSI Aurora Mk I MR“), `class_name`, `manufacturer`, `type` (`SPACESHIP`/`GROUND`/`GRAVLEV`/`BOAT`), `lights_enabled`
- `health?` (0–1), `shields? {level, faces[]}` (1, 2 oder 4 Faces: F/B/L/R)
- `doors? {open_state, lock_state}`
- `annunciators?`: Warnpanel `pwr, wpn, thr, shld, cool, qdrv, radr, prox, hit, misl`, je `NOMINAL/OFF/MINOR_*/MAJOR_*`
- `power?`: Bools für `powerplants, engines, weapons, coolers, life_support, gravity_generators, sensors, shield_generators, shield_emitters`
- `master_mode? {mode: NAVIGATION/SCM/STEALTH, spooled}`
- `quantum_travel?`: `state` (`OFF/IDLE/ALIGNING/TRAVELING/COOLDOWN`), `spool_ratio`, `calibration_ratio`, `destination?`, `eta_seconds?`, `remaining_distance_m?`
- `flight?`:
  - `state`: `is_landed`, `gear?`, `vtol?`, `transformation?` (`RETRACTED/DEPLOYING/DEPLOYED/RETRACTING`)
  - `instruments`: `speed` (m/s), `hydrogen_fuel` (0–1), `quantum_fuel?` (0–1), `g_meter? Gauge`, `boost {engaged, output, reserves, critical}`, `altitude?` (m, nur nahe Planeten), `radar_altitude` (m), `vertical_speed_indicator` (m/s), `atmospheric_density` (kg/m³), `heading` (0–360°)
  - `settings`: IFCS-Flags als `Availability {enabled, active}` (`coupled`, `esp`, `gravity_compensation`, `g_safe`, `cruise_mode`, `speed_limiter`, `proximity_assist(_landing)`, `stability`, `core`, `command_behaviour`, `wind_compensation`) sowie HUD-Bools

### WeaponsFrame / TurretFrame / Events / ForceFeedback
- `WeaponsFrame`: `settings` (8 Bools, z. B. `gimbals_locked`, `staggered_fire`), `preset_index`, `preset_name`, `weapons[] {name, is_powered, ready_to_fire, contained_in_preset}`, `countermeasures[] {type: DECOY/NOISE, amount}`
- `TurretFrame`: nur `light_amplification`
- `EventsFrame.events[]`: `GameEvent.type` ∈ `ACTOR_SPAWN`, `ACTOR_DEAD`, `ACTOR_ENTER_SEAT`, `ACTOR_LEAVE_SEAT`, `ACTOR_RESPAWN`, `ACTOR_DOWNED`, jeweils **ohne Zusatzdaten**
- `ForceFeedbackFrame`: `angular`/`linear` (x/y/z je `{resistance, damping}`), `gunfire`, `stick_shaker` (0–1)

### Beispiel-Response
Weder die Website noch das SDK enthalten eine Beispiel-Response. Zur Illustration folgt ein **konstruiertes** Beispiel in JSON-Darstellung (protobuf → JSON). Die Werte sind ausgedacht, die Struktur folgt dem Proto:

```json
{
  "header": { "sequence": "48211", "gameTimeUnixMs": "1766137200000" },
  "game":   { "state": "GAME_STATE_IN_GAME", "menuOpen": false, "gameMode": "SC_Default" },
  "actor": {
    "vitals": { "health": {"current": 100, "max": 100}, "heartRate": 72, "gravity": 1.0 },
    "state": {
      "locomotion": "ACTOR_LOCOMOTION_STATE_SEATED", "crewRole": "ACTOR_CREW_ROLE_PILOT",
      "uecBalance": "125000", "crimeStat": 0,
      "location": { "hierarchy": [ {"id": "…", "displayName": "Stanton"}, {"id": "…", "displayName": "Hurston"} ],
                    "armisticeZone": false }
    }
  },
  "vehicle": { "state": {
    "name": "RSI Aurora Mk I MR", "type": "VEHICLE_TYPE_SPACESHIP",
    "flight": { "instruments": { "speed": 212.4, "hydrogenFuel": 0.81, "quantumFuel": 0.64, "heading": 87.0 } },
    "quantumTravel": { "state": "QUANTUM_TRAVEL_STATE_IDLE" }
  } }
}
```

## Werkzeuge im SDK

| Bestandteil | Sprache | Nutzen für uns |
|---|---|---|
| `api.proto`, `types.proto` | Protobuf | Daraus generieren wir mit `grpcio-tools` einen Python-Client. Eine offizielle Python-Library gibt es nicht. |
| `sc-telemetry-client` | Rust | Referenz für Auth, Reconnect und Backoff |
| `sc-telemetry-mock` | Rust | Fake-Server, der Capture-Dateien abspielen und Fehler simulieren kann. Das Quickstart-Beispiel sendet allerdings nur die Herzfrequenz. |
| `sc-field-catalog` (`fields.toml`) | Rust/TOML | Labels, Einheiten und Grenzen pro Feld |
| Telemetry Viewer | Tauri (Rust + TS) | Fertiges Dashboard. Als Binary gibt es nur `telemetry-viewer.exe` (Windows). |

## Nutzungsbedingungen (relevant für die Tool-Auswahl)

Lizenz: *Star Citizen Developer Terms and Licence*, source-available.

- Nur **kostenlose, nicht-kommerzielle** Projekte. Forks bzw. Releases müssen als inoffiziell gekennzeichnet sein, ohne Marke „Star Citizen SDK“.
- §4: **Der Spieler steuert jede Aktion.** Befehle dürfen nur auf bewusste Spieleraktion gesendet werden (Taste, Button). Eine Anzeige darf sich automatisch aktualisieren, darf aber **nie selbst eine Spielaktion auslösen**. Verboten sind Automatisierung, Bots, Makros und Vorteilsnahme.
- §5: Telemetrie bleibt **auf dem Gerät des Spielers**, es sei denn, eine Übertragung ist ausdrücklich dokumentiert. Kein Poolen über mehrere Spieler, kein Tracking oder Profiling.
- Stabilität: Das Schema kann sich mit jedem Patch ändern; erst ein `v2`-Paket bedeutet einen Breaking Change. Wir pinnen auf `v1`.

## Offene Punkte und Risiken

1. **Linux:** Star Citizen läuft offiziell nur unter Windows. Unter EndeavourOS läuft das Spiel über Wine/Proton (z. B. LUG-Helper, Lutris). Ob der gRPC-Server dann auf `127.0.0.1:2942` des Linux-Hosts erreichbar ist, ist **nicht dokumentiert und noch nicht getestet**. Erwartung: ja, weil Wine den Netzwerk-Stack des Hosts nutzt. → Frage an dich: Wie spielst du? Unter Wine auf diesem Rechner oder auf einem separaten Windows-PC? Im zweiten Fall bräuchte es `grpc.client.server.external = 1`, mit dem Klartext-Risiko im LAN.
2. **Testen ohne Spiel:** Der offizielle Mock ist in Rust geschrieben und liefert nur minimale Daten. Für die Python-Prototypen wäre ein kleiner Python-Mock-Server mit realistischen Frames sinnvoll.
3. Unstimmigkeit 20 Hz vs. ~30 Hz zwischen Website und Proto, siehe oben.
4. Die vollständige Liste auslösbarer Aktionen ist nur zur Laufzeit abrufbar.

## Ergebnisse aus dem ersten Test mit dem echten Spiel (2026-12-19)

- **Proton:** Der Service ist unter Proton auf dem Linux-Host unter `127.0.0.1:2942` erreichbar. Die Passphrase-Authentifizierung funktioniert.
- Im Hauptmenü: `GAME_STATE_FRONT_END`, `game_mode = "SC_Frontend"`, Debug-Info vorhanden, kein `actor`/`vehicle`.
- `ListTriggerableActions` liefert **191 Aktionen** in 17 Kategorien, u. a. `spaceship_movement` (51), `player_emotes` (34), `seat_general` (26), `spaceship_weapons` (21), `spaceship_salvage` (16), `spaceship_power` (12).
- **`v_master_mode_set_stealth` fehlt**, obwohl die Doku es erwähnt. Vorhanden sind `v_master_mode_set_nav`, `v_master_mode_set_scm` und `v_master_mode_cycle`.
- Die Liste enthält auch folgenschwere Aktionen (`v_self_destruct`, `v_eject`, `v_emergency_exit`, `v_power_set_off`). Das Panel fragt dafür nach.
5. Freischaltung: **nicht nötig.** Es gibt keine gesperrten Unterseiten und kein Developer-Programm. Man braucht nur einen eigenen Spielaccount, Telemetrie in den Optionen und die Passphrase.
