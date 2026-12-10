import type { EffectSpec, Rgb } from '../types'
import { defaultParams, slotColor, validParams } from './effectColors'
import { WARM_WHITE } from './palette'

export type Group = 'Moving' | 'Pulsing' | 'Rainbow' | 'Static' | 'Other'
export const GROUPS: Group[] = ['Moving', 'Pulsing', 'Rainbow', 'Static', 'Other']
export const PREVIEW_PIXELS = 30

type Params = Record<string, unknown>
type Draw = (seconds: number, params: Params) => Rgb[]

interface Preview {
  group: Group
  name: string
  description: string
  color: EffectSpec['color']
  params?: EffectSpec['params']
  draw: Draw
}

const N = PREVIEW_PIXELS
const BLACK: Rgb = [0, 0, 0]
const RANDOM_BOUNCE_COLOR: Rgb = [80, 230, 200]

const clamp = (value: number): number => Math.max(0, Math.min(255, Math.floor(value)))
const scale = ([red, green, blue]: Rgb, factor: number): Rgb => [clamp(red * factor), clamp(green * factor), clamp(blue * factor)]
const strip = (pixel: (index: number) => Rgb): Rgb[] => Array.from({ length: N }, (_, index) => pixel(index))
const fill = (color: Rgb): Rgb[] => strip(() => color)
const steps = (seconds: number, perSecond: number): number => Math.floor(seconds * perSecond)

/** Position and direction of a point that runs to the last pixel and back. */
function bounce(step: number): [number, 1 | -1] {
  const phase = step % (2 * N - 2)
  return phase < N ? [phase, 1] : [2 * N - 2 - phase, -1]
}

const noise = (seed: number): number => {
  const value = Math.sin(seed * 12.9898) * 43758.5453
  return value - Math.floor(value)
}

function wheel(position: number): Rgb {
  if (position < 85) return [position * 3, 255 - position * 3, 0]
  if (position < 170) return [255 - (position - 85) * 3, 0, (position - 85) * 3]
  return [0, (position - 170) * 3, 255 - (position - 170) * 3]
}

function customWheel(position: number, colors: Rgb[]): Rgb {
  const scaled = position * colors.length
  const segment = Math.floor(scaled / 256)
  const [from, to] = [colors[segment], colors[(segment + 1) % colors.length]]
  return from.map((channel, i) => clamp(channel + ((to[i] - channel) * (scaled % 256)) / 256)) as Rgb
}

const cycle = (seconds: number, color: (position: number) => Rgb): Rgb[] =>
  strip((i) => color((Math.floor((i * 256) / N) + steps(seconds, 60)) & 255))

// At most 9 steps per second, so that no pixel flashes more than 3 times per second.
const CHASE_STEPS_PER_SECOND = 6

function theaterChase(seconds: number, color: (base: number, round: number) => Rgb): Rgb[] {
  const step = steps(seconds, CHASE_STEPS_PER_SECOND)
  const offset = step % 3
  return strip((i) => (i % 3 === offset ? color(i - offset, Math.floor(step / 3)) : BLACK))
}

const own = (params: Params): Rgb => slotColor(params, '')

function yoyo(seconds: number, params: Params): Rgb[] {
  const [head] = bounce(steps(seconds, 20))
  return strip((i) => (i > head ? BLACK : scale(own(params), Math.max(0.1, 1 - (head - i) / 9))))
}

function scanner(seconds: number, params: Params): Rgb[] {
  const tail = 6
  const [head, direction] = bounce(steps(seconds, 20))
  return strip((i) => {
    const behind = (head - i) * direction
    return behind >= 0 && behind < tail ? scale(own(params), (tail - behind) / tail) : BLACK
  })
}

function fade(seconds: number, params: Params): Rgb[] {
  const [ramp, hold] = [2, 0.5]
  const phase = seconds % (2 * (ramp + hold))
  const back = phase >= ramp + hold
  const part = Math.min(1, (phase % (ramp + hold)) / ramp)
  const amount = back ? 1 - part : part
  const to = slotColor(params, 'to_')
  return fill(slotColor(params, 'from_').map((channel, i) => clamp(channel + (to[i] - channel) * amount)) as Rgb)
}

// The same timing as the strip client, in milliseconds to avoid rounding errors.
function strobe(seconds: number, params: Params): Rgb[] {
  const ms = Math.round(seconds * 1000) % 1000
  return fill(ms < 360 && ms % 120 < 40 ? own(params) : BLACK)
}

const PREVIEWS = new Map<string, Preview>(
  Object.entries<Preview>({
    color_chase: {
      group: 'Moving',
      name: 'Color Chase',
      description: 'A short block of light runs from one end to the other.',
      color: 'one',
      draw: (t, p) => {
        const head = steps(t, 20) % (N + 4)
        return strip((i) => (i <= head && i > head - 4 ? own(p) : BLACK))
      },
    },
    color_wipe: {
      group: 'Moving',
      name: 'Color Wipe',
      description: 'The color fills the strip pixel by pixel, then clears it the same way.',
      color: 'one',
      draw: (t, p) => {
        const step = steps(t, 20) % (2 * N)
        return strip((i) => ((step < N ? i <= step : i > step - N) ? own(p) : BLACK))
      },
    },
    random_bounce: {
      group: 'Moving',
      name: 'Random Bounce',
      description: 'A dot in a random color bounces from end to end.',
      color: 'none',
      draw: (t) => {
        const [head, direction] = bounce(steps(t, 20))
        return strip((i) => (i === head ? RANDOM_BOUNCE_COLOR : i === head - direction ? scale(RANDOM_BOUNCE_COLOR, 0.8) : BLACK))
      },
    },
    color_ripple: {
      group: 'Moving',
      name: 'Ripple',
      description: 'A soft spot of light travels along the strip.',
      color: 'one',
      draw: (t, p) => {
        const center = steps(t, 12) % N
        return strip((i) => scale(own(p), 1 - Math.abs(center - i) / 5))
      },
    },
    scanner_effect: {
      group: 'Moving',
      name: 'Scanner',
      description: 'A dot with a fading tail sweeps back and forth.',
      color: 'one',
      draw: scanner,
    },
    theater_chase: {
      group: 'Moving',
      name: 'Theater Chase',
      description: 'Every third pixel is lit, and the pattern steps along.',
      color: 'one',
      draw: (t, p) => theaterChase(t, () => own(p)),
    },
    yoyo_theater: {
      group: 'Moving',
      name: 'Yoyo',
      description: 'A point runs out and back, with the strip dimly lit behind it.',
      color: 'one',
      draw: yoyo,
    },
    blink: {
      group: 'Pulsing',
      name: 'Blink',
      description: 'The whole strip turns on and off at an even pace.',
      color: 'one',
      draw: (t, p) => fill(steps(t, 2) % 2 ? BLACK : own(p)),
    },
    breathing_effect: {
      group: 'Pulsing',
      name: 'Breathing',
      description: 'The color slowly brightens and dims.',
      color: 'one',
      draw: (t, p) => fill(scale(own(p), 1 - Math.abs((t % 4) / 2 - 1))),
    },
    fade: {
      group: 'Pulsing',
      name: 'Fade',
      description: 'The strip blends from one color to another and back.',
      color: 'two',
      draw: fade,
    },
    sparkle: {
      group: 'Pulsing',
      name: 'Sparkle',
      description: 'Random pixels light up at different brightness, then new ones take their place.',
      color: 'one',
      draw: (t, p) => {
        const round = steps(t, 1.25)
        return strip((i) => (noise(i + round * 97) > 0.7 ? scale(own(p), 0.5 + noise(i * 7 + round)) : BLACK))
      },
    },
    strobe: {
      group: 'Pulsing',
      name: 'Strobe',
      description: 'Three short flashes, then a pause.',
      color: 'one',
      draw: strobe,
    },
    rainbow_bounce: {
      group: 'Rainbow',
      name: 'Bounce',
      description: 'A rainbow slides back and forth.',
      color: 'none',
      draw: (t) => {
        const [shift] = bounce(steps(t, 14))
        return strip((i) => scale(wheel(((i + shift) * 8) & 255), 0.8))
      },
    },
    rainbow_comet: {
      group: 'Rainbow',
      name: 'Comet',
      description: 'A short rainbow comet runs along the strip.',
      color: 'none',
      draw: (t) => {
        const head = steps(t, 12) % N
        return strip((i) => (i <= head && i > head - 4 ? wheel(((2 * head - i) * 8) & 255) : BLACK))
      },
    },
    custom_rainbow_cycle: {
      group: 'Rainbow',
      name: 'Custom Colors',
      description: 'Your own list of colors flows along the strip.',
      color: 'list',
      draw: (t, p) => cycle(t, (position) => customWheel(position, p.colors as Rgb[])),
    },
    rainbow_cycle: {
      group: 'Rainbow',
      name: 'Cycle',
      description: 'The whole rainbow flows along the strip.',
      color: 'none',
      draw: (t) => cycle(t, wheel),
    },
    theater_chase_rainbow: {
      group: 'Rainbow',
      name: 'Theater Chase',
      description: 'Every third pixel is lit, steps along and changes color.',
      color: 'none',
      draw: (t) => theaterChase(t, (base, round) => wheel((base * 8 + round * 16) % 255)),
    },
    ranges: {
      group: 'Static',
      name: 'Ranges',
      description: 'Parts of the strip in their own colors, set from Home Assistant.',
      color: 'none',
      draw: () => strip((i) => (i < 8 ? [0, 255, 0] : i >= 11 && i < 19 ? [255, 90, 0] : i >= 22 ? [255, 0, 0] : BLACK)),
    },
    custom_fill: {
      group: 'Static',
      name: 'Partial Fill',
      description: 'Only the first part of the strip is lit.',
      color: 'one',
      params: [{ name: 'percentage', min: 0, max: 100, default: 50, label: '' }],
      draw: (_, p) => {
        const count = Math.floor((N * (p.percentage as number)) / 100)
        return strip((i) => (i < count ? own(p) : BLACK))
      },
    },
  }),
)

export function effectInfo(effect: EffectSpec): { group: Group; name: string; description: string } {
  const preview = PREVIEWS.get(effect.name)
  if (!preview) return { group: 'Other', name: effect.label, description: '' }
  const { group, name, description } = preview
  return { group, name, description }
}

export function frame(effectName: string, seconds: number, params: Record<string, unknown>): Rgb[] {
  const preview = PREVIEWS.get(effectName)
  if (!preview) return fill(WARM_WHITE)
  const spec: EffectSpec = { name: effectName, label: '', color: preview.color, params: preview.params ?? [] }
  return preview.draw(seconds, { ...defaultParams(spec), ...validParams(spec, params) })
}
