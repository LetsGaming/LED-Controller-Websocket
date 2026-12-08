# Effect previews in the web GUI, and a real Strobe

## Intent

The effect list does not show what an effect does, and an effect is hard to find. Fix this in the web GUI. A Home Assistant card is decided later.

## Approaches

| Approach | Trade-off | Verdict |
|---|---|---|
| A: grouped tile grid | Everything visible, small previews | Not chosen |
| B: wide rows | Motion easy to read, much scrolling | Not chosen |
| C: large preview, group filter, tile grid | Shows the chosen effect well, finds effects fast | **Chosen by the owner** |

Previews are drawn in the browser. The alternative, recording the real strip, needs hardware and new files for each change.

## Layout (strip screen and "All strips", Effects mode)

1. Large preview of the selected effect, its group and name, one line that says what it does. It stays visible while the list scrolls. Without a selected effect there is no large preview.
2. Filter: `All`, `Moving`, `Pulsing`, `Rainbow`, `Static`. `All` shows group headings.
3. Two or more columns of tiles, each with a small preview and a name. Sorted by name inside a group.
4. The parameter controls of the selected effect, as today.

Names and groups are the same as in Home Assistant.

## Previews

- One pure function per effect: time and colours give the pixel colours. About 30 pixels.
- They use the shown colour, both colours of Fade, the colour list, and the fill percentage. Speeds are not reproduced (builder's call).
- Previews are sketches. They can differ from the real strip.
- Reduced motion: one still frame.
- An effect that the GUI does not know goes to the group `Other` with a plain preview.
- Group, name and description live in the GUI. They repeat the group names of the server's Home Assistant mapping.
- Design system: colour belongs to the light only, so previews are the only colour.

## Strobe

Three short flashes (40 ms on, 80 ms off), then a pause until the second ends. It differs clearly from Blink and stays at three flashes per second, the WCAG limit for flashing content (builder's call, for people with photosensitive epilepsy). The preview shows the same pattern. Only the strip client changes. Name and arguments stay.

## Goals and non-goals

- Goal: a person can tell the effects apart without trying them.
- Non-goals: HA card, search field, new effects, other effects' behaviour.

## Release

Part of the same release as the Home Assistant bridge, on the same branch. The real strip test also covers Strobe.

## Testing

Unit tests for the preview functions (length, valid colours, an effect differs over time), the filter and the selection, and the Strobe timing in the client. A check in a real browser at 360, 768 and 1280 px, dark and light.
