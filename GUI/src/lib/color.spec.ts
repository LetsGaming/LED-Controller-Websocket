import { describe, expect, it } from 'vitest'
import { brightnessToPercent, hsToRgb, percentToBrightness, rgbToHs } from './color'

describe('hsToRgb', () => {
  it.each([
    [0, 1, [255, 0, 0]],
    [120, 1, [0, 255, 0]],
    [240, 1, [0, 0, 255]],
    [360, 1, [255, 0, 0]],
    [200, 0, [255, 255, 255]],
    [30, 0.5, [255, 191, 128]],
  ])('converts hue %d and saturation %d', (h, s, rgb) => {
    expect(hsToRgb(h, s)).toEqual(rgb)
  })
})

describe('rgbToHs', () => {
  it.each([
    [[255, 0, 0], 0, 1],
    [[0, 255, 0], 120, 1],
    [[0, 0, 255], 240, 1],
    [[255, 0, 255], 300, 1],
    [[255, 255, 255], 0, 0],
    [[0, 0, 0], 0, 0],
  ] as const)('converts %j', (rgb, h, s) => {
    expect(rgbToHs([...rgb])).toEqual({ h, s })
  })
})

describe('brightness', () => {
  it('maps the byte range to percent', () => {
    expect(brightnessToPercent(255)).toBe(100)
    expect(brightnessToPercent(128)).toBe(50)
    expect(brightnessToPercent(0)).toBe(0)
  })

  it('never shows 0 for a lit strip', () => {
    expect(brightnessToPercent(1)).toBe(1)
  })

  it('maps percent to the byte range', () => {
    expect(percentToBrightness(0)).toBe(0)
    expect(percentToBrightness(1)).toBe(3)
    expect(percentToBrightness(100)).toBe(255)
  })
})
