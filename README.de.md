# Verse Cockpit

[![tests](https://github.com/mjochum64/verse-cockpit/actions/workflows/tests.yml/badge.svg)](https://github.com/mjochum64/verse-cockpit/actions/workflows/tests.yml)

Inoffizielle Werkzeuge für die lokale **Star Citizen Telemetry API** (SDK 5.0.4, Schema `sc.game.telemetry.v1`).

> **Dieses Projekt ist inoffiziell und unabhängig. Es wird weder von Roberts Space Industries noch von Cloud Imperium
> Games unterstützt oder befürwortet.** Star Citizen ist eine Marke von Cloud Imperium Games. Kostenlos und nicht-kommerziell.

[English version](README.md)

<p align="center">
  <img src="docs/images/cockpit-desktop.png" alt="Cockpit-Panel im Browser am Rechner" width="68%">
  <img src="docs/images/cockpit-phone.png" alt="Cockpit-Panel auf dem Handy" width="23%">
</p>
<p align="center">
  <img src="docs/images/stats.png" alt="Statistik-Seite" width="92%">
</p>
<p align="center">
  <img src="docs/images/cockpit-tablet.png" alt="Flug-Tab auf einem Tablet im Querformat" width="92%">
</p>
<p align="center"><sub>Screenshots aus dem eingebauten Mock-Server (englische Oberfläche), keine echte Spielsitzung.</sub></p>

- **Cockpit-Panel:** Webseite für Handy, Tablet oder Zweitrechner im Heimnetz mit Live-Status (Schiff, Quantum, Warnpanel, Pilot, Kontrakt) und Buttons/Tasten für Spielaktionen; Tabs für Flug (mit Quantum), Systeme und Zu Fuß zeigen große Werte neben den passenden Buttons, ausgelegt fürs Tablet; Alarme (Banner, Ton, Sprache) bei Hunger, Durst, Quantum-Ankunft, CrimeStat, Schilden, Treibstoff, Raketen und ablaufenden Kontrakten
- **Session-Logger:** protokolliert Kontostand, Kontrakte (mit echtem Ergebnis aus dem `Game.log` des Spiels und geschätztem Ertrag), Orte, Quantum-Sprünge, Tode und CrimeStat
- **Performance-Logger:** zeichnet FPS, Frametimes, Ping und Server-FPS auf und vergleicht Läufe per Label (z. B. Proton-Versionen)
- **Handelsrouten:** schlägt vor, welche Ware du wo kaufen und wo verkaufen kannst, passend zu Kontostand, Frachtraum und Standort; Preise von [UEX Corp](https://uexcorp.space) (von Spielern gemeldet)
- Hilfswerkzeuge: `check`, `actions`, `trigger`, `record` sowie ein **Mock-Server** zum Testen ohne Spiel

Doku: [docs/api-overview.md](docs/api-overview.md) · [docs/use-cases.md](docs/use-cases.md)

**Stand:** Hobbyprojekt, mit dem echten Spiel unter Linux (Proton) und von einem Tester unter Windows genutzt,
jeweils mit dem Panel auf einem Tablet. macOS als Spielrechner ist ungetestet; die Einrichtung unter Windows steht im [englischen README](README.md#setup). Mit jedem Spielpatch kann sich
das Schema ändern; dann müssen die Dateien in `proto/` aktualisiert werden.

## Schnellstart (fertiges Paket)

Ohne Python. Das Paket für dein System aus dem
[neuesten Release](https://github.com/mjochum64/verse-cockpit/releases/latest) laden:

- **Windows:** `verse-cockpit-<Version>-windows-x64.zip` entpacken und im Ordner `verse-cockpit` die Datei
  `verse-cockpit.exe` doppelklicken. Windows warnt eventuell vor einem unbekannten Herausgeber (das Programm ist nicht
  signiert): **Weitere Informationen** und **Trotzdem ausführen** klicken. Fragt die Firewall, den Zugriff nur für
  **private Netzwerke** erlauben.
- **Linux:** `verse-cockpit-<Version>-linux-x64.tar.gz` entpacken und im Ordner `verse-cockpit` auf **Verse Cockpit**
  (`verse-cockpit.desktop`) doppelklicken. Das öffnet das Programm in einem Terminalfenster, damit die Kopplungs-PIN
  sichtbar ist. Das geht unter KDE Plasma und sollte unter Xfce, Cinnamon und MATE genauso gehen; beim ersten Mal fragt der Dateimanager eventuell,
  ob er der Datei vertrauen bzw. sie ausführen soll. Der Dateimanager von GNOME startet solche Dateien nicht: dort im
  Terminal in diesem Ordner `./verse-cockpit` ausführen.

Ohne Befehl gestartet, läuft das Cockpit-Panel mit Session-Logger, und der Browser öffnet sich. Beim ersten Mal zeigt
er eine kurze Einrichtung: Telemetrie im Spiel einschalten (siehe [unten](#einrichtung)), auf **Game Telemetry
Passphrase** klicken (das kopiert sie) und einfügen. Danach die auf der Einrichtungsseite angezeigte Adresse auf
Tablet oder Handy öffnen. Das Fenster beim Spielen offen lassen; schließen beendet das Panel.

Alle Befehle aus dieser Anleitung gehen auch mit dem Paket: `verse-cockpit.exe` (Windows) bzw.
`verse-cockpit/verse-cockpit` (Linux) statt `.venv/bin/verse-cockpit`. Daten und Einstellungen liegen in den
Benutzerordnern (siehe [Daten und Datenschutz](#daten-und-datenschutz)). Zum Aktualisieren den alten Ordner
`verse-cockpit` löschen und die neue Version entpacken; Daten, Einstellungen und gekoppelte Geräte bleiben erhalten.

Die Einrichtung unten beschreibt den Start aus dem Quellcode; die Spieleinstellungen gelten für beide Wege.

## Einrichtung

```bash
git clone https://github.com/mjochum64/verse-cockpit.git verse-cockpit
cd verse-cockpit
python3 -m venv .venv
.venv/bin/pip install grpcio-tools -e .
.venv/bin/python scripts/gen_proto.py
cp .env.example .env      # dann SC_TELEMETRY_PASSPHRASE in .env eintragen
```

Im Spiel unter **Options → Comms, FOIP, VR & Head Tracking**:
- **Game Telemetry** = Yes
- **Game Telemetry Actions** = Yes (für Panel-Buttons)
- **Game Telemetry Debug Info** = Yes (für den Performance-Logger)
- **Game Telemetry Passphrase** anklicken → in `.env` eintragen (vom Spiel erzeugt, **nicht** das Passwort des RSI-Kontos)
- **Local Services Access** auf *Local Only* lassen (das Panel läuft auf demselben PC)

Statt in `.env` können die Einstellungen auch in `settings.toml` im Benutzerordner stehen, außerhalb des
Projektordners: `~/.config/verse-cockpit/settings.toml` unter Linux, `%APPDATA%\verse-cockpit\settings.toml` unter
Windows.

```toml
telemetry_passphrase = "<Passphrase aus dem Spiel>"
# optional: game_dir = "…", telemetry_addr = "127.0.0.1:2942", panel_host = "0.0.0.0", panel_port = 8080
```

Umgebungsvariablen und `.env` haben Vorrang vor `settings.toml`.

**Einrichtung im Browser:** Ganz ohne Passphrase startet `verse-cockpit panel --open` trotzdem und öffnet am Spiel-PC
eine Einrichtungsseite im Browser. Dort die Passphrase einfügen; sie wird in `settings.toml` gespeichert, und das
Panel verbindet sich ohne Neustart. Lehnt das Spiel die Passphrase später ab (sie ändert sich, wenn du im Spiel eine
neue erzeugst), am Spiel-PC `http://127.0.0.1:8080/setup` öffnen und die neue einfügen. Die Einrichtungsseite geht nur
am Spiel-PC selbst, nie vom Tablet oder Handy aus.

Danach in den Pilotensitz und prüfen:

```bash
.venv/bin/verse-cockpit check
```

## Cockpit-Panel

```bash
.venv/bin/verse-cockpit panel
```

Der Befehl gibt die Adresse aus, z. B. `http://192.168.1.20:8080/`.

**Gerät koppeln (einmal pro Gerät bzw. Browser):** Die Adresse öffnen und auf **PIN anfordern** klicken. Die 6-stellige PIN
erscheint im Terminal des Panels; auf dem Gerät eingeben. Die PIN gilt 5 Minuten, nur für das anfordernde Gerät und verfällt
nach 5 Fehlversuchen. Danach merkt sich der Browser die Freigabe ein Jahr lang per Cookie.
Alternativ koppelt die einmalig ausgegebene URL `…/?token=…` direkt.

Hinweis: Eine mit Safari „Zum Dock hinzufügen“ erstellte Web-App hat eigene Cookies und muss einmal separat gekoppelt werden.

**Alle Geräte abmelden:** `rm ~/.local/state/verse-cockpit/panel-token` und das Panel neu starten (neues Token → alle Cookies ungültig).

**Firewall (einmalig, braucht sudo):** Port 8080 nur für das Heimnetz freigeben. Beispiel für firewalld mit dem
Heimnetz `192.168.1.0/24`:

```bash
sudo firewall-cmd --permanent --zone=public \
  --add-rich-rule='rule family="ipv4" source address="192.168.1.0/24" port port="8080" protocol="tcp" accept'
sudo firewall-cmd --reload
```

**Favoriten und Tasten** stehen in `config/panel.toml`. Die echten Aktionsnamen liefert nur das laufende Spiel:
`verse-cockpit actions` ausgeben lassen bzw. im Panel unter „Alle Aktionen“ nachsehen und dann eintragen.
Die mitgelieferten Favoriten sind gegen die Aktionsliste von SC Alpha 5.0.0 geprüft.
Tasten wirken nur, solange das Panel-Fenster den Fokus hat.
Beschriftungen können zweisprachig sein: `label = { de = "Fahrwerk", en = "Landing gear" }`; ein einfacher Text gilt für beide Sprachen.

**Sicherheit:** Auf den Favoriten-Buttons lösen Selbstzerstörung, Schleudersitz, Notausstieg und „Energie aus“ erst aus,
wenn man den Button 2 Sekunden hält und über ihm loslässt; Tasten und die Liste „Alle Aktionen“ fragen stattdessen per
Dialog nach. Einen Energie-Favoriten (`status = "power.…"`) auszuschalten verlangt 1 Sekunde Halten. Bietet das Spiel zu
einer Umschalt-Aktion eine gezielte Ein/Aus-Aktion an (z. B. `v_power_set_thrusters_on`/`_off`), sendet das Panel diese;
ein doppelter Tipp schaltet dann nichts zurück. Direkt nach dem Einsteigen kann das Kraftwerk noch „an“ melden, während
das Warnlicht PWR „aus“ zeigt; das Panel folgt dann dem Warnlicht und sendet nie ein Umschalten der Energie.

**Rückmeldung:** Nach einem Favoriten mit Statusanzeige beobachtet das Panel die Telemetrie bis zu 1,7 Sekunden. Ändert
sich der Status, steht im Protokoll „bestätigt“ und der Rahmen des Buttons wird grün; sonst „keine Änderung gemeldet“
mit gelbem Rahmen. Das ist nicht unbedingt ein Fehler: Manche Aktionen nimmt das Spiel an, ohne dass sich ein gemeldeter
Zustand ändert. Das Panel sendet eine Aktion nie von selbst erneut.

**Alarme:** Das Panel zeigt ein Banner und einen Protokolleintrag, wenn Hunger oder Durst niedrig werden, kurz vor
dem Ende eines Quantum-Sprungs, wenn der CrimeStat steigt, beim Verlassen einer Armistice-Zone, wenn Schilde,
Wasserstoff oder Quantum-Treibstoff niedrig werden, bei einer Raketenwarnung und einige Minuten vor Ablauf des
verfolgten Kontrakts. Jeder Alarm kommt einmal und erst wieder, wenn sich der Wert erholt hat. Der Glocken-Schalter
(🔔/🔕) in der Kopfzeile schaltet Ton und Sprache für dieses Gerät: aus → Ton → Ton und Sprachausgabe (die des Browsers);
beim Antippen kommt ein Probeton. Browser erlauben Ton erst nach einer Berührung, also nach dem Laden einmal ins Panel
tippen. Die Schwellen stehen unter `[alarms]` in `config/panel.toml`; `0` schaltet einen Schwellen-Alarm aus.
Schild-Alarme entfallen, solange die Schilde ausgeschaltet sind.

**Tabs:** Die Leiste links (auf schmalen Bildschirmen oben) wechselt zwischen **Übersicht** (alles auf einer Seite),
**Flug**, **Systeme**, **Zu Fuß** und **Handel**. Jeder Tab zeigt große Werte neben seinen Buttons. Der Flug-Tab umfasst auch
Quantum: Im NAV-Modus, beim Hochfahren des Quantum-Antriebs und im Sprung zeigt er Zustand, Ziel, Spool und
Kalibrierung sowie die Zeit bis zur Ankunft. Eine Zeile oben zeigt, wo du bist und das nächste Ziel des verfolgten
Auftrags. **Zu Fuß** zeigt Ort, Jurisdiktion, CrimeStat, den Auftrag und deine Vitalwerte, dazu Buttons für mobiGlas,
Sternkarte, Helm, Lampe und Visier wischen sowie alle Emotes, die das Spiel anbietet (beschriftet wie die Chat-Befehle,
z. B. `/wave`). **Handel** zeigt Handelsrouten passend zu Kontostand, Schiff und Standort (siehe
[Handelsrouten](#handelsrouten)). Welche Favoriten in einem
Tab erscheinen, legt `tab` beim Favoriten in `config/panel.toml` fest, z. B. `tab = "flight"` oder
`tab = ["flight", "systems"]`; die Übersicht zeigt immer alle. Die Tab-Namen `quantum` und `pilot` aus früheren
Versionen funktionieren weiter und bedeuten `flight` und `onfoot`. Der gewählte Tab wird im Browser und in der Adresse
gespeichert, `http://<adresse>:8080/#flight` öffnet also direkt den Flug-Tab. Jedes Gerät merkt sich seinen eigenen Tab.

**Tipps fürs Tablet (Android, Chrome):** Oben in der Kopfzeile auf das Vollbild-Symbol (neben der Glocke) tippen, dann
verschwinden Adress- und Statusleiste. Das Panel kann das Display nicht wach halten (Browser erlauben das nur über HTTPS); deshalb in den
Android-Displayeinstellungen die Bildschirm-Zeitsperre hochsetzen. Getestet ist das Layout auf einem 10,3"-Tablet quer
(1920 × 1200). Mit `?size` in der Adresse (`…:8080/?size#flight`) zeigt das Panel die vom Browser gemeldete Größe an,
das hilft, wenn etwas nicht passt.

**Zweiter Monitor oder Tablet?** Am Spielrechner selbst hält Star Citizen den Mauszeiger fest, solange das Spiel den
Fokus hat. Für ein Panel auf dem zweiten Monitor heißt das: erst Esc (oder Alt+Tab) drücken und danach wieder ins Spiel
klicken. Das kann das Panel nicht ändern. Besser:

- **Handy oder Tablet verwenden.** Ein Tippen darauf nimmt dem Spiel nicht den Fokus, und die Aktionen kommen trotzdem
  an, weil sie über die Telemetrie-Schnittstelle laufen, nicht über Maus oder Tastatur. Ein altes Handy neben der
  Tastatur genügt.
- **Wenn es der zweite Monitor sein soll,** im Spiel den Anzeigemodus **Borderless** statt Vollbild wählen. Dann wird
  das Spiel beim Klick auf den anderen Monitor nicht minimiert; zum Fliegen muss man aber wieder hineinklicken.
- **Häufige Aktionen im Spiel auf Tasten** oder den Joystick legen und das Panel für den Rest nutzen. Seine
  Statusanzeigen folgen auch Aktionen, die im Spiel ausgelöst werden.

**Sprache:** Die Oberfläche gibt es auf Deutsch und Englisch. Ohne eigene Wahl gilt die Browsersprache (Deutsch bei `de*`, sonst
Englisch); der Umschalter **DE | EN** oben rechts überschreibt das und wird im Browser gespeichert. Namen aus dem Spiel (Orte,
Kontrakte, Schiffe) erscheinen so, wie das Spiel sie liefert. Weitere Sprachen: Block in
`src/verse_cockpit/panel/static/i18n.js` kopieren und in `LANGS` eintragen.

Sicherheit: Die Verbindung Browser → Panel ist unverschlüsseltes HTTP; der Cookie wäre im Netz mitlesbar. Nur im eigenen
Heimnetz verwenden. Die Spiel-Passphrase verlässt den Spielrechner nie.

## Session-Logger

Läuft im Panel mit (oder ohne Panel mit `verse-cockpit session record`):

```bash
.venv/bin/verse-cockpit panel --log
.venv/bin/verse-cockpit session list              # alle Sitzungen: Dauer, Bilanz, aUEC/h, Kontrakte, Tode
.venv/bin/verse-cockpit session report [ID]       # Auswertung (Default: letzte Sitzung)
.venv/bin/verse-cockpit session contracts         # Kontrakte über alle Sitzungen nach Titel/Auftraggeber
.venv/bin/verse-cockpit session timeline [ID]     # Zeitleiste
```

**Im Browser:** Im Panel oben rechts auf **Statistik →** klicken (`/stats`). Die Seite zeigt Kennzahlen,
den Kontostand-Verlauf, aUEC/h je Sitzung, die Zeit nach Ort, Kontraktarten und eine Zeitleiste. Die laufende Sitzung
aktualisiert sich alle 30 s. Die Seite funktioniert auch ohne `--log`; sie zeigt dann die bisher aufgezeichneten Sitzungen.

Die Daten liegen in `data/sessions.sqlite`. Gespeichert wird nur bei Änderungen, der Spielername nie. Eine Sitzung
entspricht einem Lauf von Panel bzw. Logger.

### Kontrakt-Ergebnisse aus dem Game.log

Die API zeigt nur den *verfolgten* Kontrakt und meldet weder Abschluss noch Belohnung. Das `Game.log` des Spiels
schließt einen Teil der Lücke: Darin steht jeder angenommene Auftrag und wie er endete. Der Logger liest es mit, wenn
er es findet. Den Spielordner trägst du in `.env` ein (siehe `.env.example`) oder gibst ihn mit `--game-dir` an
`panel` bzw. `session record`:

```
SC_GAME_DIR=/home/<user>/Games/umu/umu-starcitizen/drive_c/Program Files/Roberts Space Industries/StarCitizen/LIVE
```

Unter Windows ist das z. B. `C:\Program Files\Roberts Space Industries\StarCitizen\LIVE`. Ohne Eintrag sucht der
Logger im Windows-Standardordner und in den üblichen Präfixen von Lutris, umu und Steam/Proton. Beim Start zeigt er an,
welche Datei er liest.

Mit `Game.log`:
- **Jeder angenommene Auftrag** wird erfasst, auch nie verfolgte. Aufträge, die früher im selben Spiellauf angenommen
  wurden, kommen ebenfalls dazu, weil das Log von Anfang an gelesen wird.
- **Ergebnis** ist das des Spiels: „abgeschlossen“, „abgebrochen“, „fehlgeschlagen“ oder „zurückgezogen“. Aufträge
  ohne Ende im Log bleiben „offen bei Sitzungsende“.
- Log und Telemetrie werden über Titel und Zeit zusammengeführt; das Spiel verwendet in beiden verschiedene IDs.

**Frühere Spielläufe:** Das Spiel bewahrt die Logs früherer Läufe in `logbackups/` auf. Deren Aufträge trägst du
einmal nach (erneutes Ausführen ändert nichts):

```bash
.venv/bin/verse-cockpit session import-log
```

Jeder Spiellauf landet in der aufgezeichneten Sitzung, mit der er sich zeitlich am meisten überschneidet; sonst
bekommt er eine eigene Sitzung, auf der Statistik-Seite mit „Game.log“ markiert. Importierte Aufträge haben keinen
Ertrag, weil es damals keine Kontostandsdaten gab.

Ohne `Game.log` (oder für Aufträge, die dort nicht stehen) schätzt der Logger:
- **Ergebnis** „vermutlich abgeschlossen“ heißt: Alle Ziele waren erledigt, oder der Kontostand stieg kurz nach dem
  Ende. Sonst lautet es „beendet, unklar“ (abgebrochen, abgelaufen oder nur nicht mehr verfolgt).

In beiden Fällen:
- **Ertrag** = Kontostand-Anstiege von 10 s vor bis 60 s nach dem Kontraktende; Auszahlungen stehen nicht im Log. Ein
  Verkauf in diesem Fenster wird mitgezählt. Enden zwei Aufträge im selben Fenster, wird die Einnahme keinem
  zugeordnet. Abgebrochene, fehlgeschlagene und zurückgezogene Aufträge bekommen keinen Ertrag.

## Performance-Logger

```bash
.venv/bin/verse-cockpit perf record --label "proton-9.0 standard"            # Strg+C beendet
.venv/bin/verse-cockpit perf record --label "dlss-quality" --minutes 20 --note "Area18"
.venv/bin/verse-cockpit perf sessions
.venv/bin/verse-cockpit perf report                      # Vergleich pro Label
.venv/bin/verse-cockpit perf report --by-location        # zusätzlich pro Ort
```

Die Daten liegen in `data/perf.sqlite`. Jedes Sample ist ein ~1-s-Mittelwert des Spiels; P1/P5 sind Perzentile dieser
Sekundenmittel, keine echten „1 % lows“. Für faire Vergleiche am selben Ort und in ähnlicher Situation messen.

## Handelsrouten

<p align="center">
  <img src="docs/images/trade-desktop.png" alt="Tab „Handel“ im Desktop-Browser" width="68%">
  <img src="docs/images/trade-phone.png" alt="Tab „Handel“ auf dem Handy" width="23%">
</p>
<p align="center"><sub>Eingebauter Mock-Server (Cutlass Black bei Daymar) mit echten UEX-Preisen von Dezember 2026; Oberfläche auf Englisch.</sub></p>

Im Panel zeigt der Tab **Handel** die Routen für das Schiff, in dem du sitzt, deinen Kontostand und Standort und
rechnet neu, wenn sich etwas davon ändert. Du kannst einen kleineren Frachtraum eintragen (etwa wenn schon etwas
geladen ist), nahe Kauforte zuerst zeigen oder alle Systeme einbeziehen. In der Kommandozeile:

```bash
.venv/bin/verse-cockpit trade                          # Kontostand, Schiff und Standort aus dem laufenden Spiel
.venv/bin/verse-cockpit trade --near-first             # Routen mit Kaufort in deiner Nähe zuerst
.venv/bin/verse-cockpit trade --capital 250000 --ship "Cutlass Black" --at "Stanton > microTech > Port Tressler"
.venv/bin/verse-cockpit trade --scu 96 --all-systems --max-age 24
```

Läuft das Spiel, liest der Befehl Kontostand, das Schiff, in dem du sitzt, und deinen Standort aus der Telemetrie.
Ohne Spiel `--capital` und `--ship` (oder `--scu`) angeben, optional `--at`. Ausgegeben werden die lohnendsten Routen
im aktuellen Sternsystem: Ware, Kauf- und Verkaufsort, Menge in SCU, Einsatz, Gewinn, Alter der Preise und wie nah der
Kaufort ist. Jede Ware erscheint pro Kaufort nur einmal, mit dem besten Verkaufsort.

- **Daten:** Preise, Terminals und Schiffe kommen aus der öffentlichen [UEX-Corp-API](https://uexcorp.space). Spieler
  melden diese Preise; sie können veraltet oder falsch sein, also vor dem Kauf im Spiel prüfen. Preise älter als 72
  Stunden werden ignoriert (`--max-age`). Die Daten bleiben 30 Minuten in `data/cache/`; `--refresh` lädt neu.
- **Datenschutz:** Der Befehl lädt die komplette Preisliste und rechnet auf deinem Rechner. Kontostand, Schiff und
  Standort werden nirgendwohin gesendet.
- **Grenzen:** Die Menge ist durch Frachtraum, Geld und den gemeldeten Bestand begrenzt. `?` heißt Bestand unbekannt,
  `*` Nachfrage am Verkaufsort unbekannt (das Spiel nimmt eventuell nicht alles ab). Was schon im Frachtraum liegt,
  meldet die Telemetrie nicht: Der Befehl nimmt ihn als leer an. Flugstrecken fehlen noch; die Spalte „Kaufort“
  vergleicht nur Station, Mond, Planet und System.

## Testen ohne Spiel

```bash
SC_TELEMETRY_PASSPHRASE=test SC_TELEMETRY_ADDR=127.0.0.1:29420 .venv/bin/verse-cockpit mock &
SC_TELEMETRY_PASSPHRASE=test SC_TELEMETRY_ADDR=127.0.0.1:29420 .venv/bin/verse-cockpit panel
```

`verse-cockpit record datei.jsonl` schneidet echte Frames mit; `verse-cockpit mock --replay datei.jsonl` spielt sie ab.
Mitschnitte enthalten Spielername, Ort und UEC und bleiben lokal (`data/` ist in `.gitignore`).

**Automatische Tests** brauchen weder das Spiel noch eine Passphrase. Sie starten Mock-Server und Panel auf freien Ports
und legen allen Zustand in einem temporären Ordner ab:

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

Geprüft werden Übersetzungen, die Favoriten-Datei, Kopplung und Zugriffsschutz, die WebSocket-Nachrichten und
Spielaktionen. Die Browser-Tests (Halten zum Bestätigen, gezielte Ein/Aus-Aktionen) nutzen headless Chromium oder Chrome
und werden übersprungen, wenn keins davon installiert ist. Liegt der Browser nicht im `PATH`, gibst du seinen vollen
Pfad in `VC_TEST_BROWSER` an.

GitHub Actions führt dieselben Tests bei jedem Pull Request und jedem Push auf `main` unter Linux und Windows aus
(`.github/workflows/tests.yml`). Das prüft Installation und Werkzeuge unter Windows, nicht aber das echte Spiel.

## Daten und Datenschutz

- Alle Daten bleiben auf deinem Rechner und den Geräten, die du mit dem Panel koppelst. Nichts geht an den Autor oder
  einen anderen Server; Telemetrie verschiedener Spieler wird nie zusammengeführt.
- Das Panel schickt Live-Telemetrie (Schiff, Ort, Kontostand, Kontrakt, Vitalwerte, zur Anzeige auch den Spielernamen)
  an gekoppelte Browser im Heimnetz. Der Browser speichert nur den Kopplungs-Cookie und die Sprachwahl.
- `data/sessions.sqlite` (Session-Logger): Kontostand-Änderungen, Kontrakte, Orte, Quantum-Sprünge, Tode,
  Downs und CrimeStat mit Zeitstempel, nie den Spielernamen.
- `Game.log` wird nur gelesen, nie verändert oder kopiert. Übernommen werden Auftragstitel, Missions-ID, Zeit und
  Ergebnis; Spielername und Spieler-ID aus denselben Zeilen werden ignoriert.
- `data/perf.sqlite` (Performance-Logger): Leistungswerte, Label, Notiz, Ort und Shard-Name.
- Mitschnitte von `verse-cockpit record` enthalten vollständige Frames, auch Spielername, Ort und Kontostand.
- `verse-cockpit trade` lädt öffentliche Preisdaten von UEX Corp und speichert sie in `data/cache/`. Über dich wird
  nichts gesendet.
- Die Daten bleiben, bis du sie löschst. Alles löschen: Ordner `data/` und `~/.local/state/verse-cockpit/` entfernen.
- Aus dem Projektordner gestartet (wie hier beschrieben), liegen die Daten in `data/` und die Favoriten in
  `config/panel.toml`. Eine installierte Kopie ohne Projektordner nutzt stattdessen die Benutzerordner: Daten in
  `~/.local/share/verse-cockpit/` (Windows: `%LOCALAPPDATA%\verse-cockpit\`), eine eigene `panel.toml` neben
  `settings.toml`, sonst die mitgelieferten Favoriten.

## Spielaktionen

Die Werkzeuge nutzen nur die im Star Citizen SDK dokumentierte Schnittstelle und ihre Befehle. Aktionen werden nur auf
Klick bzw. Tastendruck des Spielers gesendet; Telemetrie aktualisiert nur die Anzeige und löst nie selbst eine Aktion
aus. Es gibt keine Automatisierung, Makros oder Bots. Details: `docs/api-overview.md`.

## Hilfe und Kontakt

Fragen, Fehler und Datenschutzanliegen bitte als Issue in diesem Repository. Passphrase, Panel-Token und Mitschnitte
nicht in Issues posten.

## Lizenz

- `proto/`: unveränderte Kopie der SDK-Schemas unter der *Star Citizen Developer Terms and Licence*
  ([proto/LICENSE](proto/LICENSE)); nur für Star Citizen zu verwenden.
- Alles andere: siehe [LICENSE](LICENSE).
