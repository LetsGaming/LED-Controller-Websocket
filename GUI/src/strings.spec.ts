import { describe, expect, it } from 'vitest'
import { ApiError } from './api/client'
import { messageFor, strings } from './strings'

const codes = ['invalid_body', 'invalid_args', 'unknown_strip', 'not_found', 'method_not_allowed', 'internal', 'strip_error', 'strip_timeout']

describe('messageFor', () => {
  it('names an unreachable server', () => {
    expect(messageFor(new ApiError('unreachable'))).toContain(strings.serverDown)
  })

  it.each(codes)('has its own text for %s', (code) => {
    const text = messageFor(new ApiError('http', code))
    expect(text).not.toBe(messageFor(new ApiError('http')))
    expect(text).not.toContain(code)
  })

  it.each([undefined, 'new_code', 'toString'])('falls back for the code %s', (code) => {
    expect(messageFor(new ApiError('http', code))).toBe(messageFor(new ApiError('http')))
  })
})
