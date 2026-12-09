# Raspberry Pi and service operation

How to operate a release install. To install, see the [README](../README.md#install).

The client has not yet run on a real LED strip. CI installs it without starting it.

## Files

| What | Client | Server |
|---|---|---|
| Folder | `/opt/led-controller/client` | `/opt/led-controller/server` |
| Settings | `config.json` | `config.json` |
| Logs | `logs/info.log`, `logs/error.log` | `logs/info.log`, `logs/error.log` |
| Strip state | `saved_animation.json` | none |
| Installed version | `VERSION` | `VERSION` |
| Previous version | `.previous/` | `.previous/` |
| Unit file | `/etc/systemd/system/led-client.service` | `/etc/systemd/system/led-server.service` |
| Service user | `root` (the LED driver needs it) | `led` |

The server `config.json` can hold the MQTT password. The installer sets it to owner `root`, group `led`, mode `640`. Keep that mode when you edit the file.

The update command is `/usr/local/bin/led-update`. An update keeps `config.json`, `saved_animation.json` and `logs/`. Each unit runs `led-update --recover` before it starts. This undoes an update that a power cut interrupted.

## Status and logs

```bash
systemctl status led-client
journalctl -u led-client -f
```

Use `led-server` for the server. After a change of `config.json`, restart the service:

```bash
sudo systemctl restart led-client
```

A restart restores the saved state. Delete `saved_animation.json` while the service is stopped to start fresh. The newest past schedule event then applies at the next start, so the strip can turn on or off at once.

## Update

```bash
sudo led-update
sudo led-update --version v2.0.0
```

The first command installs the latest release. The second installs the given version. Both update every part that is installed on this machine. Update the server and every Pi to the same version.

- The checksum is verified and the new dependencies are installed before the service stops. A failure in this phase changes nothing.
- A running service is started again. A stopped service stays stopped.
- After the start, the service must stay up for 15 seconds. If it does not, the updater restores the previous version and reports an error.

To install a given version on a new machine, use `sudo bash install.sh client --version v2.0.0` (or `server`).

## Rollback

```bash
sudo led-update --rollback
```

This restores the previous version of only the parts that the last update changed. It works once for each update: the replaced version is deleted. A first install has no previous version.

## Change the service

Each update overwrites the unit files. Do not edit them. Put changes in a systemd drop-in. For example, to set the strip name:

```bash
sudo systemctl edit led-client
```

Enter this, save, and then run `sudo systemctl restart led-client`:

```ini
[Service]
ExecStart=
ExecStart=/opt/led-controller/client/.venv/bin/python main.py --name "Living room"
```

The empty `ExecStart=` removes the original command.

## Move from a cloned install

These steps assume a clone in `/opt/LED-Controller-Websocket`. Use your path if it differs. Read the [upgrade section](../README.md#upgrade-from-the-old-version) of the README too.

1. Stop every client or server that you started by hand.
2. Run the installer ([README](../README.md#install)). It stops an old `led-client` or `led-server` service, saves its unit file with the suffix `.bak` and replaces it. It does not start the new service.
3. Copy your files. On a Pi:

   ```bash
   sudo cp /opt/LED-Controller-Websocket/Client/config.json /opt/led-controller/client/
   sudo cp /opt/LED-Controller-Websocket/Client/saved_animation.json /opt/led-controller/client/
   ```

   Run the second command only if `saved_animation.json` exists.

   On the server:

   ```bash
   sudo cp /opt/LED-Controller-Websocket/Server/config.json /opt/led-controller/server/
   ```

4. If your old unit file had `--name` or other changes, add them as a [drop-in](#change-the-service).
5. Start the service: `sudo systemctl start led-client` or `sudo systemctl start led-server`.

Old logs stay in the clone.

## Publishing a release

- Push a tag of the form `vX.Y.Z`. The CI checks run first. A tag with a suffix, such as `v2.2.0-rc.1`, is published as a pre-release. Tags only move forward. A later patch on an older line would become "latest" and downgrade machines.
- If publishing fails, look at the releases page. Delete a partial release of that tag, then run the failed job again.
