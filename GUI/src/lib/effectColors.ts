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
