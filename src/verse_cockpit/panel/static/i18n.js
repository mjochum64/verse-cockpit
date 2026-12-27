// Übersetzungen der Panel-Oberfläche (Deutsch / Englisch).
// Sprache: gespeicherte Wahl (localStorage "sc_lang"), sonst Browsersprache (de* → Deutsch, sonst Englisch).
// Neue Texte: Schlüssel in BEIDEN Sprachen ergänzen; fehlt einer, wird Englisch und dann der Schlüssel angezeigt.
"use strict";

const I18N = {
  de: {
    // allgemein
    "lang.switch": "Sprache",
    "yes": "ja", "no": "nein",
    "footer.unofficial": "Inoffizielles Tool, nicht von Cloud Imperium Games / RSI.",
    "nav.stats": "Statistik →", "nav.cockpit": "← Cockpit",

    // Cockpit: Kopfzeile & Verbindung
    "cockpit.title": "Verse Cockpit",
    "chip.panel": "Panel: {s}", "chip.game": "Spiel: {s}",
    "panel.connected": "verbunden", "panel.disconnected": "getrennt",
    "conn.connecting": "verbinde …", "conn.connected": "verbunden", "conn.disconnected": "getrennt",
    "conn.auth_error": "Passphrase abgelehnt", "conn.starting": "startet", "conn.setup": "Einrichtung nötig",
    "rpc.UNAVAILABLE": "Spiel nicht erreichbar (läuft es? Game Telemetry = Yes?) oder noch keine Passphrase",
    "rpc.UNAUTHENTICATED": "Passphrase falsch – neue Passphrase aus den Spieloptionen eintragen: Browser am Spiel-PC, Adresse /setup",
    "rpc.NO_PASSPHRASE": "Passphrase fehlt – Einrichtung im Browser am Spiel-PC (Adresse /setup)",
    "rpc.RESOURCE_EXHAUSTED": "zu viele falsche Passphrasen – das Spiel sperrt kurz",
    "rpc.STREAM_ENDED": "Stream vom Spiel beendet",
    "state.menu": " · Menü", "perf.debug_off": "Debug-Info aus",

    // Cockpit: Karten
    "card.ship": "Schiff", "card.quantum": "Quantum", "card.ann": "Warnpanel", "card.pilot": "Pilot",
    "card.contract": "Kontrakt", "card.favs": "Favoriten", "card.all": "Alle Aktionen", "card.log": "Protokoll",
    "favs.hint": "Tasten wirken, solange dieses Fenster den Fokus hat",
    "btn.reload": "Neu laden", "filter.placeholder": "Filtern …",
    "empty.vehicle": "Kein Fahrzeug", "empty.actor": "Keine Spielfigur", "empty.contract": "Kein verfolgter Kontrakt",
    "favs.wait": "Warte auf Aktionsliste …", "favs.none": "Keine Favoriten – in config/panel.toml eintragen.",
    "actions.none": "Noch keine Aktionsliste (Spiel verbunden? „Game Telemetry Actions“ = Yes?)",
    "actions.nomatch": "Keine Treffer", "actions.nocat": "ohne Kategorie", "actions.holdable": "haltbar",
    "fav.unavailable": "nicht verfügbar", "fav.unavailable_title": " – nicht in der Aktionsliste des Spiels",
    "footer.cockpit": "Aktionen werden nur auf deinen Klick bzw. Tastendruck gesendet.",

    // Status unter Favoriten
    "st.deployed": "ausgefahren", "st.retracted": "eingefahren", "st.deploying": "fährt aus …", "st.retracting": "fährt ein …",
    "st.on": "an", "st.off": "aus", "st.open": "offen", "st.closed": "zu", "st.locked": "verriegelt", "st.unlocked": "entriegelt",
    "st.spooling_suffix": " (spoolt)", "st.spooling": "spoolt …", "st.active": "aktiv", "st.inactive": "inaktiv",
    "st.na": "n. v.", "st.current": "aktuell: {m}", "st.ready": "bereit", "st.standby": "Standby",

    // Ergebnisse von Aktionen
    "res.ok": "ausgelöst", "res.rate_limited": "zu schnell", "res.map_inactive": "hier nicht verfügbar",
    "res.filtered": "vom Spiel blockiert", "res.unknown_action": "unbekannt / nicht erlaubt",
    "res.hold_not_allowed": "Halten nicht erlaubt", "res.failed": "fehlgeschlagen", "res.unspecified": "unbekannt", "res.error": "Fehler",
    "confirm.question": "Wirklich auslösen: {what} ({action})?",
    "confirm.v_self_destruct": "Selbstzerstörung", "confirm.v_eject": "Schleudersitz",
    "confirm.v_emergency_exit": "Notausstieg", "confirm.v_power_set_off": "gesamte Energie AUS",
    "log.not_in_list": "{action}: nicht in der Aktionsliste des Spiels", "log.cancelled": "{action}: abgebrochen",
    "log.game": "Spiel: {state} {detail}",
    "log.hold": "{action}: zum Auslösen {s} s halten und dann loslassen", "log.hold_expired": "{action}: zu lange gehalten, abgebrochen",
    "log.hold_changed": "{action}: Zustand hat sich beim Halten geändert, nichts gesendet",
    "log.power_uncertain": "{action}: Energiezustand unklar (Warnlicht PWR aus, Kraftwerk meldet an), nichts gesendet",
    "hold.label": "{s} s halten",
    "log.confirmed": "{label}: bestätigt, jetzt {state}", "log.no_change": "{label}: keine Änderung gemeldet",

    // Schiff / Quantum / Pilot / Kontrakt
    "v.speed": "Geschwindigkeit", "v.heading": "Kurs", "v.altitude": "Höhe / Radar", "v.vsi": "Steigrate",
    "v.g": "G (Spitze)", "v.master_mode": "Master-Mode", "v.gear": "Fahrwerk", "v.landed": "Gelandet",
    "v.faces": "Schilde V/H/L/R", "v.hydrogen": "Wasserstoff", "v.quantum_fuel": "Quantum-Treibstoff", "v.hull": "Hülle",
    "v.shields": "Schilde", "v.boost": "Boost", "v.critical": " · KRITISCH",
    "q.none": "Kein Quantum-Antrieb", "q.state": "Zustand", "q.dest": "Ziel", "q.eta": "Ankunft in", "q.dist": "Restdistanz",
    "q.spool": "Spool", "q.calib": "Kalibrierung",
    "a.location": "Ort", "a.jurisdiction": "Jurisdiktion", "a.crimestat": "CrimeStat", "a.balance": "Guthaben",
    "a.pulse": "Puls", "a.ext": "Außentemp. / Atemluft", "a.health": "Gesundheit", "a.oxygen": "Sauerstoff",
    "a.hunger": "Hunger", "a.thirst": "Durst",
    "c.pending": "Details folgen mit der nächsten Revision …", "c.title": "Titel", "c.giver": "Auftraggeber",
    "c.objective": "Ziel", "c.progress": "Fortschritt", "c.expires": "Läuft ab in", "c.nolimit": "kein Limit",

    // Kopplung
    "pair.title": "Gerät koppeln",
    "setup.title": "Einrichtung", "setup.intro": "Damit Verse Cockpit mit dem Spiel sprechen kann, braucht es die Telemetrie-Passphrase des Spiels.",
    "setup.step1": "Im Spiel: Options › Comms, FOIP, VR & Head Tracking, ganz nach unten scrollen.",
    "setup.step2": "Game Telemetry, Game Telemetry Actions und Game Telemetry Debug Info auf Yes stellen.",
    "setup.step3": "Auf Game Telemetry Passphrase klicken, das kopiert sie. Hier einfügen. Das ist nicht dein RSI-Passwort.",
    "setup.label": "Passphrase", "setup.save": "Speichern und verbinden",
    "setup.saved": "Gespeichert in {f}. Verbinde mit dem Spiel …",
    "setup.connected": "Verbunden. Das Panel öffnet sich …", "setup.rejected": "Das Spiel lehnt die Passphrase ab. Bitte im Spiel erneut kopieren und einfügen.",
    "setup.waiting": "Noch keine Verbindung: Läuft das Spiel, und ist Game Telemetry auf Yes?",
    "setup.invalid": "Bitte die Passphrase einfügen.", "setup.failed": "Speichern fehlgeschlagen: {e}",
    "setup.env": "Hinweis: Eine Passphrase aus Umgebungsvariable oder .env-Datei hat beim nächsten Start Vorrang vor dieser Einstellung.",
    "setup.devices": "Tablet oder Handy: im selben WLAN eine dieser Adressen öffnen und „PIN anfordern“ tippen. Die PIN erscheint im Programmfenster.",
    "setup.to_panel": "Zum Panel",
    "pair.intro": "Dieses Gerät ist noch nicht für das Cockpit-Panel freigegeben. Fordere eine PIN an – sie erscheint im Terminal auf dem Spiele-PC, in dem „verse-cockpit panel“ läuft.",
    "pair.request": "PIN anfordern", "pair.request_again": "Neue PIN anfordern",
    "pair.enter": "PIN aus dem Terminal eingeben (gültig 5 Minuten):", "pair.confirm": "Koppeln",
    "pair.requested": "Die PIN wurde im Terminal auf dem PC angezeigt.", "pair.failed": "Anfrage fehlgeschlagen: {e}",
    "pair.six_digits": "Die PIN hat 6 Ziffern.", "pair.paired": "Gekoppelt – Panel wird geladen …",
    "pair.too_fast": "Zu schnell – kurz warten und erneut versuchen.", "pair.no_pin": "Keine gültige PIN – bitte neue PIN anfordern.",
    "pair.other_device": "Diese PIN wurde von einem anderen Gerät angefordert.",
    "pair.pin_wrong": "PIN falsch ({n} Versuche übrig).", "pair.too_many": "Zu viele Fehlversuche – bitte neue PIN anfordern.",

    // Statistik
    "stats.title": "Statistik", "stats.session": "Sitzung",
    "stats.logging_on": "Logging aktiv", "stats.logging_off": "Logging aus (panel --log)",
    "kpi.balance": "Bilanz", "kpi.per_hour": "aUEC pro Stunde", "kpi.per_hour_d": "über {d}",
    "kpi.contracts": "Kontrakte", "kpi.contracts_d": "abgeschlossen · Ertrag {r}",
    "kpi.other": "Sonstiges", "kpi.other_d": "Einnahmen {i} · Ausgaben {o}",
    "kpi.qt": "Quantum-Sprünge", "kpi.deaths": "Tode", "kpi.deaths_d": "Downs {n}",
    "ch.balance": "Kontostand-Verlauf", "ch.balance_sub": "aUEC über die Sitzung; Punkte = einem Kontrakt zugeordnete Auszahlung (geschätzt)",
    "ch.balance_line": "Kontostand", "ch.balance_payout": "Kontrakt-Auszahlung", "ch.balance_empty": "Noch keine Kontostand-Daten in dieser Sitzung.",
    "ch.balance_at": "{d} aUEC um {t}", "ch.contract_tag": " · Kontrakt",
    "ch.sessions": "aUEC pro Stunde je Sitzung", "ch.sessions_sub": "Bilanz der Sitzung ÷ Dauer · gewählte Sitzung hervorgehoben",
    "ch.sessions_empty": "Noch keine Sitzung mit mindestens 1 Minute Dauer.", "ch.too_short": "zu kurz",
    "ch.session_n": "Sitzung #{id} · {date}", "ch.session_detail": "Bilanz {d} · {dur}",
    "ch.locations": "Zeit nach Ort", "ch.locations_sub": "gewählte Sitzung, Minuten", "ch.locations_empty": "Noch keine Ortsdaten.",
    "ch.contracts": "Kontraktarten – alle Sitzungen", "ch.contracts_sub": "geschätzter Ertrag pro Stunde Kontraktdauer (erst ab 1 Minute Gesamtdauer)",
    "ch.contracts_empty": "Noch keine Kontrakte mit Ertrag und mindestens 1 Minute Dauer.",
    "ch.contracts_tip": "{n}× · Ø {dur} · Ø {r} aUEC",
    "t.contracts_session": "Kontrakte dieser Sitzung", "t.timeline": "Zeitleiste dieser Sitzung", "t.empty": "Keine Einträge.",
    "th.title": "Titel", "th.giver": "Auftraggeber", "th.count": "Anzahl", "th.done": "abgeschl.", "th.avg_dur": "Ø Dauer",
    "th.reward_total": "Ertrag gesamt", "th.avg_reward": "Ø Ertrag", "th.per_hour": "pro Stunde", "th.start": "Start",
    "th.objectives": "Ziele", "th.duration": "Dauer", "th.outcome": "Ergebnis", "th.reward": "Ertrag",
    "outcome.done": "vermutlich abgeschlossen", "outcome.unclear": "beendet, unklar", "outcome.open": "offen bei Sitzungsende", "outcome.running": "läuft",
    "outcome.completed": "abgeschlossen", "outcome.abandoned": "abgebrochen", "outcome.failed": "fehlgeschlagen", "outcome.withdrawn": "zurückgezogen",
    "tl.location": "Ort: {loc}", "tl.armistice": " (Armistice)", "tl.balance": "{d} aUEC → {uec}", "tl.balance_contract": " (Kontrakt)",
    "tl.contract_start": "Kontrakt verfolgt: {title}", "tl.contract_end": "Kontrakt beendet – {outcome}: {title}",
    "tl.objective": "Ziel {c}/{n}: {text}", "tl.quantum": "Quantum → {dest}", "tl.event": "Ereignis: {ev}",
    "tl.crime": "CrimeStat {old} → {new}",
    "ev.ACTOR_SPAWN": "Spawn", "ev.ACTOR_DEAD": "Tod", "ev.ACTOR_ENTER_SEAT": "Sitz betreten", "ev.ACTOR_LEAVE_SEAT": "Sitz verlassen",
    "ev.ACTOR_RESPAWN": "Respawn", "ev.ACTOR_DOWNED": "außer Gefecht",
    "stats.no_data_logging": "Noch keine Sitzung aufgezeichnet – sobald du im Spiel bist, erscheint sie hier.",
    "stats.no_data": "Noch keine Daten. Panel mit „verse-cockpit panel --log“ starten, um Sitzungen aufzuzeichnen.",
    "stats.load_error": "Fehler beim Laden: {e}",
    "stats.footer": "Die API meldet weder Abschluss noch Belohnung von Kontrakten. Mit gefundenem Game.log sind alle angenommenen Aufträge und ihr Ergebnis erfasst, sonst nur verfolgte Kontrakte mit geschätztem Ergebnis („vermutlich“). Der Ertrag ist immer eine Zuordnung von Kontostandsänderungen.",
    "unit.million": "Mio",

    // Tabs
    "tab.overview": "Übersicht", "tab.flight": "Flug", "tab.systems": "Systeme",
    "tab.onfoot": "Zu Fuß", "tab.fullscreen": "Vollbild",
    "tab.trade": "Handel", "tr.title": "Handelsrouten", "tr.loading": "Lade Preise …",
    "tr.scu": "Frachtraum (SCU)", "tr.near": "Kaufort in der Nähe zuerst", "tr.all": "alle Systeme",
    "tr.capital": "Kapital {v} aUEC", "tr.hold": "{v} SCU", "tr.system": "System: {s}", "tr.all_systems": "alle",
    "tr.missing.capital": "Kontostand unbekannt: Spiel verbinden.",
    "tr.missing.scu": "Frachtraum unbekannt: im Schiff sitzen oder oben SCU eintragen.",
    "tr.none": "Keine lohnende Route gefunden. „alle Systeme“ oder mehr Frachtraum probieren.",
    "tr.error": "Preise nicht ladbar: {e}",
    "tr.c.commodity": "Ware", "tr.c.buy": "Kaufen", "tr.c.sell": "Verkaufen", "tr.c.invest": "Einsatz", "tr.c.profit": "Gewinn", "tr.c.age": "Preise",
    "tr.near.4": "hier", "tr.near.3": "gleicher Mond", "tr.near.2": "gleicher Planet", "tr.near.1": "gleiches System", "tr.near.0": "anderes System",
    "tr.age_h": "{n} h", "tr.age_d": "{n} T",
    "tr.foot": "Preise: {s}, von Spielern gemeldet, geladen vor {m} min. ? = Bestand unbekannt, * = Nachfrage unbekannt. Ohne Gewähr: vor dem Kauf im Spiel prüfen. Was schon im Frachtraum liegt, ist nicht berücksichtigt.",
    "tr.stale": "UEX gerade nicht erreichbar, ältere Daten.", "tr.no_game": "Spiel nicht verbunden.",
    "alarm.btn": "Alarme", "alarm.mode.off": "aus", "alarm.mode.sound": "Ton", "alarm.mode.voice": "Sprache",
    "alarm.hint": "Antippen wechselt: aus → Ton → Ton und Sprachausgabe. Die Einstellung gilt für dieses Gerät.",
    "alarm.test": "Alarme mit Sprachausgabe aktiv", "alarm.no_voice": "Sprachausgabe ist in diesem Browser nicht verfügbar",
    "alarm.hunger": "Hunger: Nahrung bei {v} %", "alarm.thirst": "Durst: Flüssigkeit bei {v} %",
    "alarm.quantum_arrival": "Quantum-Ankunft in {s} Sekunden", "alarm.crimestat": "CrimeStat gestiegen auf {n}",
    "alarm.armistice_leave": "Armistice-Zone verlassen", "alarm.shields": "Schilde bei {v} %",
    "alarm.hydrogen": "Wasserstoff bei {v} %", "alarm.quantum_fuel": "Quantum-Treibstoff bei {v} %",
    "alarm.missile": "Raketenwarnung!", "alarm.contract_expiry": "Kontrakt läuft in {m} Minuten ab: {title}",
    "tab.controls": "Steuerung", "tab.nofavs": "Keine Favoriten mit tab = \"{tab}\" in config/panel.toml.",
    "fl.controls": "Flugsteuerung", "fl.goal": "Ziel: {g}",
    "of.emotes": "Emotes", "of.noemotes": "Das Spiel bietet keine Emotes an (Telemetrie-Aktionen aus?).",
    "sy.power": "Energie", "sy.power_plant": "Kraftwerk", "sy.weapons": "Waffen", "sy.engines": "Triebwerke", "sy.faces": "Vorn/Hinten/Links/Rechts",
    "fl.altitude": "Höhe", "fl.radar": "Radarhöhe", "fl.g": "G (Spitze)", "fl.decoupled": "Coupled",
  },
  en: {
    "lang.switch": "Language",
    "yes": "yes", "no": "no",
    "footer.unofficial": "Unofficial tool, not affiliated with Cloud Imperium Games / RSI.",
    "nav.stats": "Statistics →", "nav.cockpit": "← Cockpit",

    "cockpit.title": "Verse Cockpit",
    "chip.panel": "Panel: {s}", "chip.game": "Game: {s}",
    "panel.connected": "connected", "panel.disconnected": "disconnected",
    "conn.connecting": "connecting …", "conn.connected": "connected", "conn.disconnected": "disconnected",
    "conn.auth_error": "passphrase rejected", "conn.starting": "starting", "conn.setup": "setup needed",
    "rpc.UNAVAILABLE": "Game not reachable (is it running? Game Telemetry = Yes?) or no passphrase yet",
    "rpc.UNAUTHENTICATED": "Passphrase wrong – enter the new passphrase from the game options: browser on the game PC, address /setup",
    "rpc.NO_PASSPHRASE": "Passphrase missing – set it up in the browser on the game PC (address /setup)",
    "rpc.RESOURCE_EXHAUSTED": "too many wrong passphrases – the game blocks briefly",
    "rpc.STREAM_ENDED": "stream ended by the game",
    "state.menu": " · menu", "perf.debug_off": "debug info off",

    "card.ship": "Ship", "card.quantum": "Quantum", "card.ann": "Warning panel", "card.pilot": "Pilot",
    "card.contract": "Contract", "card.favs": "Favorites", "card.all": "All actions", "card.log": "Log",
    "favs.hint": "Keys work while this window has focus",
    "btn.reload": "Reload", "filter.placeholder": "Filter …",
    "empty.vehicle": "No vehicle", "empty.actor": "No player character", "empty.contract": "No tracked contract",
    "favs.wait": "Waiting for action list …", "favs.none": "No favorites – add them in config/panel.toml.",
    "actions.none": "No action list yet (game connected? “Game Telemetry Actions” = Yes?)",
    "actions.nomatch": "No matches", "actions.nocat": "uncategorized", "actions.holdable": "holdable",
    "fav.unavailable": "not available", "fav.unavailable_title": " – not in the game's action list",
    "footer.cockpit": "Actions are sent only when you click or press a key.",

    "st.deployed": "deployed", "st.retracted": "retracted", "st.deploying": "deploying …", "st.retracting": "retracting …",
    "st.on": "on", "st.off": "off", "st.open": "open", "st.closed": "closed", "st.locked": "locked", "st.unlocked": "unlocked",
    "st.spooling_suffix": " (spooling)", "st.spooling": "spooling …", "st.active": "active", "st.inactive": "inactive",
    "st.na": "n/a", "st.current": "current: {m}", "st.ready": "ready", "st.standby": "standby",

    "res.ok": "triggered", "res.rate_limited": "too fast", "res.map_inactive": "not available here",
    "res.filtered": "blocked by the game", "res.unknown_action": "unknown / not allowed",
    "res.hold_not_allowed": "hold not allowed", "res.failed": "failed", "res.unspecified": "unknown", "res.error": "error",
    "confirm.question": "Really trigger: {what} ({action})?",
    "confirm.v_self_destruct": "Self-destruct", "confirm.v_eject": "Eject",
    "confirm.v_emergency_exit": "Emergency exit", "confirm.v_power_set_off": "all power OFF",
    "log.not_in_list": "{action}: not in the game's action list", "log.cancelled": "{action}: cancelled",
    "log.game": "Game: {state} {detail}",
    "log.hold": "{action}: hold for {s} s, then release", "log.hold_expired": "{action}: held too long, cancelled",
    "log.hold_changed": "{action}: state changed while holding, nothing sent",
    "log.power_uncertain": "{action}: power state unclear (PWR light off, power plant reports on), nothing sent",
    "hold.label": "hold {s} s",
    "log.confirmed": "{label}: confirmed, now {state}", "log.no_change": "{label}: no change reported",

    "v.speed": "Speed", "v.heading": "Heading", "v.altitude": "Altitude / radar", "v.vsi": "Vertical speed",
    "v.g": "G (peak)", "v.master_mode": "Master mode", "v.gear": "Landing gear", "v.landed": "Landed",
    "v.faces": "Shields F/B/L/R", "v.hydrogen": "Hydrogen", "v.quantum_fuel": "Quantum fuel", "v.hull": "Hull",
    "v.shields": "Shields", "v.boost": "Boost", "v.critical": " · CRITICAL",
    "q.none": "No quantum drive", "q.state": "State", "q.dest": "Destination", "q.eta": "Arrival in", "q.dist": "Distance left",
    "q.spool": "Spool", "q.calib": "Calibration",
    "a.location": "Location", "a.jurisdiction": "Jurisdiction", "a.crimestat": "CrimeStat", "a.balance": "Balance",
    "a.pulse": "Heart rate", "a.ext": "Outside temp. / breathable", "a.health": "Health", "a.oxygen": "Oxygen",
    "a.hunger": "Hunger", "a.thirst": "Thirst",
    "c.pending": "Details follow with the next revision …", "c.title": "Title", "c.giver": "Contractor",
    "c.objective": "Objective", "c.progress": "Progress", "c.expires": "Expires in", "c.nolimit": "no limit",

    "pair.title": "Pair device",
    "setup.title": "Setup", "setup.intro": "To talk to the game, Verse Cockpit needs the game's telemetry passphrase.",
    "setup.step1": "In the game: Options › Comms, FOIP, VR & Head Tracking, scroll to the bottom.",
    "setup.step2": "Set Game Telemetry, Game Telemetry Actions and Game Telemetry Debug Info to Yes.",
    "setup.step3": "Click Game Telemetry Passphrase; that copies it. Paste it here. It is not your RSI password.",
    "setup.label": "Passphrase", "setup.save": "Save and connect",
    "setup.saved": "Saved in {f}. Connecting to the game …",
    "setup.connected": "Connected. Opening the panel …", "setup.rejected": "The game rejects the passphrase. Copy it again in the game and paste it here.",
    "setup.waiting": "No connection yet: is the game running, and is Game Telemetry set to Yes?",
    "setup.invalid": "Please paste the passphrase.", "setup.failed": "Saving failed: {e}",
    "setup.env": "Note: a passphrase from an environment variable or the .env file takes precedence over this setting at the next start.",
    "setup.devices": "Tablet or phone: on the same Wi-Fi, open one of these addresses and tap “Request PIN”. The PIN appears in the program window.",
    "setup.to_panel": "To the panel",
    "pair.intro": "This device is not yet allowed to use the cockpit panel. Request a PIN – it appears in the terminal on the gaming PC where “verse-cockpit panel” is running.",
    "pair.request": "Request PIN", "pair.request_again": "Request new PIN",
    "pair.enter": "Enter the PIN from the terminal (valid for 5 minutes):", "pair.confirm": "Pair",
    "pair.requested": "The PIN is shown in the terminal on the PC.", "pair.failed": "Request failed: {e}",
    "pair.six_digits": "The PIN has 6 digits.", "pair.paired": "Paired – loading panel …",
    "pair.too_fast": "Too fast – wait a moment and try again.", "pair.no_pin": "No valid PIN – please request a new PIN.",
    "pair.other_device": "This PIN was requested by another device.",
    "pair.pin_wrong": "Wrong PIN ({n} attempts left).", "pair.too_many": "Too many failed attempts – please request a new PIN.",

    "stats.title": "Statistics", "stats.session": "Session",
    "stats.logging_on": "logging on", "stats.logging_off": "logging off (panel --log)",
    "kpi.balance": "Net", "kpi.per_hour": "aUEC per hour", "kpi.per_hour_d": "over {d}",
    "kpi.contracts": "Contracts", "kpi.contracts_d": "completed · earned {r}",
    "kpi.other": "Other", "kpi.other_d": "income {i} · expenses {o}",
    "kpi.qt": "Quantum jumps", "kpi.deaths": "Deaths", "kpi.deaths_d": "downs {n}",
    "ch.balance": "Balance over time", "ch.balance_sub": "aUEC over the session; dots = payout attributed to a contract (estimated)",
    "ch.balance_line": "Balance", "ch.balance_payout": "Contract payout", "ch.balance_empty": "No balance data in this session yet.",
    "ch.balance_at": "{d} aUEC at {t}", "ch.contract_tag": " · contract",
    "ch.sessions": "aUEC per hour by session", "ch.sessions_sub": "session net ÷ duration · selected session highlighted",
    "ch.sessions_empty": "No session of at least 1 minute yet.", "ch.too_short": "too short",
    "ch.session_n": "Session #{id} · {date}", "ch.session_detail": "net {d} · {dur}",
    "ch.locations": "Time by location", "ch.locations_sub": "selected session, minutes", "ch.locations_empty": "No location data yet.",
    "ch.contracts": "Contract types – all sessions", "ch.contracts_sub": "estimated earnings per hour of contract time (from 1 minute total)",
    "ch.contracts_empty": "No contracts with earnings and at least 1 minute yet.",
    "ch.contracts_tip": "{n}× · avg {dur} · avg {r} aUEC",
    "t.contracts_session": "Contracts in this session", "t.timeline": "Timeline of this session", "t.empty": "No entries.",
    "th.title": "Title", "th.giver": "Contractor", "th.count": "Count", "th.done": "done", "th.avg_dur": "avg duration",
    "th.reward_total": "total earned", "th.avg_reward": "avg earned", "th.per_hour": "per hour", "th.start": "Start",
    "th.objectives": "Objectives", "th.duration": "Duration", "th.outcome": "Outcome", "th.reward": "Earned",
    "outcome.done": "probably completed", "outcome.unclear": "ended, unclear", "outcome.open": "open at session end", "outcome.running": "running",
    "outcome.completed": "completed", "outcome.abandoned": "abandoned", "outcome.failed": "failed", "outcome.withdrawn": "withdrawn",
    "tl.location": "Location: {loc}", "tl.armistice": " (armistice)", "tl.balance": "{d} aUEC → {uec}", "tl.balance_contract": " (contract)",
    "tl.contract_start": "Contract tracked: {title}", "tl.contract_end": "Contract ended – {outcome}: {title}",
    "tl.objective": "Objective {c}/{n}: {text}", "tl.quantum": "Quantum → {dest}", "tl.event": "Event: {ev}",
    "tl.crime": "CrimeStat {old} → {new}",
    "ev.ACTOR_SPAWN": "spawn", "ev.ACTOR_DEAD": "death", "ev.ACTOR_ENTER_SEAT": "entered seat", "ev.ACTOR_LEAVE_SEAT": "left seat",
    "ev.ACTOR_RESPAWN": "respawn", "ev.ACTOR_DOWNED": "downed",
    "stats.no_data_logging": "No session recorded yet – it appears here once you are in the game.",
    "stats.no_data": "No data yet. Start the panel with “verse-cockpit panel --log” to record sessions.",
    "stats.load_error": "Loading failed: {e}",
    "stats.footer": "The API reports neither completion nor reward of contracts. With Game.log found, every accepted contract and its outcome is recorded; otherwise only tracked contracts with an estimated outcome (\"probably\"). Earnings are always attributed from balance changes.",
    "unit.million": "M",

    "tab.overview": "Overview", "tab.flight": "Flight", "tab.systems": "Systems",
    "tab.onfoot": "On foot", "tab.fullscreen": "Fullscreen",
    "tab.trade": "Trade", "tr.title": "Trade routes", "tr.loading": "Loading prices …",
    "tr.scu": "Cargo hold (SCU)", "tr.near": "Nearby buy terminal first", "tr.all": "all systems",
    "tr.capital": "Capital {v} aUEC", "tr.hold": "{v} SCU", "tr.system": "System: {s}", "tr.all_systems": "all",
    "tr.missing.capital": "Balance unknown: connect the game.",
    "tr.missing.scu": "Cargo hold unknown: sit in your ship or enter SCU above.",
    "tr.none": "No profitable route found. Try “all systems” or a larger hold.",
    "tr.error": "Prices could not be loaded: {e}",
    "tr.c.commodity": "Commodity", "tr.c.buy": "Buy", "tr.c.sell": "Sell", "tr.c.invest": "Investment", "tr.c.profit": "Profit", "tr.c.age": "Prices",
    "tr.near.4": "here", "tr.near.3": "same moon", "tr.near.2": "same planet", "tr.near.1": "same system", "tr.near.0": "other system",
    "tr.age_h": "{n} h", "tr.age_d": "{n} d",
    "tr.foot": "Prices: {s}, reported by players, loaded {m} min ago. ? = stock unknown, * = demand unknown. No guarantee: check in the game before buying. Cargo already in your hold is not taken into account.",
    "tr.stale": "UEX not reachable right now, older data.", "tr.no_game": "Game not connected.",
    "alarm.btn": "Alarms", "alarm.mode.off": "off", "alarm.mode.sound": "sound", "alarm.mode.voice": "voice",
    "alarm.hint": "Tap to switch: off → sound → sound and voice. The setting applies to this device.",
    "alarm.test": "Alarms with voice output active", "alarm.no_voice": "Voice output is not available in this browser",
    "alarm.hunger": "Hunger: nutrition at {v} %", "alarm.thirst": "Thirst: hydration at {v} %",
    "alarm.quantum_arrival": "Quantum arrival in {s} seconds", "alarm.crimestat": "CrimeStat increased to {n}",
    "alarm.armistice_leave": "Left the armistice zone", "alarm.shields": "Shields at {v} %",
    "alarm.hydrogen": "Hydrogen at {v} %", "alarm.quantum_fuel": "Quantum fuel at {v} %",
    "alarm.missile": "Missile warning!", "alarm.contract_expiry": "Contract expires in {m} minutes: {title}",
    "tab.controls": "Controls", "tab.nofavs": "No favorites with tab = \"{tab}\" in config/panel.toml.",
    "fl.controls": "Flight controls", "fl.goal": "Objective: {g}",
    "of.emotes": "Emotes", "of.noemotes": "The game offers no emotes (telemetry actions off?).",
    "sy.power": "Power", "sy.power_plant": "Power plant", "sy.weapons": "Weapons", "sy.engines": "Engines", "sy.faces": "Front/Back/Left/Right",
    "fl.altitude": "Altitude", "fl.radar": "Radar altitude", "fl.g": "G (peak)", "fl.decoupled": "Coupled",
  },
};

const LANGS = ["de", "en"];
const LANG = (() => {
  const saved = localStorage.getItem("sc_lang");
  if (LANGS.includes(saved)) return saved;
  return (navigator.language || "").toLowerCase().startsWith("de") ? "de" : "en";
})();
const LOCALE = LANG === "de" ? "de-DE" : "en-GB";

function t(key, params) {
  let s = I18N[LANG][key] ?? I18N.en[key] ?? key;
  if (params) s = s.replace(/\{(\w+)\}/g, (m, k) => (k in params ? params[k] : m));
  return s;
}

// Mehrsprachige Werte aus der Konfiguration: "Text" oder { de: "…", en: "…" }
function pick(value) {
  if (value === null || typeof value !== "object") return value;
  return value[LANG] ?? value.en ?? value.de ?? Object.values(value)[0];
}

// Statische Texte: data-i18n (Text), data-i18n-placeholder, data-i18n-title
function applyI18n(root = document) {
  document.documentElement.lang = LANG;
  root.querySelectorAll("[data-i18n]").forEach((e) => { e.textContent = t(e.dataset.i18n); });
  root.querySelectorAll("[data-i18n-placeholder]").forEach((e) => { e.placeholder = t(e.dataset.i18nPlaceholder); });
  root.querySelectorAll("[data-i18n-title]").forEach((e) => { e.title = t(e.dataset.i18nTitle); });
}

// Umschalter „DE | EN“ in ein Element einfügen; Wechsel lädt die Seite neu
function langSwitch(container) {
  const wrap = document.createElement("span");
  wrap.className = "langswitch"; wrap.title = t("lang.switch");
  LANGS.forEach((l, i) => {
    if (i) wrap.appendChild(document.createTextNode(" | "));
    const b = document.createElement("button");
    b.type = "button"; b.textContent = l.toUpperCase();
    b.setAttribute("aria-pressed", String(l === LANG));
    b.onclick = () => { localStorage.setItem("sc_lang", l); location.reload(); };
    wrap.appendChild(b);
  });
  container.appendChild(wrap);
}
