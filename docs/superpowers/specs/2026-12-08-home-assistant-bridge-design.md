# Home Assistant bridge: design

Tracked in issue #16. Replaces the plan in `docs/home-assistant.md`.

## Intent

Control the LED strips from Home Assistant (HA): dashboards, automations, voice. The web GUI, the strip clients and the animations stay.

## Goals

- Each strip appears in HA by itself as one device with one RGB light: on/off, brightness, colour, effect.
- HA shows the real state, also after changes from the web GUI or the strip's own schedule.
- A strip or server that cannot be reached shows `unavailable`.
- An effect starts with the settings last used on that strip.
- A server without MQTT configuration behaves as it does today.

## Non-goals

- Parameter controls in HA (`number`, `text`). Decide after real use of the light.
- HTTP API authentication (#17), MQTT over TLS, broker installation, per-pixel control, Pi 5 support.
- An "All strips" device. Use an HA light group.

## Anti-goals

- A broker problem that slows or stops the web GUI.
- A broker password readable by other users of the host.

## Constraints

- HA OS with the Mosquitto app. HA 2025.10 or newer (`default_entity_id`).
- Server: Python 3.11 or newer, Flask, `StripHub` on its own asyncio thread. MQTT library: `paho-mqtt` 2.2, pinned.
- The production server runs on a shared Pi. Do not test against it without asking.
- The client has never run on a real strip.

## Approaches

| Approach | Trade-off | Verdict |
|---|---|---|
| Bridge module inside the server | Direct access to events and the command path | **Chosen** (#16) |
| Separate bridge process on the HTTP API | Isolated, but the API has no push, so it must poll; one more service to install | Rejected |
| HA custom integration | Typed parameters, but a config flow, a server event API and upkeep | Rejected (#16) |

## Decisions by the owner

- HA setup: HA OS and Mosquitto app.
- A colour pick during a colour effect recolours the effect. For an effect without a colour it switches to solid colour.
- Light only in the first release.
- Effect settings are remembered on the strip client.

## Design

### Server

**`StripHub` listener.** `subscribe(callback)` reports `connected`, `changed` and `disconnected` with the strip dict. `changed` covers pushed states and states in command results. The callback runs on the hub thread and must not block. A connection that replaces another one for the same ID reports no `disconnected`.

**Partial arguments.** `StripService` validates the given effect arguments and forwards only those, for one strip and for all strips. Today it forwards the full set with catalogue defaults, which would override everything the client remembers. The client fills the gaps.

**Mapping module (pure functions).** Strip state to HA payloads, HA command to one `StripService` call, strip ID to topic ID.

**Bridge module.** Owns the paho client (`connect_async`, `loop_start`) and the publishing. Commands run off the paho thread, in order per strip, so a slow strip does not delay another. A failed command is logged and the current state is published again, so HA falls back to the truth.

**Configuration.** New optional section. An absent section or an empty `host` disables the bridge.

```json
"mqtt": {"host": "", "port": 1883, "username": "", "password": "", "base_topic": "ledctl", "discovery_prefix": "homeassistant"}
```

Two servers on one broker need different `base_topic` values.

**Topic ID.** The strip ID if it matches `[A-Za-z0-9_-]+` and is not `server`. Otherwise the cleaned ID plus a short hash of the original.

**Topics.** All published messages are retained. Commands are not.

| Topic | Content |
|---|---|
| `<prefix>/device/ledctl_<id>/config` | Device discovery |
| `<base>/server/availability` | `online`; last will `offline` |
| `<base>/<id>/availability` | `online` or `offline` |
| `<base>/<id>/state` | State JSON |
| `<base>/<id>/set` | Command JSON |

**Discovery.** One `light` component: `schema: json`, `brightness: true`, `supported_color_modes: ["rgb"]`, `effect: true`, `flash: false`, `transition: false`, `availability_mode: all`, `default_entity_id: light.led_<id>` (lowercase, `-` as `_`), `origin.name`. The device name is the strip name, or the ID if the name is empty.

**Effect list.** `off` (solid colour) plus one `Group: Name` entry for each effect (groups `Moving`, `Pulsing`, `Rainbow`, `Static`), sorted, without `white` and `custom_color`.

**State.** Always `state`. `brightness` if above 0. `color_mode: "rgb"` and `color` together, only if the strip reports a colour. `effect` is that name, or `off`.

**Command mapping**, first match wins:

| HA command has | Strip call |
|---|---|
| `state: OFF` | `set_power(false)` |
| `effect` (not `off`) | `start_effect(effect, colour, brightness)` |
| `effect: off` | `start_effect(custom_color, colour, brightness)` |
| `color`, the strip reports a colour effect (also while off) | `start_effect(current effect, colour, brightness)` |
| `color` otherwise | `start_effect(custom_color, colour, brightness)` |
| `brightness` | `set_brightness` |
| `state: ON` only | `set_power(true)` |

In a `start_effect` row, `colour` is the colour from the command, else the strip's current colour, if the effect takes one. For a two-colour effect it sets the first colour. Choosing an effect in HA therefore keeps the visible colour (builder's call, in line with the colour decision).

**Republish and cleanup.**

- On each MQTT connect and on `<prefix>/status` = `online`: publish server availability, then discovery, availability and state of each connected strip.
- The bridge subscribes to `<base>/+/availability`. A retained `online` for a strip that is not connected gets `offline`. The server's own availability topic is excluded. This repairs the values left by a server crash without local storage.
- To remove a retired strip, delete the device in HA. The bridge publishes only connected strips, so it stays removed.

**Installer.** `config.json` of the server becomes owner `root`, group `led`, mode 640, for new and existing installs. `led-update` does not add the `mqtt` section; the docs show it.

### Protocol

Stays version 2, additive: `start_effect` takes an optional `brightness`. The change applies in one step, so no old effect flashes. An old client ignores the field.

`POST /led/strips/<id>/effect` accepts the same optional `brightness`.

### Client

- Remembers the last arguments of each effect in the saved state. The field is optional, so the state file version stays 2.
- `start_effect` merges: catalogue defaults, then remembered arguments, then given arguments.
- A remembered value that no longer validates is dropped.

### GUI

- Remove `effectMemory.ts`. Selecting an effect sends no parameters. A change sends only the changed field.
- One strip: the strip's answer fills the controls.
- "All strips": each strip starts with its own remembered settings. The controls show catalogue defaults, because the strips can differ; only a control you move is sent (builder's call).
- Settings stored in a browser before the update are lost.

### Documentation

Setup: create a login for the server in the Mosquitto app, add the `mqtt` section, restart. Set `disable_provider: true` on strips that HA controls, otherwise two schedulers fight. Update the server and all clients together.

## Testing

- Unit: mapping module, hub listener, partial arguments, client merge and memory.
- Integration: bridge against a real Mosquitto in CI, with the fake strip client.
- Manual before release: HA in Docker or the owner's HA, against a server on the development machine. Check brightness and colour separation, effect `off`, availability after a killed server, recovery after an HA restart, and login with a Mosquitto app user.
- Release gate: one strip on real hardware.

## Left to the builder

Class and function names, the worker model for commands, log wording.
