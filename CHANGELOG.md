# Changelog

All notable changes to this project are documented in this file.
The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/).

## [Unreleased]

## [3.0.0] - 2026-12-26

Strips now need a key. Update the server with `sudo led-update`, print the command with `sudo led-update --strip-command`, and run it on every strip Pi. Until then a strip is offline.

### Added

- A strip key. The server creates it, and only strips that send it are accepted.
- `sudo led-update --strip-command` prints the one command that adds a new strip or updates an existing one.
- The `--key` option of the installer.
- The web app says how many strips were refused.
- `GET /led/strips` returns `refused`.

### Changed

- The documentation is rewritten. `pi-operation.md` and `upgrading.md` became `operation.md`, `wiring-parts.md` is part of `wiring.md`, and all settings are in `configuration.md`.

### Fixed

- Choosing Sunset on a strip that may not look up its location now says why it is refused.

## [2.9.0] - 2026-12-26

Update the server with `sudo led-update` on the server, and each strip with `sudo led-update` on its Pi.

### Added

- The strip screen and the strip tiles show the running effect.
- A strip setting, `sunset_provider.allow_lookups`. With `false`, the Pi never asks a service for its location.
- All on and All off say how many strips they reached.

### Changed

- The schedule is one line under the brightness that opens in place, with a switch named "Use the schedule".
- A strip that is off shows as a thin line in its color.
- A strip that runs an effect opens on the Effects tab.
- A value counts as old only after 30 seconds, so the screen no longer dims at every refresh.
- The Yoyo effect takes the same time for a round trip on every strip length. Short strips are now much faster.
- At most 64 strips connect to the server, 8 from one address, and at most 64 are published to Home Assistant until one is removed.
- The server service may write only its logs.
- The indirect Python packages are pinned.

### Fixed

- `led-update` builds the Python environment again when it lost its packages, for example after an operating system upgrade.
- An update that ended before its health check is checked by the next run.
- A failed sunset lookup waits 15 minutes before the next try.
- The web app keeps an accepted command on screen, and no longer shows the failure of an older one.
- The custom color picker no longer shows red for a strip that reports no color.
- Each screen has its own page title and moves the keyboard focus to its heading.
