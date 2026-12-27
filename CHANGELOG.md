# Changelog

All notable changes to this project are documented here. Versions follow [Semantic Versioning](https://semver.org/).
From 1.0.0 on, an incompatible change to the commands, `config/panel.toml` or the stored data raises the major
version; support for a new game patch (new files in `proto/`) raises the minor version.

## [Unreleased]

## [1.2.0] – 2026-12-27

Trade routes: what to buy where and where to sell it, for your balance, your ship and your location, in the panel and
on the command line.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **Trade routes:** `verse-cockpit trade` suggests what to buy where and where to sell it, for your balance, cargo hold
  and location (read from the telemetry, or given with `--capital`, `--ship`/`--scu`, `--at`). Prices, terminals and
  ships come from the public UEX Corp API, are cached for 30 minutes and filtered by age; the calculation runs
  locally and sends nothing about you. Options: `--system`/`--all-systems`, `--max-age`, `--near-first`, `--limit`,
  `--refresh`, `--offline`. In the Linux package, HTTPS falls back to the distribution's certificate bundle (the
  bundled OpenSSL from the Ubuntu build machine looks in `/usr/lib/ssl`, which Arch, Fedora and others do not have).
- **Trade tab in the panel:** the same routes for the ship you sit in, your balance and location, recalculated when
  they change (at most every 15 seconds, otherwise every 5 minutes). Options for a smaller cargo hold, nearby buy
  terminals first and all systems are remembered per device. New endpoint `/api/trade` (paired devices only).

## [1.1.0] – 2026-12-23

Simple install: ready-made packages for Windows and Linux, no Python needed, and the passphrase is set up in the
browser.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **Ready-made packages** for Windows (ZIP) and Linux (tar.gz) with Python, gRPC and the panel included: unpack,
  start, set up in the browser. GitHub Actions builds them for every version tag, checks each with a smoke test
  (setup and connection against the mock) and attaches them to the release.
- The Linux package includes a launcher, `verse-cockpit.desktop`: a double-click in the file manager opens the program
  in a terminal window, so the pairing PIN and messages are visible.
- Started without a command (double-click), a package runs `panel --log --open`: cockpit panel with session logger,
  browser opened on the game PC and paired.
- **Setup in the browser:** the panel starts without a passphrase and shows a setup page in the browser on the game
  PC (only there, never on paired tablets or phones). The passphrase is saved in `settings.toml` and the panel
  connects without a restart. After a rejected passphrase, a new one can be entered at `/setup`.
- `verse-cockpit panel --open` opens the browser on the game PC and pairs it.
- Settings can be kept in `settings.toml` in the user folder (`~/.config/verse-cockpit/` on Linux,
  `%APPDATA%\verse-cockpit\` on Windows) instead of `.env`. Environment variables and `.env` still take precedence.
- Outside the project folder (packages, installed copies), data goes to the user's data folder
  (`~/.local/share/verse-cockpit/`, `%LOCALAPPDATA%\verse-cockpit\`) and favorites come from an own `panel.toml` next
  to `settings.toml` or the included one. Running from the project folder is unchanged.
- `scripts/build_package.py` builds a package locally (`pip install -e ".[package]"`), `scripts/smoke_package.py`
  tests it.

### Changed

- The panel no longer stops reading telemetry after the game rejects the passphrase; it waits for a new one from the
  setup page.
- A second panel on the same port reports "port in use" instead of a traceback; started by double-click, it opens the
  running panel in the browser, and the window stays open after an error.

### Confirmed

- Linux package started on EndeavourOS (KDE Plasma), from a terminal and with the launcher.
  Existing pairings stay valid, because the package uses the same panel token as a source install.
- Windows package built and smoke-tested by CI on `windows-latest`.

### Known limitations

- The Windows package is not signed: Windows shows a warning about an unknown publisher (**More info** → **Run
  anyway**). It has not yet been tried with the real game on Windows; reports are welcome.
- No installer: the packages are archives to unpack. Linux is a tar.gz, not an AppImage. GNOME's file manager does
  not run the launcher; start `./verse-cockpit` in a terminal there.
- No macOS package.

## [1.0.0] – 2026-12-20

First stable release. The cockpit panel, the session and performance loggers and the Game.log contract outcomes have
been used with the real game on Linux (Proton) and Windows, with the panel on a tablet. This release reorganises the
panel tabs.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **On foot** tab: buttons for mobiGlas, star map, helmet, flashlight and visor wipe (default favorites), and all
  emotes the game offers, labelled like the chat commands (`/wave`, `/salute` …). The emotes come from the game's
  action list, so new ones appear without an update.
- The mock offers the player actions and the 34 emotes of Alpha 5.0.0.

### Changed

- Panel: the fullscreen switch moved from the bottom of the tab bar to the header, next to the alarm bell. The
  "Statistics" entry left the tab bar; it is still in the header.
- Panel tabs are now **Overview**, **Flight**, **Systems** and **On foot**. The flight tab includes quantum travel
  (state, destination, spool and calibration in NAV mode and while spooling, time to arrival during a jump) and a line
  with your location and the next contract objective. **On foot** replaces **Pilot** and adds vitals. Old addresses
  (`#quantum`, `#pilot`) and the tab names `quantum` and `pilot` in `config/panel.toml` still work.
- Default favorites: ATC request and docking moved to the flight tab; VTOL and "reset peak G" are only in the overview.

### Confirmed

- New tab layout seen on the Android tablet (Lenovo Tab M10); the on-foot tab was corrected after that check so the
  emotes use the full screen height.
- Tests pass on Linux and Windows in CI.

### Known limitations

- Emotes and player actions may be refused by the game while you sit in a seat ("does not fit the situation").
- The missile warning alarm has not been seen in a real fight yet.
- macOS as game host and the iPad as panel are untested.
- If you use your own `config/panel.toml`, its favorites keep their tabs (`quantum` → flight, `pilot` → on foot); copy
  the new on-foot favorites from the repository version if you want them.

## [0.5.1] – 2026-12-20

Fixes from a recorded test flight with the real game, and Windows confirmed.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Changed

- README: tips for a second monitor versus a phone or tablet (the game captures the mouse while it has focus).
- README: Windows is no longer listed as untested; a tester confirmed it with the game and the panel on a tablet.
- The panel log shows the time of each sent action.
- The mock behaves like the game here: hydrogen 0 with thrusters off, `power.engines` 2 s late, spool in IDLE.

### Fixed

Found in a recorded test flight with the real game:

- **False hydrogen alarm:** with the thrusters off (after boarding, or switched off) the game reports hydrogen as 0.
  The panel now shows "–" for hydrogen and keeps the alarm quiet until the thrusters run.
- **Thrusters status:** the game reports `power.engines` about 2 s after switching the thrusters on, so the panel said
  "no change reported". The status now follows the `THR` warning light, which changes at once.
- **Flight Ready status:** a ship you just boarded often has its power plant on and everything else off. The button now
  shows off, standby or ready, so pressing it is confirmed (new status `flight_ready` in `config/panel.toml`).
- **Quantum spool and calibration bars:** the game runs them while the state is still IDLE; ALIGNING lasts well under
  a second. The bars now show whenever the quantum drive spools up.
- **Quantum arrival alarm** no longer fires for jumps that are shorter than the warning time.
- **Radar altitude in space:** the game sends the largest float value; the panel shows "–" instead of a 39-digit number.
- **Replay:** recordings with that value could not be played back with `mock --replay`.

### Confirmed

- Windows: a tester ran the game with the panel on a tablet; everything worked.
- Test flight on Linux (Proton): shields, weapons and master mode report within 0.2 s; abandoned contracts get the
  outcome "abandoned" from the Game.log; the replayed recording no longer raises the false hydrogen alarm.
- Tests pass on Linux and Windows in CI.

### Known limitations

- The missile warning alarm has still not been seen in a real fight.
- If you use your own `config/panel.toml`, set `status = "flight_ready"` for Flight Ready to get the new status.

## [0.5.0] – 2026-12-20

Alarms in the panel and a friendlier first start.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **Alarms in the panel:** banner, log entry and optional sound and voice output for low hunger or thirst, quantum
  arrival, rising CrimeStat, leaving an armistice zone, low shields, hydrogen or quantum fuel, missile warnings and
  the tracked contract expiring soon. Each alarm fires once and again only after the value has recovered.
- **Alarm** switch in the panel header (🔔/🔕): off, sound, or sound and voice, stored per device; plays a test sound.
- `[alarms]` section in `config/panel.toml` with the thresholds.

### Changed

- `verse-cockpit` without a command shows a short overview of the main commands and what is still missing in the
  setup (stubs, passphrase) instead of an argparse error.
- Missing stubs give a one-line hint with the command to run instead of a Python traceback; `-h` works without them.
- README: installing from the release ZIP without git.
- `.gitignore` excludes editor swap and backup files.

### Confirmed

- Alarms checked on an Android tablet (Lenovo Tab M10, Chrome).
- Tests pass on Linux and Windows in CI.

### Known limitations

- The missile warning alarm relies on the game's `MISL` warning light; it was not yet seen in a real fight.
- Thresholds are defaults; tell us if an alarm comes too early, too late or too often.
- Voice output uses the browser's speech engine; voice and quality depend on the device.

## [0.4.1] – 2026-12-20

Windows fix and automated tests on Linux and Windows.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **Continuous integration:** GitHub Actions runs the tests on Linux and Windows for every pull request and every
  push to `main`.
- `VC_TEST_BROWSER` sets the browser for the browser tests if it is not on the `PATH`.

### Fixed

- Windows: the tools no longer crash at start when their output is redirected (to a file, another program or
  the Task Scheduler); such output is now written as UTF-8. Found by the first Windows CI run.

### Confirmed

- On Windows (GitHub runner, Python 3.12): installation, stub generation, mock server, panel with pairing, the
  browser tests in Chrome, the `Game.log` parser and the import all pass. The real game on Windows is still untested.

## [0.4.0] – 2026-12-20

Real contract outcomes from the game's `Game.log`.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).
`Game.log` lines checked against builds from August to December 2026 (up to 5.0.205).

### Added

- **Contract outcomes from `Game.log`:** with `panel --log` or `session record`, the session logger reads the game's
  `Game.log` and records every accepted contract, also untracked ones, with the game's own outcome (completed,
  abandoned, failed, withdrawn). Log and telemetry are matched by title and time.
- `SC_GAME_DIR` in `.env` and `--game-dir` set the game folder. Without them the logger searches the Windows default
  folder and common Lutris, umu and Steam Proton prefixes.
- **`session import-log`:** imports contracts from `Game.log` and the earlier game runs in `logbackups/`. Each run
  joins the recorded session it overlaps most, otherwise it gets its own session (marked "Game.log" in the
  statistics). Running it again changes nothing.
- Tests for the log parser, for matching log and telemetry and for the import, with made-up log lines.

### Changed

- A contract reward is only assigned if exactly one contract ended in the time window; abandoned, failed or
  withdrawn contracts get none.
- Statistics: the contracts key figure counts completed and probably completed contracts; contracts without
  objective data show "–" instead of "0/0".
- Existing session databases get three new columns automatically.
- Sessions are ordered by start time; "last session" is the one started last, not the highest number.
- A contract accepted again after it ended (same mission) counts as open again.

### Fixed

- Frames without a valid game time (0 or time since game start) no longer produce session end times in 1970.

### Confirmed in the game

- Two contracts completed with the panel running (Linux, Proton/umu): both recorded once, with the game's outcome
  "completed", matching times and the right reward.
- The import read 19 real logs from August to December 2026 and found every accepted contract and every end.

### Known limitations

- Abandoned and never tracked contracts are covered by tests, not yet by a live game session.
- The Windows default path and Steam Proton prefixes are searched but not confirmed; set `SC_GAME_DIR` if the
  logger reports that it found no `Game.log`.
- Rewards still come from balance changes; `Game.log` has no payout lines. Imported contracts have no reward.
- `Game.log` is not a documented interface; a game update can change its lines.
- Session end times already stored as 1970 by earlier versions stay in the database; they only affect the duration
  shown for those sessions.

## [0.3.0] – 2026-12-20

Safer game actions and feedback on whether they worked.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **Automated tests** (`pytest`, in `tests/`): translations, favorites file, pairing and access control, WebSocket
  messages, game actions, and browser tests for hold to confirm. They run against the mock server without the game.
  Install with `pip install -e ".[dev]"`.
- **Action feedback:** after a favorite with a status display, the panel watches the telemetry for up to 1.7 seconds
  and reports "confirmed" (green border) or "no change reported" (yellow border). Actions are never resent.

### Changed

- **Hold to confirm** on favorite buttons: self-destruct, eject, emergency exit and "all power off" need a 2-second hold,
  switching a power favorite off needs a 1-second hold. Releasing outside the button cancels. Hotkeys and the "All
  actions" list keep the confirmation dialog.
- **Dedicated on/off actions:** for power favorites the panel sends the game's dedicated on/off action when one exists
  (for example `v_power_set_thrusters_on`/`_off`) instead of the toggle, so a double tap cannot switch back.
- **Boarding guard:** when the PWR warning light shows "off" while the power plant still reports "on", the panel shows
  power as off and never sends a power toggle.

### Fixed

- Long presses on buttons and tabs no longer open the browser's context menu (Android Chrome).

### Confirmed in the game

- The game offers `v_power_set_on`/`_off` and `v_power_set_{thrusters,shields,weapons}_on`/`_off`; the power favorites
  use them. Hold to confirm was tested by touch on an Android tablet.
- The performance logger works with the real game, also while the panel is running at the same time.

### Known limitations

- Action feedback was developed against the mock server. Some favorites may report "no change" although the game
  reacted, if the game reports the change later than 1.7 seconds or not at all.
- The boarding guard was only tested with simulated telemetry.
- The limitations of 0.1.0 still apply, except for the performance logger, which is now confirmed in the game.

## [0.2.0] – 2026-12-19

Tablet layout for the cockpit panel.

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1` (unchanged).

### Added

- **Tabs** in the cockpit panel: a tab bar on the left (at the top on narrow screens) with **Overview** (the previous
  page, unchanged), **Flight**, **Quantum**, **Systems** and **Pilot**, plus links to statistics and fullscreen.
  - **Flight:** large speed (km/s during quantum travel), heading with compass needle, altitude, radar altitude,
    vertical speed, G, master mode, landing gear, landed, coupled, hydrogen and boost.
  - **Quantum:** large arrival time while traveling and spool progress while aligning; state, distance left, speed,
    destination, spool, calibration and fuel.
  - **Systems:** large warning panel, power status (power plant, shields, weapons, engines), shield faces, hull.
  - **Pilot:** location, jurisdiction, CrimeStat and the tracked contract.
- Favorites can be shown in tabs with `tab = "flight"` or `tab = ["flight", "quantum"]` in `config/panel.toml`.
  The included favorites are assigned to the tabs.
- The chosen tab is stored per browser and in the address (`…/#flight`).
- Fullscreen button for tablets; `?size` shows the screen size the browser reports.
- Layout sized for a 10.3" Android tablet in landscape; font and button sizes grow with the screen height.

### Known limitations

- The tabs were tested on one Android tablet. iPad and other browsers are untested.
- The panel cannot keep the screen awake, because browsers allow that only over HTTPS. Raise the screen timeout on
  the device instead.
- The limitations of 0.1.0 still apply.

## [0.1.0] – 2026-12-19

First public release (beta).

**Compatible with:** Star Citizen Alpha 5.0.0, SDK release `sc-5.0.4`, schema `sc.game.telemetry.v1`.

### Added

- **Cockpit panel**: web page for a phone, tablet or second computer on the home network. It shows live ship
  status, quantum travel, the warning panel, pilot vitals, location and the tracked contract. Favourite buttons and
  hotkeys trigger game actions, configured in `config/panel.toml`. Self-destruct, eject, emergency exit and "all power
  off" ask for confirmation.
- Device pairing with a 6-digit PIN shown in the terminal, then a cookie valid for one year.
- **Session logger** (`panel --log` or `session record`): balance, tracked contracts with estimated outcome and
  reward, locations, quantum jumps, deaths and CrimeStat. The player name is not stored.
- **Statistics page** (`/stats`): key figures, balance over time, aUEC per hour by session, time by location,
  contract types and a timeline.
- **Performance logger**: FPS, frame times, ping and server FPS per labelled run, with comparison reports.
- Panel interface in English and German, following the browser language, with a DE | EN switch.
- Helpers: `check`, `actions`, `trigger`, `record`, and a mock server with replay for testing without the game.
- Cross-platform `scripts/gen_proto.py` to generate the Python stubs.

### Known limitations

- Tested with the real game on Linux (Proton) only. Windows and macOS hosts are untested.
- The performance logger has only been tested against the mock server.
- Contract outcome and reward are estimates: the API reports neither completion nor reward, and only the tracked
  contract is visible.
- Some favourite status indicators are not yet confirmed in the game, for example "Thrusters".
- The panel uses plain HTTP; use it only on a home network you trust.
- Command-line output is in German.

[Unreleased]: https://github.com/mjochum64/verse-cockpit/compare/v1.2.0...HEAD
[1.2.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v1.2.0
[1.1.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v1.1.0
[1.0.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v1.0.0
[0.5.1]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.5.1
[0.5.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.5.0
[0.4.1]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.4.1
[0.4.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.4.0
[0.3.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.3.0
[0.2.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.2.0
[0.1.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.1.0
