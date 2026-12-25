import { describe, expect, it } from 'vitest'
import { useLatest } from './useLatest'

describe('useLatest', () => {
  it('knows only the newest command of a key as latest, and numbers them in order', () => {
    const begin = useLatest<'power' | 'light'>()
    const first = begin('power')
    const other = begin('light')
    expect(first.isLatest()).toBe(true)
    const second = begin('power')
    expect(first.isLatest()).toBe(false)
    expect(second.isLatest()).toBe(true)
    expect(other.isLatest()).toBe(true)
    expect(second.seq).toBeGreaterThan(first.seq)
  })
})
