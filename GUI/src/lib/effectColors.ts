import { strings } from '../strings'
import type { EffectSpec, Rgb } from '../types'
import { WARM_WHITE } from './palette'

type Params = Record<string, unknown>

export const colorParams = (prefix: string, [red, green, blue]: Rgb): Params => ({
  [`${prefix}red`]: red,
  [`${prefix}green`]: green,
  [`${prefix}blue`]: blue,
})

export const slotColor = (params: Params, prefix: string): Rgb =>
  [params[`${prefix}red`], params[`${prefix}green`], params[`${prefix}blue`]] as Rgb

export const colorSlots: Record<EffectSpec['color'], { prefix: string; label: string }[]> = {
  none: [],
  list: [],
  one: [{ prefix: '', label: strings.color }],
  two: [
    { prefix: 'from_', label: strings.startColor },
    { prefix: 'to_', label: strings.endColor },
  ],
}

// The server does not publish its color defaults.
const colorDefaults: Record<EffectSpec['color'], Params> = {
  none: {},
  one: colorParams('', WARM_WHITE),
  two: { ...colorParams('from_', WARM_WHITE), ...colorParams('to_', [0, 0, 255]) },
  list: {
    colors: [
      [255, 0, 0],
      [0, 255, 0],
      [0, 0, 255],
    ],
  },
}

export const defaultParams = (effect: EffectSpec): Params => ({
  ...colorDefaults[effect.color],
  ...Object.fromEntries(effect.params.map((param) => [param.name, param.default])),
})

const CHANNEL_MAX = 255
const MIN_COLORS = 2
const MAX_COLORS = 8

const isInt = (value: unknown, min: number, max: number): boolean =>
  Number.isInteger(value) && (value as number) >= min && (value as number) <= max

const isColors = (value: unknown): boolean =>
  Array.isArray(value) &&
  value.length >= MIN_COLORS &&
  value.length <= MAX_COLORS &&
  value.every((rgb) => Array.isArray(rgb) && rgb.length === 3 && rgb.every((channel) => isInt(channel, 0, CHANNEL_MAX)))

/** Only the entries that the effect accepts: the server rejects a whole command for one bad value. */
export function validParams(effect: EffectSpec, params: Params): Params {
  const known = Object.keys(defaultParams(effect))
  return Object.fromEntries(
    Object.entries(params).filter(([key, value]) => {
      if (!known.includes(key)) return false
      if (key === 'colors') return isColors(value)
      const range = effect.params.find(({ name }) => name === key)
      return isInt(value, range?.min ?? 0, range?.max ?? CHANNEL_MAX)
    }),
  )
}
