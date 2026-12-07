import { describe, expect, it } from 'vitest'
import type { EffectSpec } from '../types'
import { validParams } from './effectColors'

const speed = { name: 'speed', min: 1, max: 20, default: 2, label: 'Speed' }
const spec = (color: EffectSpec['color']): EffectSpec => ({ name: 'x', label: 'X', color, params: [speed] })

describe('validParams', () => {
  it('keeps known integers inside their range', () => {
    expect(validParams(spec('one'), { speed: 20, red: 0, green: 255, blue: 7 })).toEqual({ speed: 20, red: 0, green: 255, blue: 7 })
    expect(validParams(spec('one'), { speed: 21, red: -1, green: 256, blue: 1.5, old: 1, from_red: 1 })).toEqual({})
    expect(validParams(spec('none'), { speed: '3', red: 1 })).toEqual({})
    expect(validParams(spec('two'), { from_red: 1, to_blue: 2, red: 3 })).toEqual({ from_red: 1, to_blue: 2 })
  })

  it('keeps a list of 2 to 8 RGB triples', () => {
    const colors = [[0, 0, 0], [255, 255, 255]]
    expect(validParams(spec('list'), { colors })).toEqual({ colors })
    for (const bad of [[[0, 0, 0]], Array(9).fill([0, 0, 0]), [[0, 0], [1, 1, 1]], [[0, 0, 300], [1, 1, 1]], 'red', null]) {
      expect(validParams(spec('list'), { colors: bad })).toEqual({})
    }
  })
})
