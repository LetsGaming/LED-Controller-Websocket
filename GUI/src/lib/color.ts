import type { Rgb } from '../types'

const CHANNEL_MAX = 255

/** Hue in degrees, saturation 0 to 1, always at full value. */
export function hsToRgb(h: number, s: number): Rgb {
  const channel = (offset: number) => {
    const k = (offset + h / 60) % 6
    return Math.round(CHANNEL_MAX * (1 - s * Math.max(0, Math.min(k, 4 - k, 1))))
  }
  return [channel(5), channel(3), channel(1)]
}

export function rgbToHs([r, g, b]: Rgb): { h: number; s: number } {
  const max = Math.max(r, g, b)
  const delta = max - Math.min(r, g, b)
  if (delta === 0) return { h: 0, s: 0 }
  let sector: number
  if (max === r) sector = ((g - b) / delta + 6) % 6
  else if (max === g) sector = (b - r) / delta + 2
  else sector = (r - g) / delta + 4
  return { h: Math.round(sector * 60), s: delta / max }
}

export function brightnessToPercent(value: number): number {
  return value > 0 ? Math.max(1, Math.round((value / CHANNEL_MAX) * 100)) : 0
}

export function percentToBrightness(percent: number): number {
  return Math.round((percent * CHANNEL_MAX) / 100)
}

export const sameColor = (a: Rgb, b: Rgb): boolean => a.every((channel, i) => channel === b[i])

export const cssColor = ([r, g, b]: Rgb): string => `rgb(${r}, ${g}, ${b})`

export const rgbToHex = (rgb: Rgb): string => `#${rgb.map((channel) => channel.toString(16).padStart(2, '0')).join('')}`

export function hexToRgb(hex: string): Rgb {
  const value = parseInt(hex.slice(1), 16)
  return [value >> 16, (value >> 8) & CHANNEL_MAX, value & CHANNEL_MAX]
}
