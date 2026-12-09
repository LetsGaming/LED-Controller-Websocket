# Upgrade from the old version

## From 2.2 or earlier: effect speed

Update the server and every Pi at the same time.

- One setting `speed` (1 to 100) replaces `blinking_speed`, `scan_speed`, `yoyo_speed`, `breathing_duration`, `ripple_speed` and `fading_speed`. Change automations and scripts that send the old names, because the server rejects them.
- Saved speed values start again at the default. The saved effect and colour stay.

## From before version 2.0

The protocol and the HTTP API changed. Old and new parts do not work together. Update the server and every Pi at the same time.

To move from a cloned install to a release install, follow [Move from a cloned install](pi-operation.md#move-from-a-cloned-install). Then compare each `config.json` with its `config_structure.json`:

- `websocket.allow_duplicate_names` (server) is gone. Strips are told apart by ID, so equal names are allowed.
- `websocket.strip_id` (client) is new and optional.
- Check `api.allowed_origins` (server). Only a GUI on another web address needs an entry.
- If you run the GUI from a clone, set `server.port` in `GUI/config.json` to `5000` (the old template had `-1`).

What happens on a Pi:

- `saved_animation.json` is converted on the first start. A saved effect with values outside the new ranges is dropped, and the strip shows the default colour.
- With the schedule enabled, the Pi applies the last past schedule time on its first start. The strip can turn on or off at once.

The Android app ID is now `io.github.letsgaming.ledcontroller`. Android treats it as a new app. Remove the old one.

The Android build is untested and probably blocked: the app is served with the `https` scheme, and the API uses `http`.
