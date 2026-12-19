# Changelog

All notable changes to this project are documented here. Versions follow [Semantic Versioning](https://semver.org/);
while the version is `0.x`, the project is in beta and anything may change.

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

[0.1.0]: https://github.com/mjochum64/verse-cockpit/releases/tag/v0.1.0
