import { describe, expect, it } from 'vitest'
import { buildBaseUrl } from './baseUrl'

describe('buildBaseUrl', () => {
  it('appends a positive port', () => {
    expect(buildBaseUrl('http://pi', 5000)).toBe('http://pi:5000')
  })

  it('omits a missing port or a port of 0 or less', () => {
    expect(buildBaseUrl('http://pi', -1)).toBe('http://pi')
    expect(buildBaseUrl('http://pi', 0)).toBe('http://pi')
    expect(buildBaseUrl('http://pi')).toBe('http://pi')
  })

  it('drops a trailing slash', () => {
    expect(buildBaseUrl('http://pi/', 5000)).toBe('http://pi:5000')
  })
})
