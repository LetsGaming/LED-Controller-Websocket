import { describe, expect, it } from 'vitest'
import type { EffectSpec, Rgb } from '../types'
import { effectInfo, frame, GROUPS, PREVIEW_PIXELS } from './effectPreview'
import { WARM_WHITE } from './palette'

const EFFECT_NAMES: Record<string, string> = {
  color_chase: 'Moving: Color Chase',
  color_wipe: 'Moving: Color Wipe',
  random_bounce: 'Moving: Random Bounce',
  color_ripple: 'Moving: Ripple',
  scanner_effect: 'Moving: Scanner',
  theater_chase: 'Moving: Theater Chase',
  yoyo_theater: 'Moving: Yoyo',
  blink: 'Pulsing: Blink',
  breathing_effect: 'Pulsing: Breathing',
  fade: 'Pulsing: Fade',
  sparkle: 'Pulsing: Sparkle',
  strobe: 'Pulsing: Strobe',
  rainbow_bounce: 'Rainbow: Bounce',
  rainbow_comet: 'Rainbow: Comet',
  custom_rainbow_cycle: 'Rainbow: Custom Colors',
  rainbow_cycle: 'Rainbow: Cycle',
  theater_chase_rainbow: 'Rainbow: Theater Chase',
  custom_fill: 'Static: Partial Fill',
  ranges: 'Static: Ranges',
}
const names = Object.keys(EFFECT_NAMES)
const spec = (name: string): EffectSpec => ({ name, label: `Label ${name}`, color: 'one', params: [] })
const times = (seconds: number) => Array.from({ length: seconds * 100 }, (_, step) => step / 100)
const lit = (pixel: Rgb) => pixel.some((channel) => channel > 0)
const lights = (pixels: Rgb[]) => pixels.filter(lit).length

/** The largest number of off-to-on changes inside any window of one second. */
function flashes(states: boolean[]): number {
  const onsets = states.flatMap((on, step) => (on && step > 0 && !states[step - 1] ? [step] : []))
  return Math.max(0, ...onsets.map((start) => onsets.filter((step) => step >= start && step < start + 100).length))
}

describe('effectInfo', () => {
  it('has the groups in order', () => {
    expect(GROUPS).toEqual(['Moving', 'Pulsing', 'Rainbow', 'Static', 'Other'])
  })

  it('matches the Home Assistant names', () => {
    for (const name of names) {
      const info = effectInfo(spec(name))
      expect(`${info.group}: ${info.name}`).toBe(EFFECT_NAMES[name])
      expect(info.description).not.toBe('')
    }
  })

  it('puts an unknown effect in Other under its catalogue label', () => {
    for (const name of ['new_effect', 'constructor']) {
      expect(effectInfo(spec(name))).toEqual({ group: 'Other', groupName: 'Other', name: `Label ${name}`, description: '' })
    }
  })
})

describe('frame', () => {
  it('returns one valid triple for each pixel', () => {
    for (const name of names) {
      for (const seconds of [0, 0.37, 1.3, 2.9, 7.77, 1234.5]) {
        const pixels = frame(name, seconds, {})
        expect(pixels).toHaveLength(PREVIEW_PIXELS)
        for (const pixel of pixels) {
          expect(pixel).toHaveLength(3)
          expect(pixel.every((channel) => Number.isInteger(channel) && channel >= 0 && channel <= 255)).toBe(true)
        }
      }
    }
  })

  it('changes over time unless the effect is static', () => {
    for (const name of names.filter((name) => name !== 'custom_fill' && name !== 'ranges')) {
      const frames = new Set(times(4).map((seconds) => JSON.stringify(frame(name, seconds, {}))))
      expect(frames.size, name).toBeGreaterThan(1)
    }
  })

  it('never lights a pixel more than three times in one second', () => {
    const params = { speed: 100, sparkle_count: 100 }
    for (const name of names) {
      const frames = times(12).map((seconds) => frame(name, seconds, params))
      for (let pixel = 0; pixel < PREVIEW_PIXELS; pixel++) {
        expect(flashes(frames.map((pixels) => lit(pixels[pixel]))), `${name} ${pixel}`).toBeLessThanOrEqual(3)
      }
    }
  })

  it('shows strobe as three flashes of 40 ms in each second', () => {
    const on = times(2).map((seconds) => lights(frame('strobe', seconds, {})) > 0)
    const expected = [0, 1, 2, 3, 12, 13, 14, 15, 24, 25, 26, 27]
    expect(on.flatMap((value, step) => (value ? [step] : []))).toEqual([...expected, ...expected.map((step) => step + 100)])
    expect(flashes(on)).toBeLessThanOrEqual(3)
    expect(times(2).some((s) => JSON.stringify(frame('blink', s, {})) !== JSON.stringify(frame('strobe', s, {})))).toBe(true)
  })

  it('fades from one colour to the other and back', () => {
    const params = { from_red: 200, from_green: 0, from_blue: 0, to_red: 0, to_green: 0, to_blue: 100 }
    expect(frame('fade', 0, params)[0]).toEqual([200, 0, 0])
    expect(frame('fade', 1, params)[0]).toEqual([100, 0, 50])
    expect(frame('fade', 2.2, params)[0]).toEqual([0, 0, 100])
    expect(frame('fade', 4.7, params)[0]).toEqual([200, 0, 0])
  })

  const red = { red: 255, green: 0, blue: 0 }
  const levels = (name: string, seconds: number) => frame(name, seconds, red).map(([level]) => level)

  it('shows the ripple brightest at its centre', () => {
    const row = levels('color_ripple', 1.25)
    expect(row[15]).toBe(255)
    expect(row[0]).toBe(0)
    expect(row[29]).toBe(0)
  })

  it('fades the yoyo tail behind the head', () => {
    const row = levels('yoyo_theater', 1)
    expect(row[20]).toBe(255)
    expect(row.slice(0, 21)).toEqual([...row.slice(0, 21)].sort((a, b) => a - b))
    expect(row.slice(21).every((level) => level === 0)).toBe(true)
  })

  it('does not wrap the scanner tail', () => {
    expect(lights(frame('scanner_effect', 0, red))).toBe(1)
  })

  it('loops the colour list without a seam', () => {
    const row = frame('custom_rainbow_cycle', 0, {})
    const jumps = row.map((pixel, i) => Math.max(...pixel.map((channel, c) => Math.abs(channel - row.at(i - 1)![c]))))
    expect(Math.max(...jumps)).toBeLessThanOrEqual(40)
  })

  it('uses the chosen colour and falls back for a bad channel', () => {
    expect(frame('blink', 0, { red: 1, green: 2, blue: 3 })[0]).toEqual([1, 2, 3])
    expect(frame('blink', 0, { red: 999 })[0]).toEqual(WARM_WHITE)
  })

  it('fills the given percentage', () => {
    expect(lights(frame('custom_fill', 0, { percentage: 20 }))).toBe(6)
    expect(lights(frame('custom_fill', 0, {}))).toBe(15)
    expect(lights(frame('custom_fill', 0, { percentage: 0 }))).toBe(0)
  })

  it('uses the colour list and falls back to the default list', () => {
    const fallback = frame('custom_rainbow_cycle', 0, {})
    expect(fallback[0]).toEqual([255, 0, 0])
    for (const colors of [undefined, 'red', [[1, 2, 3]], [[0, 0, 300], [1, 1, 1]]]) {
      expect(frame('custom_rainbow_cycle', 0, { colors })).toEqual(fallback)
    }
    expect(frame('custom_rainbow_cycle', 0, { colors: [[9, 9, 9], [9, 9, 9]] })[7]).toEqual([9, 9, 9])
  })

  it('shows a still warm white strip for an unknown effect', () => {
    expect(frame('new_effect', 0, {})).toEqual(Array(PREVIEW_PIXELS).fill(WARM_WHITE))
    expect(frame('new_effect', 3.3, {})).toEqual(frame('new_effect', 0, {}))
  })
})
