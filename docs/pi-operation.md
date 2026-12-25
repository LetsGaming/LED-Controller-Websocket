# Raspberry Pi and service operation

How to operate a release install. To install, see the [Install guide](install.md).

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

Each update overwrites the unit files. Do not edit them. Put changes in a systemd drop-in. The installer does this for the strip name: `sudo bash install.sh client --name "Living room"` writes `/etc/systemd/system/led-client.service.d/10-name.conf`. To do the same by hand:

```bash
sudo systemctl edit led-client
```

Enter this, save, and then run `sudo systemctl restart led-client`:

```ini
[Service]
Environment="LED_NAME=Living room"
```

The client reads `--name` first, then `LED_NAME`, then the host name. You can also give `--name` in an `ExecStart=` override, but then the drop-in holds a copy of the start command and later releases cannot change it. Use `LED_NAME` instead.

An install from before the one-command setup can have a `10-name.conf` with an `ExecStart=` line. Delete that file, run `sudo systemctl daemon-reload` and run the installer again with `--name`.

## Run the client installer again

```bash
sudo bash install.sh client --leds 144 --pin 18
```

- The options replace those values in `config.json`. All other keys stay. Nothing is asked: questions are only for a first install.
- A version that is already installed is not installed again. The installer only applies the options and the system step.
- A boot setting that is already in place is not changed. The backup `config.txt.led-backup` is kept as it is, so it always holds the file from before the first change.
- `--name` writes the drop-in again. Without `--name`, the drop-in stays.
- A running service is not restarted. The installer prints the command: `sudo systemctl restart led-client`.
- If the boot settings changed in this run, the installer does not start the service. It asks for a reboot (`--reboot` does it, if a server address is known).
- If a boot step fails, the installer warns, does not start the service, does not reboot and exits with an error. Fix the boot settings and run it again.

`sudo led-update` never changes the boot settings, packages or the name, and it takes no client options.

## Undo the system changes

The installer changes three system settings on a strip Pi. None of this is tested on hardware.

1. The boot config (`/boot/firmware/config.txt`, or `/boot/config.txt`): copy the backup back with `sudo cp /boot/firmware/config.txt.led-backup /boot/firmware/config.txt`.
2. `/etc/modprobe.d/snd-blacklist.conf`: delete the line `blacklist snd_bcm2835`, or the file if it holds nothing else.
3. The drop-in `/etc/systemd/system/led-client.service.d/10-name.conf`: delete it, then run `sudo systemctl daemon-reload` and `sudo systemctl restart led-client`.

Reboot after step 1 or 2. Packages that apt installed stay. Run the installer with `--no-system` to keep it away from the boot settings and apt.

## Remove the software

There is no uninstall command. These commands remove what the installer put outside the boot settings. They are not tested on hardware.

```bash
sudo systemctl disable --now led-client led-server
sudo rm -f /etc/systemd/system/led-client.service /etc/systemd/system/led-server.service
sudo rm -rf /etc/systemd/system/led-client.service.d
sudo systemctl daemon-reload
sudo rm -f /usr/local/bin/led-update
sudo rm -rf /opt/led-controller
sudo userdel led
```

A machine with only one part reports the other unit as missing. That is harmless. `/opt/led-controller` holds your `config.json`, with the MQTT password on a server, and the saved state of the strip. Copy what you want to keep first. The user `led` exists only on a server. A unit file with the suffix `.bak` in `/etc/systemd/system` is from an install before this one: delete it too.

## Move from a cloned install

These steps assume a clone in `/opt/LED-Controller-Websocket`. Use your path if it differs. Read the [upgrade notes](upgrading.md) too.

1. Stop every client or server that you started by hand.
2. Run the installer ([Install guide](install.md)). It stops an old `led-client` or `led-server` service, saves its unit file with the suffix `.bak` and replaces it. It does not start the new server. It starts the new client when it knows the server address, so stop the client before you copy files: `sudo systemctl stop led-client`. A running client would write its own state over the copied `saved_animation.json`.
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
