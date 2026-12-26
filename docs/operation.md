# Operation

How to run a release install: update, roll back, logs and problems. To install, see [Install](install.md).

## Where things are

| | Strip | Server |
|---|---|---|
| Folder | `/opt/led-controller/client` | `/opt/led-controller/server` |
| Settings | `config.json` | `config.json` |
| Logs | `logs/info.log`, `logs/error.log` | `logs/info.log`, `logs/error.log` |
| Saved state | `saved_animation.json` | none |
| Service | `led-client` (runs as root, the LED driver needs it) | `led-server` (runs as `led`, can only write its logs) |

Logs are kept at 10 MB per file with 5 older ones.

## Status and logs

```bash
systemctl status led-client
journalctl -u led-client -f
```

Use `led-server` for the server.

## Update

```bash
sudo led-update
sudo led-update --version v3.0.0
```

This updates every part installed on the machine and keeps your settings, logs and saved state. Keep the server and all strips on the same version.

- Downloads are checked and the Python packages installed before the service stops, so a failure up to there changes nothing.
- A running service is started again and must stay up for 15 seconds. If it doesn't, the previous version comes back.
- `led-update` never changes boot settings, apt packages or the strip name, and takes no strip options.
- If an update is cut off (power cut, closed terminal), the next start or the next `led-update` repairs it.

## Roll back

```bash
sudo led-update --rollback
```

Restores the previous version of what the last update changed. That works once per update.

## Change the service

Don't edit the unit files, the next update overwrites them. Use a drop-in:

```bash
sudo systemctl edit led-client
```

```ini
[Service]
Environment="LED_NAME=Living room"
```

Then `sudo systemctl restart led-client`. The installer writes exactly this for `--name`. The client takes the name from `--name`, then from `LED_NAME`, then from the host name.

## Start fresh

Stop the service, delete `saved_animation.json` and start it again. The last schedule time that already passed applies right away, so the strip may turn on or off at once.

## Problems

Start with the log: `journalctl -u led-client -n 50 --no-pager`. A crash shows up as "Fatal error", and because the service restarts after 5 seconds you see it over and over until it is fixed.

| What you see | Cause and fix |
|---|---|
| The strip does not show up, the log says it was refused | the strip key is missing or wrong. Run `sudo led-update --strip-command` on the server and run the printed command on the strip Pi |
| The web app says a strip was refused | same as above |
| The strip runs but the server shows nothing | wrong `server_address` or `server_port`, server down, or a firewall blocks port 8888 |
| The installer did not start the service | no server address set, or a reboot is needed |
| "Fatal error" with `KeyError` or a JSON error | `config.json` is broken or misses a key. Compare with `config_structure.json` |
| "Fatal error" about `strip_id` | see [websocket settings](configuration.md#websocket) |
| Strip stays dark, no error | wiring, common ground, power. Check `LED_PIN` and `LED_COUNT`, and that the onboard audio is off (needs a reboot) |
| Flicker or wrong colors | usually level shifter, resistor, ground or power ([Wiring](wiring.md#common-mistakes)), or audio still on |
| Wrong name | set it with `--name` and restart |
| A config change does nothing | restart the service |
| pip fails on `rpi_ws281x` | `sudo apt install build-essential python3-dev`, then run the installer again |

## Upgrade notes

### To 3.0: strips need the key

The server only accepts strips that send its key.

1. Update the server: `sudo led-update`. It creates the key when it starts.
2. Print the command: `sudo led-update --strip-command`.
3. Run that command on every strip Pi. It updates the strip and stores the key.

If step 3 asks for a reboot, run `sudo reboot`. Until step 3 a strip is offline (the light itself and its schedule keep running). If you set up a strip Pi with `--no-system`, add it to the command. The command holds the server's IP address, so change it if you use a host name.

### From 2.2 or older: one speed setting

`speed` (1 to 100) replaced `blinking_speed`, `scan_speed`, `yoyo_speed`, `breathing_duration`, `ripple_speed` and `fading_speed`. Change scripts that send the old names, because the server rejects them.

### From 1.x

Old and new parts don't work together, so update everything at once. Install from a release as in [Install](install.md). Stop the services first, otherwise a running client overwrites the copied state. Then copy your old settings:

```bash
sudo cp /opt/LED-Controller-Websocket/Client/config.json /opt/led-controller/client/
sudo cp /opt/LED-Controller-Websocket/Client/saved_animation.json /opt/led-controller/client/
sudo cp /opt/LED-Controller-Websocket/Server/config.json /opt/led-controller/server/
```

Start the services again. The copied files have no strip key, so run `sudo led-update --strip-command` on the server and run the printed command on every strip Pi.

If `/etc/systemd/system/led-client.service.d/10-name.conf` has an `ExecStart=` line, delete the file, run `sudo systemctl daemon-reload` and run the installer again with `--name`.

Compare each `config.json` with its `config_structure.json`: `websocket.allow_duplicate_names` is gone and `websocket.strip_id` is new. The Android app was removed in 2.8, use the web app in the phone's browser.
