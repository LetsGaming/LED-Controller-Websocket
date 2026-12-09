# LED-Controller-Websocket: design system

Source of truth for `GUI/`. Direction chosen on 2026-12-07: **A, Lit object**.

## Direction

Govee's flow (strip list, then one screen per strip) in neutral chrome. The strip's own light is the only color. Later target: Home Assistant.

- **Thesis:** the strip is the object. It refuses feature tabs by code category and a brand accent color.
- **Story:** see which strips are on, change one in two taps.
- **First viewport:** home shows All strips and every strip with its power control. A strip screen shows name, preview with power, brightness, then Color or Effects.
- **Risk:** the screen is austere when all strips are off or white.

**Decision budget, two axes:** (1) color belongs to the light only; (2) one screen per strip. Quiet: system font, Ionic behavior, ionicons, motion only for state.

**Replaced defaults:** neutrals are not tinted toward a brand hue and there is no accent hue, because any hue competes with the strip color.

## Tokens

Defined once in `GUI/src/theme/tokens.css`. No raw color, size, radius or duration elsewhere. Strip colors are data, not tokens.

| Token | Dark | Light | HA variable later | Role |
|---|---|---|---|---|
| `--led-bg` | `#101214` | `#F4F5F6` | `--primary-background-color` | page |
| `--led-surface` | `#1A1D21` | `#FFFFFF` | `--card-background-color` | strip tile, sheet |
| `--led-sunk` | `#262A30` | `#E7E9EC` | `--secondary-background-color` | track, segment |
| `--led-text` | `#F2F4F5` | `#15181B` | `--primary-text-color` | text |
| `--led-muted` | `#A7ADB4` | `#545B63` | `--secondary-text-color` | state text |
| `--led-line` | `#6B737C` | `#7A828B` | `--divider-color` | control and swatch outline |
| `--led-fill` | `#E8EAEC` | `#15181B` | `--primary-color` | primary control, slider fill |
| `--led-on-fill` | `#15181B` | `#FFFFFF` | `--text-primary-color` | text on fill |
| `--led-focus` | `#7CB7FF` | `#0B62C4` | none | focus ring only |
| `--led-danger` | `#FF8A80` | `#B3261E` | `--error-color` | failure |

Measured contrast (dark / light): text on surface 15.33 / 17.82; muted on surface 7.47 / 6.88; muted on bg 8.30 / 6.30; muted on sunk 6.37 / 5.65; on-fill on fill 14.78 / 17.82; line on surface 3.52 / 3.89; focus on bg 9.01 / 5.41; danger on surface 7.41 / 6.54.

- **Space:** `4, 8, 16, 24, 32` px. Tight 8, related 16, group 32.
- **Type:** system stack. `13` meta (floor), `16` body, `20` strip name, `28` brightness figure. Weights 400, 600. Reading measure at most 60ch.
- **Radius:** `8` controls, `16` tiles, `999` swatches and power.
- **Depth:** surface steps only. No shadows.
- **Motion:** `120ms` press, `200ms` state change. None under reduced motion.
- **Breakpoint:** `768px`. Test at 360, 768, 1280.
- **Platform style:** Ionic `md` everywhere, so there is one rendering to check.

## Components (one allowed form each)

| Component | Form | Rule |
|---|---|---|
| Strip tile | name, state text, color bar, power button | The only card. The body opens the strip, power toggles in place. Never nested. |
| Power button | round, 56px, icon plus accessible name, `aria-pressed` | Filled when on, outlined when off. |
| Brightness | full-width slider, 48px target, percent figure | Sends on release. |
| Color bar | the color last reported by the strip | Outlined with `--led-line`, dashed and empty when the strip reports no color. Never holds text. |
| Mode switch | two segments: Color, Effects | |
| Swatches | 48px circles, selected has a ring and a check | Custom color: hue and saturation sliders. |
| Effect preview | canvas strip of 30 pixels, hidden from assistive technology | The only color besides the light itself. A sketch of the effect, the one motion that is not a state change. A still frame under reduced motion. |
| Selected effect | large preview, "Group: Name", one description line | Only with a selected effect. Stays at the top with the filter while the list scrolls, except on screens at most 600px high, where it scrolls with the list. |
| Effect filter | round chips: All and each group that has effects, `aria-pressed` | All shows group headings. Groups: Moving, Pulsing, Rainbow, Static, and Other for an unknown effect. |
| Effect tile | preview above the name, selected mark, two or more columns | Sorted by name inside a group. Selecting sends no values: the strip uses the values it remembers for that effect, else the defaults. `white` and `custom_color` are not listed: the Color panel covers them. |
| Parameter | named slider with value | Only the parameters of the selected effect. |
| Effect colors | swatches: one set, or a start and an end set | Defaults are display copies held by the GUI, see below. |
| Color list | 2 to 8 native color inputs, each with a remove button, and Add color | Only for effects that take a list. |
| All power | two outlined buttons: All on, All off | Only on All strips. There is no single shared state to toggle. |
| Message | inline under the control, problem plus next step | No toast for success. A color or effect failure is the last item of the panel and sticks to the bottom of the screen, at most `--led-messages-max` (40vh) high, with its own scroll. |
| Primary button | filled | At most one per view. |

## Layout

| Screen | Family | Order |
|---|---|---|
| Home | tile grid, 1 column below 768, then auto-fit min 320px | All strips row, then strips |
| Strip | type block, one lit feature, control column | name and state, preview with power, brightness, mode, panel |
| Strip, 768 and up | two columns | left: preview, power, brightness; right: mode and panel |
| All strips | control column, no preview | title, All on and All off, brightness, mode, panel |
| All strips, 768 and up | two columns | left: All on and All off, brightness; right: mode and panel |

**All strips** sends one command to every strip. It reads no state: the controls show what was last sent from this screen, and brightness has no figure before the first send. A failure names each strip that did not accept the command.

**Effect color defaults:** `GET /led/effects` publishes parameter defaults but no color defaults. The GUI holds a copy of the server's color defaults in `lib/effectColors.ts`, to show the controls and previews before the strip answers: one color is warm white; start and end are warm white and blue; a list is red, green, blue.

No side menu. DOM order equals visual order. Height budget: at 360x740 the first swatch row is visible without scrolling.

## Data states

Power, brightness, color and effect come from the strip.

| State | When | Shows |
|---|---|---|
| Fresh | read in the last 30 s | values |
| Stale | older, or refresh pending | last values, color bar muted, "Updated 2 min ago" |
| Failed | last read failed | last values, color bar muted, "Not responding", Retry |
| Empty | server answers, no strips | how to connect a strip |
| Never read | no value yet | "Reading", no value, controls disabled |
| Server down | list request fails | "Cannot reach the server", Retry. Never "no strips". |

The effect list loads once. While it loads the Effects panel reads "Reading". If it fails, the panel shows a message with Retry. A strip that runs an effect reads "On" until the list is loaded.

Re-read on open, on window focus, every 30 s while visible, and after each command.

## Copy

- Words: **strip**, **All strips**, **Color**, **Effects**, **Brightness**. Power is "On" or "Off". A strip that is on and runs an effect reads "On, " and the effect label, for example "On, Rainbow: Cycle" (group, colon, name). An effect in the group Other shows only its label. It reads "On" for a plain color, or when the effect list is not loaded or lacks the effect. A long label wraps.
- No identifiers, no server messages, no "request completed".
- Controls name their action. Errors name the problem and the recovery.
- English only. All strings in one module, so a second language is one file.

## Accessibility

WCAG 2.2 AA. Targets at least 44px. One `h1` per screen. Visible focus ring. Skip nothing in tab order; no positive `tabindex`. Zoom allowed. State is text or shape, not color alone.

## Banned

Gradients as decoration, glow, glass, shadows, nested cards, uppercase or letter-spaced labels, arrows in link text, emoji as icons, a second accent color, `--led-focus` as decoration, toasts for success, em and en dashes in visible text.

## Home Assistant readiness

Keep HA's model in the GUI state: `on`, `brightness` 0 to 255, `rgb_color`, `effect`, `available`. Tokens map by the table above. Do not use `ha-*` components. The integration is described in `home-assistant.md`. The stable strip ID comes first (issue #15).
