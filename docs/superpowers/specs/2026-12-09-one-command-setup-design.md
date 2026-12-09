# One-command client setup, and audit follow-ups

## Intent

A person with a clean Raspberry Pi OS and a strip should reach a running strip with one command. Today `install.sh client` stops after the files: it does not install system packages, does not free GPIO 18, does not fill in `config.json` and does not start the service.

## Decisions by the owner

- Settings come from command-line options. Missing values are asked for when a terminal exists.
- A reboot only happens with `--reboot`.
- Remove `http://localhost:5173` from the shipped server `allowed_origins`.
- Stamp the GUI `package.json` version from the release tag.
- Add the two schedule notes to the Client docs.
- Home Assistant removal: document the safe way and add server cleanup.

## The command

```bash
curl -fsSL https://github.com/LetsGaming/LED-Controller-Websocket/releases/latest/download/install.sh \
  | sudo bash -s -- client --server 192.168.2.5 --leds 300 --name living-room --reboot
```

Scope: `install.sh client`. The server install and `led-update` do not change, except that `led-update` keeps working as before.

## Client options (builder's calls where marked)

| Option | Effect |
|---|---|
| `--server HOST` | `websocket.server_address` |
| `--server-port N` | `websocket.server_port` (default from the template, 8888) |
| `--leds N` | `strip.LED_COUNT` |
| `--pin N` | `strip.LED_PIN` (default 18) |
| `--name NAME` | strip name: a systemd drop-in `led-client.service.d/10-name.conf` that sets `--name` (survives updates) |
| `--no-schedule` | `sunset_provider.disable_provider = true` |
| `--reboot` | reboot at the end, only if the boot settings changed |
| `--no-system` | do not use apt, do not change boot settings (builder's call) |

- Values are checked (host not empty, ports and counts are integers in range, name up to 128 characters, no control characters). A bad value stops the installer before anything changes.
- Options are applied to `config.json` whenever they are given, also on a re-run. Questions are asked only on a first install, only for missing values, and only when `/dev/tty` can be read (so they also work when the script is piped from curl). Asked: server address (no default), LED count (template default), name (host name).
- Without a server address (no option, no terminal): keep the template, say so loudly, enable but do not start the service.
- Edit `config.json` with a short Python script, not with sed. Keep the file's owner and mode.

## System preparation (client only, with services, unless `--no-system`)

1. If `python3 -m venv` cannot create an environment and `apt-get` exists: install `python3-venv`.
2. If `pip install` fails for the client: install `build-essential` and `python3-dev` with apt, then try once more. The failure message stays if it fails again.
3. Free GPIO 18: set `dtparam=audio=off` in the boot config (`/boot/firmware/config.txt`, else `/boot/config.txt`; replace an existing `dtparam=audio=on`), keep one backup `config.txt.led-backup`, and add `/etc/modprobe.d/snd-blacklist.conf` with `blacklist snd_bcm2835`. Idempotent. This is from general `rpi_ws281x` knowledge and is untested on hardware (state it in the docs and in the installer output).
4. If step 3 changed anything, a reboot is needed.

Never run any of this for the server part.

## End of the install

- No reboot needed and a server address is known: start the service, wait for it to stay up (existing health check), print the log command.
- Reboot needed, with `--reboot`: enable the service, print one line, reboot (`systemctl reboot`).
- Reboot needed, without `--reboot`: enable the service, do not start it, print "reboot now: sudo reboot".
- If the start fails: print the last log lines. Do not roll back (this is a first install).

## Audit follow-ups

- `Server/config_structure.json`: `allowed_origins` becomes `[]`. Docs updated. Existing installs keep their file.
- `deploy/build-release.sh`: write the version of the tag (without `v`) into the copy of `GUI/package.json` that is built. A test in `deploy/test-build.sh`.
- Client docs: two notes: a typo in `turn_on_time` skips the turn-on and logs an error; deleting `saved_animation.json` makes the newest past schedule event apply at the next start.
- Home assistant cleanup: `DELETE /led/strips/<id>/home-assistant`. It clears the retained discovery, availability and state topics of that strip. 409 `strip_connected` if the strip is connected (it would come back), 503 `mqtt_disabled` without a bridge. The topic ID rules of `ha_mapping.topic_id` apply. Documented in `docs/api.md` and `docs/home-assistant.md`, together with the manual way: delete the device in Home Assistant, then clear the retained topic on the broker.

## Goals and non-goals

- Goal: the command above works on a clean Raspberry Pi OS Lite and the installer is safe to run again.
- Non-goals: server setup in one command, Wi-Fi setup, flashing the card, wiring help beyond the docs, GUI for the cleanup, Raspberry Pi 5.

## Constraints

- The installer runs as root. A failure must not leave a half-changed install, a broken boot config or a stopped service. Boot changes happen last, after the install worked, and are backed up.
- `shellcheck` clean. Tests with stubs (apt, boot config path, modprobe dir, reboot, tty) in `deploy/test-install.sh`, run in CI. Never touch the real `/boot` in tests.
- English, short sentences, no em dashes.

## Testing

Stub-based installer tests (every option, validation failures, prompts through a fake tty, idempotent re-run, audio change and reboot cases, no apt with `--no-system`, config mode kept). Server tests for the cleanup. CI. The full test on a real Pi stays open and is the real strip test.
