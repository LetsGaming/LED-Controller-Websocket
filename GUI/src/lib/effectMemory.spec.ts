import { afterEach, describe, expect, it, vi } from 'vitest'
import { loadParams, saveParams } from './effectMemory'

describe('effectMemory', () => {
  afterEach(() => localStorage.clear())

  it('returns what was saved for that strip and effect', () => {
    saveParams('s1', 'blink', { blinking_speed: 4 })
    expect(loadParams('s1', 'blink')).toEqual({ blinking_speed: 4 })
    expect(loadParams('s2', 'blink')).toEqual({})
    expect(loadParams('s1', 'fade')).toEqual({})
  })

  it.each(['{not json', '5', 'null', '[1]'])('gives {} for the entry %s', (entry) => {
    saveParams('s1', 'blink', { blinking_speed: 4 })
    localStorage.setItem(localStorage.key(0) as string, entry)
    expect(loadParams('s1', 'blink')).toEqual({})
  })

  it('survives storage errors', () => {
    const refuse = () => {
      throw new DOMException('denied', 'SecurityError')
    }
    vi.stubGlobal('localStorage', { getItem: refuse, setItem: refuse, clear: () => undefined })
    expect(() => saveParams('s1', 'blink', {})).not.toThrow()
    expect(loadParams('s1', 'blink')).toEqual({})
  })
})
