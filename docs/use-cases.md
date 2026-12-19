# Use-Case-Katalog (Phase 2)

Stand: 2026-12-19 · Basis: [api-overview.md](api-overview.md) · Zielumgebung: EndeavourOS, KDE Plasma 6 (Wayland), Spiel unter Proton auf demselben Rechner, Python

Aufwand: **S** ≈ ein Abend · **M** ≈ 2–3 Abende · **L** ≈ eine Woche und mehr (jeweils inklusive Test gegen das laufende Spiel).

## Gemeinsame Basis (für jede Idee nötig)

| Baustein | Inhalt | Aufwand |
|---|---|---|
| **B1 Python-Client** | Stubs aus `api.proto`/`types.proto` generieren (`grpcio-tools`), Passphrase aus `.env`, Reconnect mit Backoff, sauberes Behandeln von `UNAUTHENTICATED`/`UNAVAILABLE` | S |
| **B2 Recorder + Mock** | Stream als Datei mitschneiden (`.jsonl` oder längenpräfixiertes Protobuf) und über einen kleinen Python-gRPC-Mock-Server wieder abspielen. So lässt sich ohne laufendes Spiel entwickeln und testen. | S–M |

Der erste Prototyp baut B1 und B2 mit. Jeder weitere Prototyp nutzt sie nur noch.

Die Wahrscheinlichkeit, dass der Port unter Proton erreichbar ist, ist hoch, aber das ist noch ungetestet. Das ist der erste Prüfschritt in Phase 3.

## Ideen

### 1. Session-Logger mit Verdienst-Auswertung
Schreibt pro Spielsitzung lokal in SQLite: UEC-Verlauf, verfolgte Kontrakte (Titel, Geber, Start und Ende, Fortschritt), Tode und Downs, besuchte Orte (aus `location.hierarchy`), Quantum-Reisen und CrimeStat-Änderungen. Ein CLI-Report zeigt dann „UEC/Stunde“, „Kontrakte nach Typ und Ertrag“ und „Zeit pro System/Planet“.
- **Endpunkte:** `TelemetryStream` → `actor.state` (`uec_balance`, `tracked_contract`, `location`, `crime_stat`), `events`, `vehicle.state.quantum_travel`
- **Aufwand:** M
- **Nutzen:** Du siehst, welche Aktivitäten sich lohnen; eine Spielhistorie, die das Spiel selbst nicht bietet.
- **Grenze:** Ein Kontrakt erscheint nur, solange er *verfolgt* ist. Kontraktzahlungen lassen sich nur indirekt über die UEC-Differenz zuordnen.

### 2. Performance-Logger für Proton-Tuning
Zeichnet FPS, Frametime, Main-/Render-Thread, GPU-Zeit, VRAM, Ping, Paketverlust, Server-FPS und Shard auf. Jede Aufnahme bekommt ein Label, etwa `--label "proton-ge-10, dxvk-async"`. Der Vergleichsreport zeigt Median, P1-Low und Hitches, getrennt nach Ort, weil Städte anders laufen als der Weltraum.
- **Endpunkte:** `TelemetryStream` → `game.debug` (setzt `debug.displayinfo = 1` voraus), `actor.state.location`
- **Aufwand:** S–M
- **Nutzen:** Belastbare Zahlen statt Gefühl, wenn du Proton-Versionen, Treiber oder Settings wechselst. Du kannst Client-Probleme von Server- und Shard-Problemen trennen.

### 3. Alarme: KDE-Benachrichtigungen und Sprachausgabe
Ein Hintergrunddienst meldet Ereignisse als Plasma-Notification (D-Bus, `notify-send`), als Ton (`pw-play`) und optional per lokaler Sprachausgabe (`spd-say`/Piper). Beispiele: „Quantum-Ankunft in 10 s“, „Wasserstoff unter 20 %“, „Kontrakt läuft in 5 min ab“, „CrimeStat erhöht“, „Hunger/Durst niedrig“, „Raketenwarnung“, „Armistice-Zone verlassen“. Schwellen werden in einer TOML-Datei konfiguriert.
- **Endpunkte:** `TelemetryStream` → `vehicle.state.*`, `actor.vitals`, `actor.state`, `annunciators`
- **Aufwand:** S (nur Ton/TTS) bis M (konfigurierbare Regeln)
- **Nutzen:** Lange Quantum-Reisen ohne ständig auf den Bildschirm zu schauen; weniger vergessene Durst-Tode und abgelaufene Kontrakte.
- **Hinweis:** Im Vollbild zeigt Plasma Notifications eventuell nicht an. Ton und TTS funktionieren immer.

### 4. Live-Dashboard im Terminal (TUI)
Ein `textual`-Dashboard für den zweiten Monitor mit Schiffsstatus, Treibstoff, Schilden, Warnleuchten, Quantum-Countdown, Kontraktziel, Vitalwerten und Ort/Jurisdiktion.
- **Endpunkte:** `TelemetryStream` (alle Sub-Frames)
- **Aufwand:** M
- **Nutzen:** Ein Zweitbildschirm-Cockpit unter Linux. Der offizielle Viewer existiert nur als `.exe`, wäre aber selbst baubar.
- **Abgrenzung:** Überschneidet sich stark mit dem offiziellen Telemetry Viewer. Unter Linux müsstest du den Viewer aber selbst bauen (Tauri, Rust, Node).

### 5. Action-Pad (Handy/Tablet oder Zusatztastatur)
Eine kleine Weboberfläche mit Buttons für Fahrwerk, Lichter, Türen, Energie, Master-Mode usw. Jeder Button zeigt seinen Live-Status aus der Telemetrie, z. B. ob das Fahrwerk ausgefahren ist. Alternativ ein Linux-Eingabegerät (Macro-Pad, Numpad) über `evdev`.
- **Endpunkte:** `ListTriggerableActions`, `TriggerGameAction`, `TelemetryStream` (für den Status)
- **Aufwand:** M
- **Nutzen:** Eine Stream-Deck-artige Bedienung unter Linux ohne Stream Deck, mit echtem Statusfeedback statt blind gedrückter Tasten.
- **Bedingungen:** „Game Telemetry Actions“ muss eingeschaltet sein. Lizenz §4: Jede Aktion nur auf Knopfdruck, das ist erfüllt. Als Webseite im LAN verlassen Daten den Rechner, allerdings nur zu deinem eigenen Gerät (§5 „connected local peripherals“). Das ist vertretbar, aber Klartext-HTTP, also nur im Heimnetz.

### 6. Kontrakt-Begleiter
Ein Ausschnitt aus 1 und 3: Er zeigt nur den verfolgten Kontrakt mit aktuellem Ziel, Fortschritt (x/y) und Countdown bis zum Ablauf. Er warnt vor Ablauf und protokolliert Abschluss oder Abbruch.
- **Endpunkte:** `actor.state.tracked_contract`
- **Aufwand:** S
- **Nutzen:** Ein schneller Einstieg mit sichtbarem Ergebnis.

### 7. Rohdaten-Explorer / Recorder (= Basis B2 als eigenes Tool)
`sc-telemetry record` / `replay` / `inspect`: Mitschnitte durchsuchen, Felder über die Zeit plotten und herausfinden, welche Felder in welcher Situation gesetzt sind.
- **Aufwand:** S–M
- **Nutzen:** Eher ein Entwicklerwerkzeug, aber Grundlage für alles andere.

## Bewusst ausgeschlossen

| Idee | Grund |
|---|---|
| Fahrwerk automatisch ausfahren, wenn die Höhe sinkt; Auto-Master-Mode u. Ä. | Lizenz §4: Telemetrie darf **nie** selbst eine Spielaktion auslösen |
| Streaming-Overlay (OBS) mit Live-Daten | Daten verlassen das Gerät und gehen an Dritte (§5); höchstens grenzwertig |
| Daten mit Freunden oder der Org teilen, Leaderboards | §5: kein Poolen über mehrere Spieler |
| Handelsrouten-Planer mit Marktpreisen | Die API enthält keine Markt-, Inventar- oder Fracht-Daten |
| Force-Feedback-Bridge für Joysticks | `force_feedback` laut RSI „not filled yet“ |

## Empfehlung

Für den ersten Prototyp: **#2 Performance-Logger**. Er ist klein, für dich als Proton-Spieler direkt nützlich und testet gleichzeitig die riskanteste Annahme, dass der Port unter Proton erreichbar ist. Er baut B1 und B2 mit auf.

Für den zweiten Prototyp: **#1 Session-Logger** oder **#3 Alarme**, je nachdem, ob dir Auswertung oder Komfort im Spiel wichtiger ist.
