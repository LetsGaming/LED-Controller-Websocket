# Home Assistant integration plan (future work)

Tracked in issues #15 and #16.

IDs used below: BUG-001 (#1) bad arguments are saved and stop the client; BUG-004 (#4) equal names evict each other; BUG-006 (#6) failures reported as success; BUG-007 (#7) replies matched by controller only; BUG-009 (#9) arguments have no bounds; BUG-010 (#10) dead clients stay listed; BUG-011 saved state restores wrongly; BUG-012 effects change the user brightness; BUG-014 a disabled sunset provider crashes its thread; CC-001 the animation catalogue is defined several times; DEP-001 (#11) unpinned dependencies and a deprecated websockets API; FO-001 automated tests.

Web facts below come from a research pass on 2026-12-07 against the linked pages. I did not re-check them myself, and nothing was tested against Home Assistant (HA). Project facts are from the code.

## FO-005 (New feature): MQTT discovery bridge in the existing server
**Value** High if you run HA / **Effort** Large / **Risk** Medium (second control path next to the GUI).

Keep the Pi clients, WebSocket protocol and GUI. The server publishes one HA device per controller to an MQTT broker. HA then needs no custom Python code.

## Gaps in the project
The bridge is the smaller part. The server does not know the state of any strip.

| Gap | Today | Needed | Depends on |
|---|---|---|---|
| Stable identity (hardware serial or MAC, never a name or IP) | Controller id is `id(websocket)` and changes on every reconnect (`websocket_server.py:32`). Name is optional and not safely unique | A required, unique, persistent controller id sent by the client | BUG-004 |
| Readable state | Only on/off and brightness can be queried. Colour, effect and parameters cannot | Client reports full state: on, brightness, colour, effect, parameters | BUG-006, BUG-011 |
| Pushed state | Client only answers commands. Changes by its own schedule are never reported (`controller.py:31`) | Client sends a state message after every change, whatever caused it | BUG-007 |
| Availability | Dead Pis stay listed | Keepalive on | BUG-010 |
| One command path | Logic lives in Flask routes (`led.py`) | A service layer that both HTTP and MQTT call | none |
| Validation | None | Argument types and ranges in the catalogue | BUG-001, BUG-009 |
| Catalogue | Names and args only, with drift | Type, range and default per argument, so entities can be generated | CC-001 |
| Brightness | Effects overwrite it | Brightness belongs to the user only | BUG-012 |
| Commands while off | Brightness and animations are rejected while the strip is off | `turn_on` with brightness or effect powers on first | none |

## What Home Assistant can express
- A light has `on`, `brightness` (0 to 255), `rgb_color`, `effect` and `effect_list`. No light property holds speed, tail length, a second colour or a colour list.
- A device that cannot be reached must show `unavailable`. A missing single value is `unknown`.
- Use a light group or area for "All strips". Do not publish a fake "all" device. A group is on if any member is on.

| Animations (19) | In Home Assistant | Needs extra entities for |
|---|---|---|
| white, custom_color | colour, no effect | nothing |
| rainbow_cycle, rainbow_comet, theater_chase_rainbow, rainbow_bounce | effect, brightness only | nothing |
| color_wipe, theater_chase, strobe, color_chase | effect plus colour | nothing |
| blink, sparkle, scanner_effect, yoyo_theater, breathing_effect, color_ripple | effect plus colour | speed, count, tail, duration |
| custom_fill | effect plus colour | percentage |
| fade | effect plus one colour | second colour, steps, speed |
| custom_rainbow_cycle | effect | colour list |

10 of 19 map fully. Store the last parameters of each effect, with defaults, so that an effect starts from its name alone.

## MQTT mapping
| Project | HA |
|---|---|
| Controller | Device (device discovery: `homeassistant/device/<id>/config`) |
| On/off, brightness 0-255, colour | `light`, `schema: json`, `supported_color_modes: ["rgb"]` |
| Animation names | `effect_list` |
| Speed, tail length, fill percent | `number` entities, stored per controller |
| From/to colour, colour list | `text` entities (hex), or one JSON topic |
| Server and Pi online | Two availability topics with `availability_mode: all`; the server one set as last will |

- Republish discovery and state when HA sends `online` on `homeassistant/status`.
- Use `default_entity_id`, not the old `object_id` option.
- HA requires a broker that speaks MQTT 5; Mosquitto is the recommended one. Give it a username and password.
- Parameter entities cannot hide per effect. This is the weak point of the MQTT path. Prototype one effect before you build all of them.

## Schedule
The sunset schedule runs on each Pi. HA has its own sun triggers. Two schedulers will fight. When HA is in control, set `disable_provider: true` (fix BUG-014 first) and use HA automations. Keep the Pi schedule only for setups without HA.

## Alternatives
| Path | Verdict |
|---|---|
| Custom integration (`custom_components`) | Better typed "start animation with parameters" action. Costs a config flow, tests, a server event API and upkeep against HA changes. Only if MQTT parameters prove too clumsy |
| YAML (template light + `rest_command`) | Throwaway. No push, no discovery, YAML per strip |
| Replace with WLED (ESP32 hardware) | Cheapest way to HA and official support. You lose your animations and most of this project |
| Hyperion or LedFx on the Pi | Different purpose, own effects. LedFx has no maintained official HA support |
| Existing rpi_ws281x MQTT projects | The ones found are archived or stale |

## Raspberry Pi 5 risk
Maintainer's hardware: Pi 3, 4 and Zero only, so this does not block the work. The released `rpi-ws281x` package (5.0.0, 2023) does not support Pi 5. Options are a pre-release, the C library's `pi5` branch, or the kernel `ws2812-pio` overlay. This is independent of HA, but a new Pi would hit it. Very new Pi 4 board revisions may also be rejected by the old release (inferred, untested).

## Order of work
1. Fix BUG-001, 004, 006, 010, 011, 012 and add the tests from FO-001.
2. Add the persistent controller id and the pushed state message.
3. Move command logic out of the routes; add types and ranges to the catalogue; pin dependencies and migrate `websockets` (DEP-001).
4. Bridge with light only (on/off, brightness, colour, effect with defaults) and availability.
5. Add parameter entities. Decide here whether MQTT is good enough.

**Out of scope:** authentication for the HTTP API, auto-installation of the broker, per-pixel control from HA.

## Sources
- https://www.home-assistant.io/integrations/mqtt/
- https://www.home-assistant.io/integrations/light.mqtt/
- https://www.home-assistant.io/integrations/light.template/
- https://www.home-assistant.io/integrations/rest_command/
- https://www.home-assistant.io/integrations/sun/
- https://www.home-assistant.io/integrations/wled/
- https://contributors.home-assistant.io/core/entities/light/
- https://contributors.home-assistant.io/marketplace/guides/integrations/
- https://github.com/rpi-ws281x/rpi-ws281x-python/releases
- https://github.com/jgarff/rpi_ws281x/issues/528
- https://developers.home-assistant.io/docs/core/entity/light/
- https://developers.home-assistant.io/docs/core/integration-quality-scale/rules/entity-unavailable
- https://developers.home-assistant.io/docs/entity_registry_index/
- https://www.home-assistant.io/integrations/group/
