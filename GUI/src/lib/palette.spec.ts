import { describe, expect, it } from 'vitest'
import { strings } from '../strings'
import { colorName } from './palette'

describe('colorName', () => {
  it('names a palette color and calls every other color custom', () => {
    expect(colorName([255, 0, 0])).toBe(strings.colorNames.red)
    expect(colorName([255, 147, 41])).toBe(strings.colorNames.warmWhite)
    expect(colorName([1, 2, 3])).toBe(strings.customColor)
  })
})
