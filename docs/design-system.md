# Design system

The rules for the web app in `GUI/`. The direction was chosen on 2026-12-07 and is called **Lit object**.

## The idea

A strip list and then one screen per strip, like Govee, in neutral chrome. The light of the strip is the only color on screen, because the strip is the thing you care about. So there are no feature tabs and no accent color (any hue would compete with the strip). The price is that the screen looks austere when everything is off or white.

You should see which strips are on at a glance and change one in two taps. The home screen shows All strips and every strip with its power button. A strip screen shows the name, a preview with power, brightness, the schedule in one line, then Color or Effects.

Two things carry the design: color belongs to the light, and one screen per strip. Everything else stays quiet (system font, Ionic behavior, ionicons, motion only for state and for a running effect).

## Tokens

All of them live in `GUI/src/theme/tokens.css`. No raw color, size, radius, weight, opacity or duration anywhere else (strip colors are data, not tokens). `npm run lint` checks this with `GUI/scripts/design-lint.mjs` and also fails on a token nothing uses.

| Token | Dark | Light | Later in HA | Used for |
|---|---|---|---|---|
| `--led-bg` | `#101214` | `#F4F5F6` | `--primary-background-color` | page |
| `--led-surface` | `#1A1D21` | `#FFFFFF` | `--card-background-color` | strip tile |
| `--led-sunk` | `#262A30` | `#E7E9EC` | `--secondary-background-color` | track, segment |
| `--led-text` | `#F2F4F5` | `#15181B` | `--primary-text-color` | text |
| `--led-muted` | `#A7ADB4` | `#545B63` | `--secondary-text-color` | state text |
| `--led-line` | `#6B737C` | `#7A828B` | `--divider-color` | outlines |
| `--led-fill` | `#E8EAEC` | `#15181B` | `--primary-color` | primary control, slider fill |
| `--led-on-fill` | `#15181B` | `#FFFFFF` | `--text-primary-color` | text on fill |
| `--led-focus` | `#7CB7FF` | `#0B62C4` | | focus ring only |
| `--led-danger` | `#FF8A80` | `#B3261E` | `--error-color` | failure |

Measured contrast (dark / light): text on surface 15.33 / 17.82, muted on surface 7.47 / 6.88, muted on bg 8.30 / 6.30, muted on sunk 6.37 / 5.65, on-fill on fill 14.78 / 17.82, line on surface 3.52 / 3.89, focus on bg 9.01 / 5.41, danger on surface 7.41 / 6.54.

- Space: 4, 8, 16, 24, 32 px (tight 8, related 16, group 32)
- Type: system stack, 13 meta (the floor), 16 body, 20 strip name, 28 brightness figure, weights 400 and 600, reading text at most 60ch
- Radius: 8 controls, 16 tiles, 999 swatches and power
- Depth: surface steps only, no shadows
- Motion: 120 ms press, 200 ms state change, none under reduced motion
- Breakpoint: 768 px, test at 360, 768 and 1280
- Ionic `md` style everywhere, so there is only one rendering to check

## Components

Each has one form.

| Component | Form | Rule |
|---|---|---|
| Strip tile | name, state, preview, power | the only card, never nested. The body opens the strip, the button toggles in place |
| Power button | round, 56 px, icon with a name, `aria-pressed` | filled when on, outlined when off |
| Brightness | full-width slider, 48 px target, percent | sends on release |
| Color bar | the last color the strip reported | outlined, dashed and empty when it reports none. No visible text, the color name is there for screen readers |
| Unlit line | thin line for an off strip | tinted with the color it will have, at `--led-disabled-opacity`. It has its own shape because an empty bar looks like white |
| Mode switch | two segments: Color, Effects | |
| Swatches | 48 px circles in rows of four | the selected one has a ring and a check. Custom color has hue and saturation sliders |
| Effect preview | canvas with 30 pixels, hidden from screen readers | a sketch of the effect, a still frame under reduced motion. Replaces the color bar while an effect runs |
| Selected effect | "Group: Name" and one line | on All strips also a large preview (the strip screen already has one on top). Stays at the top while the list scrolls, except on screens up to 600 px high |
| Effect filter | round chips: All and each group, `aria-pressed` | All shows group headings |
| Effect tile | preview above the name, mark when selected | sorted by name inside a group. Picking one sends no values, the strip uses what it remembers. `white` and `custom_color` are not listed, the Color panel covers them |
| Parameter | named slider with value | only those of the selected effect. A number that means little is worded (the sunset offset) |
| Effect colors | one swatch set, or a start and an end set | |
| Color list | 2 to 8 native color inputs with remove, plus Add color | only for effects that take a list |
| Schedule | heading, a one-line summary that opens the settings in place | closed at first. A summary with times starts with "Turns" so it can't be read as the strip's state, otherwise it reads "Not in use" or "No times set". A failure shows under the summary |
| Switch | pill with a thumb, `role="switch"`, visible label | for one setting. Touch target `--led-target` high |
| Choice row | equal buttons, one filled, `aria-pressed` | Turn on: Never, Time, Sunset. Turn off: Never, Time |
| Section heading | small, muted, strong (`.led-heading`) | the only heading form inside a screen |
| All power | All on and All off, outlined | only on All strips. Afterwards it says how many strips it reached |
| Message | inline under the control, problem and next step | no success toasts. A color or effect failure sticks to the bottom (at most `--led-messages-max`) with its own scroll |

## Layout

| Screen | Order |
|---|---|
| Home | a notice for refused strips (only if any), All strips, then the strips: one column below 768 px, then tiles from 320 px |
| Strip | name and state, preview with power, brightness, schedule, mode, panel |
| Strip, 768 px and up | left: preview, power, brightness, schedule. Right: mode and panel |
| All strips | title, All on and All off, brightness, mode, panel |
| All strips, 768 px and up | left: All on and All off, brightness. Right: mode and panel |

All strips sends one command to every strip and reads no state: the controls show what was last sent from this screen. A failure names each strip that did not take it. The effect color defaults in `lib/effectColors.ts` are a copy of the server's, so controls and previews work before a strip answers.

No side menu. DOM order is visual order. At 360 x 740 the first swatch row is visible without scrolling. The panel opens on Effects when the strip runs an effect and on Color otherwise, until you pick a side. Every screen names itself in the document title, and after a navigation the focus moves to its heading.

## Data states

| State | When | Shows |
|---|---|---|
| Fresh | read in the last 30 s | values |
| Stale | older than 30 s, or the server can't be reached | last values, muted preview, "Updated 2 min ago" |
| Failed | the last read failed | last values, muted preview, "Not responding", Retry (announced once) |
| Empty | the server has no strips | how to connect one |
| Never read | no value yet | "Reading", controls disabled |
| Server down | the list request fails | "Cannot reach the server", Retry, never "no strips" |

The app reads on open, on window focus and every 25 s while visible, so a value is renewed before it gets old. A running read does not mark a young value as stale. A command answer carries the new state, so no extra read follows.

## Words

- **strip**, **All strips**, **Color**, **Effects**, **Brightness**. Power is "On" or "Off". A running effect reads "On, Rainbow: Cycle" (an effect in Other only by its name)
- A switch and a choice row name the setting, the schedule summary says what happens ("Turns on 15 min before sunset, off at 23:30")
- No identifiers, no server messages, no "request completed"
- Controls name their action, errors name the problem and what to do
- English only, all strings in `GUI/src/strings.ts` (effect names too)

## Accessibility

WCAG 2.2 AA. Targets at least 44 px, one `h1` per screen, visible focus ring, no positive `tabindex`, zoom allowed, and state is text or shape, never color alone. `npm run check:a11y` measures this in a browser.

## Not allowed

Decorative gradients, glow, glass, shadows, nested cards, uppercase or letter-spaced labels, arrows in link text, emoji as icons, a second accent color, the focus color as decoration, success toasts, long dashes in visible text.

## Home Assistant

The app keeps HA's model (`on`, `brightness` 0 to 255, `rgb_color`, `effect`) and the tokens map as in the table above. Don't use `ha-*` components. The integration is in [home-assistant.md](home-assistant.md).
