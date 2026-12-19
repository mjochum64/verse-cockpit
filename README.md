# sc-api-explorer

Inoffizielle Werkzeuge für die lokale **Star Citizen Telemetry API** (SDK 5.0.4, Schema `sc.game.telemetry.v1`).
Nicht von Cloud Imperium Games / RSI. Nur für den eigenen, nicht-kommerziellen Gebrauch (Star Citizen Developer Terms).

- **Cockpit-Panel:** Webseite für MacBook oder Handy im Heimnetz mit Live-Status (Schiff, Quantum, Warnpanel, Pilot, Kontrakt) und Buttons/Tasten für Spielaktionen
- **Session-Logger:** protokolliert Kontostand, verfolgte Kontrakte (mit geschätztem Ertrag), Orte, Quantum-Sprünge, Tode und CrimeStat
- **Performance-Logger:** zeichnet FPS, Frametimes, Ping und Server-FPS auf und vergleicht Läufe per Label (z. B. Proton-Versionen)
- Hilfswerkzeuge: `check`, `actions`, `trigger`, `record` sowie ein **Mock-Server** zum Testen ohne Spiel

Doku: [docs/api-overview.md](docs/api-overview.md) · [docs/use-cases.md](docs/use-cases.md)

## Einrichtung

```bash
cd ~/projekte/sc-api-explorer
python3 -m venv .venv
.venv/bin/pip install grpcio-tools -e .
scripts/gen_proto.sh
cp .env.example .env      # dann SC_TELEMETRY_PASSPHRASE in .env eintragen
```

Im Spiel unter **Options → Comms, FOIP, VR & Head Tracking**:
- **Game Telemetry** = Yes
- **Game Telemetry Actions** = Yes (für Panel-Buttons)
- **Game Telemetry Debug Info** = Yes (für den Performance-Logger)
- **Game Telemetry Passphrase** anklicken → in `.env` eintragen
- **Local Services Access** auf *Local Only* lassen (das Panel läuft auf demselben PC)

Danach in den Pilotensitz und prüfen:

```bash
.venv/bin/sc-explorer check
```

## Cockpit-Panel

```bash
.venv/bin/sc-explorer panel
```

Der Befehl gibt die Adresse aus, z. B. `http://192.168.123.21:8080/`.

**Gerät koppeln (einmal pro Gerät bzw. Browser):** Die Adresse öffnen und auf **PIN anfordern** klicken. Die 6-stellige PIN
erscheint im Terminal des Panels; auf dem Gerät eingeben. Die PIN gilt 5 Minuten, nur für das anfordernde Gerät und verfällt
nach 5 Fehlversuchen. Danach merkt sich der Browser die Freigabe ein Jahr lang per Cookie.
Alternativ koppelt die einmalig ausgegebene URL `…/?token=…` direkt.

Hinweis: Eine mit Safari „Zum Dock hinzufügen“ erstellte Web-App hat eigene Cookies und muss einmal separat gekoppelt werden.

**Alle Geräte abmelden:** `rm ~/.local/state/sc-explorer/panel-token` und das Panel neu starten (neues Token → alle Cookies ungültig).

**Firewall (einmalig, braucht sudo):** Port 8080 nur für das Heimnetz freigeben (Zone `public`, Interface `enp74s0`):

```bash
sudo firewall-cmd --permanent --zone=public \
  --add-rich-rule='rule family="ipv4" source address="192.168.123.0/24" port port="8080" protocol="tcp" accept'
sudo firewall-cmd --reload
```

**Favoriten und Tasten** stehen in `config/panel.toml`. Die echten Aktionsnamen liefert nur das laufende Spiel:
`sc-explorer actions` ausgeben lassen bzw. im Panel unter „Alle Aktionen“ nachsehen und dann eintragen.
Die mitgelieferten Favoriten sind gegen die Aktionsliste von SC Alpha 5.0.0 geprüft. Selbstzerstörung,
Schleudersitz, Notausstieg und „Energie aus“ fragen vor dem Auslösen nach.
Tasten wirken nur, solange das Panel-Fenster auf dem Mac den Fokus hat.
Beschriftungen können zweisprachig sein: `label = { de = "Fahrwerk", en = "Landing gear" }`; ein einfacher Text gilt für beide Sprachen.

**Sprache:** Die Oberfläche gibt es auf Deutsch und Englisch. Ohne eigene Wahl gilt die Browsersprache (Deutsch bei `de*`, sonst
Englisch); der Umschalter **DE | EN** oben rechts überschreibt das und wird im Browser gespeichert. Namen aus dem Spiel (Orte,
Kontrakte, Schiffe) erscheinen so, wie das Spiel sie liefert. Weitere Sprachen: Block in
`src/sc_explorer/panel/static/i18n.js` kopieren und in `LANGS` eintragen.

Sicherheit: Die Verbindung Browser → Panel ist unverschlüsseltes HTTP; der Cookie wäre im Netz mitlesbar. Nur im eigenen
Heimnetz verwenden. Die Spiel-Passphrase verlässt den PC nie.

## Session-Logger

Läuft im Panel mit (oder ohne Panel mit `sc-explorer session record`):

```bash
.venv/bin/sc-explorer panel --log
.venv/bin/sc-explorer session list              # alle Sitzungen: Dauer, Bilanz, aUEC/h, Kontrakte, Tode
.venv/bin/sc-explorer session report [ID]       # Auswertung (Default: letzte Sitzung)
.venv/bin/sc-explorer session contracts         # Kontrakte über alle Sitzungen nach Titel/Auftraggeber
.venv/bin/sc-explorer session timeline [ID]     # Zeitleiste
```

**Im Browser:** Im Panel oben rechts auf **Statistik →** klicken (`/stats`). Die Seite zeigt Kennzahlen,
den Kontostand-Verlauf, aUEC/h je Sitzung, die Zeit nach Ort, Kontraktarten und eine Zeitleiste. Die laufende Sitzung
aktualisiert sich alle 30 s. Die Seite funktioniert auch ohne `--log`; sie zeigt dann die bisher aufgezeichneten Sitzungen.

Die Daten liegen in `data/sessions.sqlite`. Gespeichert wird nur bei Änderungen, der Spielername nie. Eine Sitzung
entspricht einem Lauf von Panel bzw. Logger.

Grenzen, weil die API nur den *verfolgten* Kontrakt zeigt und weder Abschluss noch Belohnung meldet:
- Nicht verfolgte Kontrakte erscheinen nicht.
- **Ergebnis** „vermutlich abgeschlossen“ heißt: Alle Ziele waren erledigt, oder der Kontostand stieg kurz nach dem
  Ende. Sonst lautet es „beendet, unklar“ (abgebrochen, abgelaufen oder nur nicht mehr verfolgt).
- **Ertrag** = Kontostand-Anstiege von 10 s vor bis 60 s nach dem Kontraktende. Ein Verkauf in diesem Fenster wird
  mitgezählt. Wechselst du direkt auf einen anderen Kontrakt, zählt eine Einnahme kurz danach zum vorherigen.

## Performance-Logger

```bash
.venv/bin/sc-explorer perf record --label "proton-9.0 standard"            # Strg+C beendet
.venv/bin/sc-explorer perf record --label "proton-ge-10 dxvk-async" --minutes 20 --note "Area18"
.venv/bin/sc-explorer perf sessions
.venv/bin/sc-explorer perf report                      # Vergleich pro Label
.venv/bin/sc-explorer perf report --by-location        # zusätzlich pro Ort
```

Die Daten liegen in `data/perf.sqlite`. Jedes Sample ist ein ~1-s-Mittelwert des Spiels; P1/P5 sind Perzentile dieser
Sekundenmittel, keine echten „1 % lows“. Für faire Vergleiche am selben Ort und in ähnlicher Situation messen.

## Testen ohne Spiel

```bash
SC_TELEMETRY_PASSPHRASE=test SC_TELEMETRY_ADDR=127.0.0.1:29420 .venv/bin/sc-explorer mock &
SC_TELEMETRY_PASSPHRASE=test SC_TELEMETRY_ADDR=127.0.0.1:29420 .venv/bin/sc-explorer panel
```

`sc-explorer record datei.jsonl` schneidet echte Frames mit; `sc-explorer mock --replay datei.jsonl` spielt sie ab.
Mitschnitte enthalten Spielername, Ort und UEC und bleiben lokal (`data/` ist in `.gitignore`).

## Lizenzgrenzen (Kurzfassung)

Aktionen werden nur auf Klick bzw. Tastendruck des Spielers gesendet; Telemetrie aktualisiert nur die Anzeige und löst
nie selbst eine Aktion aus. Keine Weitergabe von Telemetrie an Dritte. Details: `docs/api-overview.md`.
