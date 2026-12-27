# Verse Cockpit

[![tests](https://github.com/mjochum64/verse-cockpit/actions/workflows/tests.yml/badge.svg)](https://github.com/mjochum64/verse-cockpit/actions/workflows/tests.yml)

Unofficial tools for the local **Star Citizen telemetry API** (`GameTelemetryService`, SDK `sc-5.0.4`, schema
`sc.game.telemetry.v1`, game version Alpha 5.0.0).

> **This project is unofficial and independent. It is neither endorsed nor supported by Roberts Space Industries or
> Cloud Imperium Games.** Star Citizen is a trademark of Cloud Imperium Games. Free and non-commercial.

[Deutsche Version](README.de.md)

## What it does

<p align="center">
  <img src="docs/images/cockpit-desktop.png" alt="Cockpit panel in a desktop browser" width="68%">
  <img src="docs/images/cockpit-phone.png" alt="Cockpit panel on a phone" width="23%">
</p>
<p align="center">
  <img src="docs/images/stats.png" alt="Statistics page" width="92%">
</p>
<p align="center">
  <img src="docs/images/cockpit-tablet.png" alt="Flight tab on a tablet in landscape" width="92%">
</p>
<p align="center"><sub>Screenshots from the built-in mock server, not from a real game session.</sub></p>

- **Cockpit panel:** a web page for a phone, tablet or second computer on your home network. It shows live ship,
  quantum, warning-panel, pilot and contract status, and has buttons and hotkeys that trigger game actions.
  Tabs for flight (with quantum), systems and on foot show large values next to the matching buttons, sized for a tablet.
  Alarms (banner, sound, voice) warn about hunger, thirst, quantum arrival, CrimeStat, shields, fuel, missiles and
  expiring contracts. The interface is in English and German.
- **Session logger:** records your balance, contracts (with the real outcome from the game's `Game.log` and an
  estimated reward), locations, quantum jumps, deaths and CrimeStat. A statistics page in the panel shows the results.
- **Performance logger:** records FPS, frame times, ping and server FPS. You give each run a label (for example a
  Proton version or a graphics setting) and compare runs.
- **Trade routes:** suggests what to buy where and where to sell it, for your balance, your ship's cargo hold and
  your location. Prices come from [UEX Corp](https://uexcorp.space) (reported by players).
- Helpers: `check`, `actions`, `trigger`, `record`, and a **mock server** for testing without the game.

**Status:** a hobby project. It has been used with the real game on Linux (Proton) and, by a tester, on Windows,
both with the panel on a tablet. macOS hosts are untested. The schema can change with every game patch, which can break the tools until the files in `proto/` are
updated.

## Quick start (ready-made package)

No Python needed. Download the package for your system from the
[latest release](https://github.com/mjochum64/verse-cockpit/releases/latest):

- **Windows:** `verse-cockpit-<version>-windows-x64.zip`. Unpack it and double-click `verse-cockpit.exe` in the
  `verse-cockpit` folder. Windows may warn about an unknown publisher (the program is not signed): click **More info**
  and **Run anyway**. When the firewall asks, allow access for **private networks** only.
- **Linux:** `verse-cockpit-<version>-linux-x64.tar.gz`. Unpack it and double-click **Verse Cockpit**
  (`verse-cockpit.desktop`) in the `verse-cockpit` folder. It opens the program in a terminal window, so you can see
  the pairing PIN. This works in KDE Plasma and should work the same in Xfce, Cinnamon and MATE; the first time, the file manager may ask whether
  to trust or run the file. GNOME's file manager does not start such files: run `./verse-cockpit` in a terminal in
  that folder instead.

Started without a command, the program runs the cockpit panel with the session logger and opens your browser. The
first time, the browser shows a short setup: turn the telemetry on in the game (see [below](#setup)), click
**Game Telemetry Passphrase** to copy it, and paste it. Then open the address shown on the setup page on your tablet
or phone. Keep the window open while you play; closing it stops the panel.

All commands of this README also work with the package: use `verse-cockpit.exe` (Windows) or
`verse-cockpit/verse-cockpit` (Linux) instead of `.venv/bin/verse-cockpit`. Data and settings go to your user folders
(see [Data and privacy](#data-and-privacy)). To update, delete the old `verse-cockpit` folder and unpack the new
version; your data, settings and paired devices stay.

Requirements and Setup below describe running from the source code; the game settings apply to both.

## Requirements

- Python 3.12 or later (not needed for the ready-made package)
- Star Citizen with the telemetry service turned on (see below)
- For the panel: a browser on a device in the same network

## Setup

Linux / macOS:

```bash
git clone https://github.com/mjochum64/verse-cockpit.git verse-cockpit
cd verse-cockpit
python3 -m venv .venv
.venv/bin/pip install grpcio-tools -e .
.venv/bin/python scripts/gen_proto.py
cp .env.example .env      # then put your passphrase into .env
```

Windows (PowerShell):

```powershell
git clone https://github.com/mjochum64/verse-cockpit.git verse-cockpit
cd verse-cockpit
py -m venv .venv
.venv\Scripts\pip install grpcio-tools -e .
.venv\Scripts\python scripts\gen_proto.py
copy .env.example .env
```

Without git you can download the source ZIP of a release, unpack it and run the same commands from the `venv`
step on, inside the unpacked folder.

On Windows, use `.venv\Scripts\verse-cockpit` wherever this README says `.venv/bin/verse-cockpit`. Called without
a command, `verse-cockpit` lists the most important commands and what is still missing in the setup.

In the game, open **Options → Comms, FOIP, VR & Head Tracking** and scroll to the end:

- **Game Telemetry** = Yes
- **Game Telemetry Actions** = Yes (needed for the panel buttons)
- **Game Telemetry Debug Info** = Yes (needed for the performance logger)
- Click **Game Telemetry Passphrase** and paste the passphrase into `.env` as `SC_TELEMETRY_PASSPHRASE`.
  The game generates this passphrase. It is **not** your RSI account password.
- Leave **Local Services Access** at *Local Only*. The tools run on the same computer as the game.

Instead of `.env` you can keep your settings in `settings.toml` in your user folder, outside the project folder:
`~/.config/verse-cockpit/settings.toml` on Linux, `%APPDATA%\verse-cockpit\settings.toml` on Windows.

```toml
telemetry_passphrase = "<passphrase from the game>"
# optional: game_dir = "…", telemetry_addr = "127.0.0.1:2942", panel_host = "0.0.0.0", panel_port = 8080
```

Environment variables and `.env` take precedence over `settings.toml`.

**Setup in the browser:** without any passphrase, `verse-cockpit panel --open` starts anyway and opens a setup page
in the browser on the game PC. Paste the passphrase there; it is saved in `settings.toml` and the panel connects
without a restart. If the game later rejects the passphrase (it changes when you create a new one in the game), open
`http://127.0.0.1:8080/setup` on the game PC and paste the new one. The setup page works only on the game PC itself,
never from a tablet or phone.

Then sit in a pilot seat and check the connection:

```bash
.venv/bin/verse-cockpit check
```

## Cockpit panel

```bash
.venv/bin/verse-cockpit panel
```

The command prints the address, for example `http://192.168.1.20:8080/`. Open it on your phone or second computer.

**Pairing a device (once per device or browser):** Open the address and click **Request PIN**. The 6-digit PIN appears
in the terminal where the panel runs; type it on the device. A PIN is valid for 5 minutes, only for the device that
requested it, and is discarded after 5 wrong attempts. The browser then keeps the pairing for one year in a cookie.
The URL `…/?token=…` printed at start-up pairs a device directly.

A web app added to the home screen or Dock (Safari) has its own cookies and must be paired separately.

**Unpair all devices:** delete `~/.local/state/verse-cockpit/panel-token` and restart the panel. A new token makes all
existing cookies invalid.

**Firewall:** allow the panel port (default 8080) from your home network only. Example for firewalld, with
`192.168.1.0/24` as your network:

```bash
sudo firewall-cmd --permanent --zone=public \
  --add-rich-rule='rule family="ipv4" source address="192.168.1.0/24" port port="8080" protocol="tcp" accept'
sudo firewall-cmd --reload
```

On Windows, allow Python through the firewall for private networks only.

**Favorites and hotkeys** are in `config/panel.toml`. Only the running game knows the real action names: list them
with `verse-cockpit actions` or look under "All actions" in the panel. The included favorites were checked against the
action list of Alpha 5.0.0.
Hotkeys work only while the panel window has focus.
Labels can be given per language: `label = { de = "Fahrwerk", en = "Landing gear" }`. A plain string is used for
both languages.

**Safety:** on favorite buttons, self-destruct, eject, emergency exit and "all power off" trigger only after you hold
the button for 2 seconds and release it over the button; hotkeys and the "All actions" list ask in a dialog instead.
Switching a power favorite (`status = "power.…"`) off needs a 1-second hold. If the game offers a dedicated on/off action
for a toggle (for example `v_power_set_thrusters_on`/`_off`), the panel sends that one, so a double tap cannot switch
the system back. Right after boarding, the power plant can still report "on" while the PWR light shows "off"; the panel
then follows the light and never sends a power toggle.

**Feedback:** after a favorite with a status display, the panel watches the telemetry for up to 1.7 seconds. If the
status changes, the log shows "confirmed" and the button border turns green; otherwise it shows "no change reported"
and the border turns yellow. That is not necessarily an error: the game accepts some actions without a reported state
change. The panel never resends an action by itself.

**Alarms:** the panel shows a banner and a log entry when hunger or thirst drop low, shortly before a quantum jump
ends, when your CrimeStat rises, when you leave an armistice zone, when shields, hydrogen or quantum fuel drop low, on
a missile warning, and a few minutes before the tracked contract expires. Each alarm fires once and again only after
the value has recovered. The bell switch (🔔/🔕) in the header switches sound and voice for this device:
off → sound → sound and voice (the browser's own speech output); tapping it plays a test sound. Browsers allow sound
only after a tap, so tap the panel once after loading it. Thresholds are set under `[alarms]` in
`config/panel.toml`; `0` turns a threshold alarm off. Shield alarms are skipped while shields are switched off.

**Tabs:** the bar on the left (at the top on narrow screens) switches between **Overview** (everything on one
page), **Flight**, **Systems**, **On foot** and **Trade**. Each tab shows large values next to its buttons. The flight tab
also covers quantum travel: in NAV mode, while the quantum drive spools up and during a jump, it shows the quantum
state, destination, spool and calibration, and the time to arrival. A line at the top shows where you are and the
next objective of the tracked contract. **On foot** shows location, jurisdiction, CrimeStat, the contract and your
vitals, with buttons for mobiGlas, star map, helmet, flashlight and visor wipe, and every emote the game offers
(labelled like the chat commands, e.g. `/wave`). **Trade** lists trade routes for your balance, ship and location
(see [Trade routes](#trade-routes)). To choose which favorites appear in a tab, add `tab` to the favorite in `config/panel.toml`, for example
`tab = "flight"` or `tab = ["flight", "systems"]`; the overview always shows all of them. The tab names `quantum` and
`pilot` from earlier versions still work and mean `flight` and `onfoot`. The chosen tab is stored in the browser and in
the address, so `http://<address>:8080/#flight` opens the flight tab directly. Each device remembers its own tab.

**Tablet tips (Android, Chrome):** tap the fullscreen icon in the header (next to the bell) to hide the address and status
bars. The panel cannot keep the screen awake (browsers allow that only over HTTPS), so raise the screen timeout in the
Android display settings. The layout was tested on a 10.3" tablet in landscape (1920 × 1200). Add `?size` to the
address (`…:8080/?size#flight`) to show the size the browser reports, which helps if something does not fit.

**Second monitor or tablet?** On the gaming PC itself, Star Citizen keeps the mouse captured while it has focus, so
reaching a panel on a second monitor means pressing Esc (or Alt+Tab) first and clicking back into the game afterwards.
The panel cannot change that. Better options:

- **Use a phone or tablet.** Tapping it does not take focus away from the game, and the actions still arrive, because
  they go through the telemetry API, not through mouse or keyboard. An old phone next to the keyboard is enough.
- **If it has to be the second monitor,** set the game's display mode to **Borderless** instead of Fullscreen. The game
  is then not minimized when you click the other monitor, but you still have to click back into it to fly.
- **Bind frequent actions to keys** or your joystick in the game and use the panel for the rest. Its status displays
  also follow actions you trigger in the game.

**Language:** if you don't choose a language, the panel follows the browser language (German for `de*`, otherwise
English). The **DE | EN** switch at the top right overrides it and is stored in the browser. Names from the game
(locations, contracts, ships) appear as the game sends them. To add a language, copy a block in
`src/verse_cockpit/panel/static/i18n.js` and add it to `LANGS`.

**Security:** the connection from the browser to the panel is unencrypted HTTP, so the pairing cookie could be read
on the network. Use the panel only on a home network you trust. The game passphrase never leaves the computer that
runs the game.

## Session logger and statistics

The logger runs inside the panel (or on its own with `verse-cockpit session record`):

```bash
.venv/bin/verse-cockpit panel --log
.venv/bin/verse-cockpit session list              # all sessions: duration, net, aUEC/h, contracts, deaths
.venv/bin/verse-cockpit session report [ID]       # summary (default: last session)
.venv/bin/verse-cockpit session contracts         # contracts across all sessions by title and contractor
.venv/bin/verse-cockpit session timeline [ID]     # timeline
```

**In the browser:** click **Statistics →** at the top right of the panel (`/stats`). The page shows key figures,
balance over time, aUEC per hour by session, time by location, contract types and a timeline. The current session
refreshes every 30 s. The page also works without `--log` and then shows the sessions recorded so far.

Command-line output is in German.

### Contract outcomes from Game.log

The API shows only the *tracked* contract and reports neither completion nor reward. The game's `Game.log` fills
part of that gap: it lists every contract you accept and how it ended. The logger reads it while it runs, if it finds
it. Set the game folder in `.env` (see `.env.example`), or pass `--game-dir` to `panel` or `session record`:

```
SC_GAME_DIR=C:\Program Files\Roberts Space Industries\StarCitizen\LIVE
```

On Linux point it to the `LIVE` folder inside your Wine/Proton prefix. Without the setting the logger looks in the
Windows default folder and in the usual Lutris, umu and Steam Proton prefixes. On start it prints which file it reads.

With `Game.log`:

- **Every accepted contract** is recorded, also those you never track. Contracts accepted earlier in the same game
  run are picked up too, because the log is read from the start.
- **Outcome** is the game's own: "completed", "abandoned", "failed" or "withdrawn". Contracts without an end in the
  log stay "open at session end".
- Log and telemetry are matched by title and time; the game uses different IDs in each.

**Older game runs:** the game keeps the logs of earlier runs in `logbackups/`. Import their contracts once (running
it again changes nothing):

```bash
.venv/bin/verse-cockpit session import-log
```

Each game run is added to the recorded session it overlaps most; otherwise it becomes its own session, marked
"Game.log" on the statistics page. Imported contracts have no reward, because there was no balance data.

Without `Game.log` (or for contracts it does not mention), the logger estimates:

- **Outcome** "probably completed" means: all objectives were done, or the balance rose shortly after the contract
  ended. Otherwise it is "ended, unclear" (abandoned, expired or no longer tracked).

In both cases:

- **Reward** = balance increases from 10 s before to 60 s after the contract ended. The log has no payout lines. A
  sale in that window counts too. If two contracts end in the same window, the income is not assigned to either.
  Abandoned, failed or withdrawn contracts get no reward.

## Performance logger

```bash
.venv/bin/verse-cockpit perf record --label "proton-9.0 default"         # Ctrl+C stops
.venv/bin/verse-cockpit perf record --label "dlss-quality" --minutes 20 --note "Area18"
.venv/bin/verse-cockpit perf sessions
.venv/bin/verse-cockpit perf report                      # compare by label
.venv/bin/verse-cockpit perf report --by-location        # also by location
```

Each sample is the game's own average over about one second. P1/P5 are percentiles of these one-second averages,
not true "1 % lows". For fair comparisons, measure at the same place in a similar situation.

## Trade routes

<p align="center">
  <img src="docs/images/trade-desktop.png" alt="Trade tab in a desktop browser" width="68%">
  <img src="docs/images/trade-phone.png" alt="Trade tab on a phone" width="23%">
</p>
<p align="center"><sub>Built-in mock server (Cutlass Black near Daymar) with real UEX prices from December 2026.</sub></p>

In the panel, the **Trade** tab shows the routes for the ship you sit in, your balance and your location, and updates
when they change. You can enter a smaller cargo hold (for example when part of it is already full), put nearby buy
terminals first or include all systems. On the command line:

```bash
.venv/bin/verse-cockpit trade                          # balance, ship and location from the running game
.venv/bin/verse-cockpit trade --near-first             # routes that start near you first
.venv/bin/verse-cockpit trade --capital 250000 --ship "Cutlass Black" --at "Stanton > microTech > Port Tressler"
.venv/bin/verse-cockpit trade --scu 96 --all-systems --max-age 24
```

With the game running, the command reads your balance, the ship you sit in and your location from the telemetry.
Without the game, give `--capital` and `--ship` (or `--scu`), and optionally `--at`. It lists the most profitable
routes in your current star system: commodity, where to buy and sell, how many SCU, investment, profit, the age of
the prices and how close the buy terminal is to you. Each commodity and buy terminal appears once, with its best sell
terminal.

- **Data:** prices, terminals and ships come from the public [UEX Corp API](https://uexcorp.space). Players report
  these prices, so they can be outdated or wrong: check them in the game before you buy. Prices older than 72 hours
  are ignored (`--max-age`). The data is kept for 30 minutes in `data/cache/`; `--refresh` loads it again.
- **Privacy:** the command downloads the complete price list and calculates on your computer. Your balance, ship and
  location are never sent anywhere.
- **Limits:** the amount you can buy is limited by cargo hold, money and the reported stock. `?` marks an unknown
  stock, `*` an unknown demand at the sell terminal (the game may not take the whole load). The telemetry does not
  report what is already in your hold: the command assumes it is empty. Flight distances are not included yet; the
  "near" column only compares station, moon, planet and system.

## Testing without the game

```bash
SC_TELEMETRY_PASSPHRASE=test SC_TELEMETRY_ADDR=127.0.0.1:29420 .venv/bin/verse-cockpit mock &
SC_TELEMETRY_PASSPHRASE=test SC_TELEMETRY_ADDR=127.0.0.1:29420 .venv/bin/verse-cockpit panel
```

`verse-cockpit record file.jsonl` records real frames; `verse-cockpit mock --replay file.jsonl` plays them back.

**Automated tests** need neither the game nor a passphrase. They start the mock server and the panel on free ports and
keep all state in a temporary folder:

```bash
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -m pytest
```

They check translations, the favorites file, pairing and access control, the WebSocket messages and game actions.
The browser tests (hold to confirm, dedicated on/off actions) use headless Chromium or Chrome and are skipped if
neither is installed. If the browser is not on your `PATH`, set `VC_TEST_BROWSER` to its full path.

GitHub Actions runs the same tests on Linux and Windows for every pull request and every push to `main`
(`.github/workflows/tests.yml`). This checks installation and the tools on Windows, but not the real game.

## Data and privacy

- All data stays on your computer and the devices you pair with the panel. Nothing is sent to the author or any
  other server, and telemetry is never combined across players.
- The panel sends live telemetry (ship, location, balance, contract, vitals, and the player name for display) to
  paired browsers on your network. The browser stores only the pairing cookie and the language choice.
- `data/sessions.sqlite` (session logger) stores balance changes, contracts, locations, quantum jumps, deaths,
  downs and CrimeStat with time stamps. It never stores the player name.
- `Game.log` is only read, never changed or copied. The logger takes contract title, mission ID, time and outcome
  from it; the player name and player ID in the same lines are ignored.
- `data/perf.sqlite` (performance logger) stores performance values, labels, notes, location and shard name.
- Recordings from `verse-cockpit record` contain complete frames, including player name, location and balance.
- `verse-cockpit trade` downloads public price data from UEX Corp and caches it in `data/cache/`. It sends no data
  about you.
- Data is kept until you delete it. To delete everything, remove the `data/` folder and
  `~/.local/state/verse-cockpit/`. `data/` and `.env` are excluded from git.
- Run from the project folder (as described here), the tools keep their data in `data/` and read favorites from
  `config/panel.toml`. An installed copy without the project folder uses your user folders instead: data in
  `~/.local/share/verse-cockpit/` (Windows: `%LOCALAPPDATA%\verse-cockpit\`), your own `panel.toml` next to
  `settings.toml`, and otherwise the included favorites.

## Game actions

The tools use only the interface and commands documented in the Star Citizen SDK. An action is sent only when you
click a button or press a hotkey. Telemetry only updates the display and never triggers an action. There is no
automation, macro or bot function.

## Support and contact

Questions, bugs and privacy requests: please open an issue in this repository. Do not post your passphrase, panel
token or recordings in issues.

## Licence

- `proto/`: unmodified copy of the SDK schema files, under the *Star Citizen Developer Terms and Licence*
  (see [proto/LICENSE](proto/LICENSE)). Use them only for Star Citizen.
- Everything else: see [LICENSE](LICENSE).

The documents in `docs/` are German notes from exploring the API while building the tools.
