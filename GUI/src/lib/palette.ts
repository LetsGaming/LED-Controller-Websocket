import { strings } from '../strings'
import type { Rgb } from '../types'
import { sameColor } from './color'

export const WARM_WHITE: Rgb = [255, 147, 41]

export const SWATCHES: { rgb: Rgb; label: string }[] = [
  { rgb: WARM_WHITE, label: strings.colorNames.warmWhite },
  { rgb: [255, 255, 255], label: strings.colorNames.white },
  { rgb: [255, 0, 0], label: strings.colorNames.red },
  { rgb: [255, 90, 0], label: strings.colorNames.orange },
  { rgb: [255, 200, 0], label: strings.colorNames.yellow },
  { rgb: [0, 255, 0], label: strings.colorNames.green },
  { rgb: [0, 128, 255], label: strings.colorNames.blue },
  { rgb: [160, 0, 255], label: strings.colorNames.purple },
]

export const colorName = (rgb: Rgb): string =>
  SWATCHES.find((swatch) => sameColor(swatch.rgb, rgb))?.label ?? strings.customColor
