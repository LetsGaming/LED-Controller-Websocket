import { describe, expect, it, vi } from 'vitest'
import { request } from './client'
import * as api from './strips'

vi.mock('./client', () => ({ request: vi.fn() }))

const reply = (body: unknown) => vi.mocked(request).mockReset().mockResolvedValue(body)

const sent = () => {
  const [path, init] = vi.mocked(request).mock.calls[0]
  return { path, method: init?.method ?? 'GET', body: init?.body ? JSON.parse(init.body as string) : undefined }
}

describe('strip routes', () => {
  it.each([
    ['listStrips', () => api.listStrips(), '/led/strips'],
    ['getStrip', () => api.getStrip('a b/c'), '/led/strips/a%20b%2Fc'],
    ['listEffects', () => api.listEffects(), '/led/effects'],
  ])('%s reads and unwraps data', async (_name, call, path) => {
    reply({ data: 'payload' })
    await expect(call()).resolves.toBe('payload')
    expect(sent()).toEqual({ path, method: 'GET', body: undefined })
  })

  it.each([
    ['setPower', () => api.setPower('s1', false), '/led/strips/s1/power', { on: false }],
    ['setBrightness', () => api.setBrightness('s1', 128), '/led/strips/s1/brightness', { brightness: 128 }],
    ['startEffect', () => api.startEffect('s1', 'blink', { blinking_speed: 3 }), '/led/strips/s1/effect', { effect: 'blink', params: { blinking_speed: 3 } }],
    ['startEffect without params', () => api.startEffect('s1', 'white'), '/led/strips/s1/effect', { effect: 'white' }],
  ])('%s posts and unwraps data', async (_name, call, path, body) => {
    reply({ data: 'payload' })
    await expect(call()).resolves.toBe('payload')
    expect(sent()).toEqual({ path, method: 'POST', body })
  })

  it.each([
    ['allPower', () => api.allPower(true), '/led/all/set_online_state', { online: true }],
    ['allBrightness', () => api.allBrightness(10), '/led/all/set_brightness', { brightness: 10 }],
    ['allEffect', () => api.allEffect('fade', { steps: 5 }), '/led/all/fade', { steps: 5 }],
    ['allEffect without params', () => api.allEffect('white'), '/led/all/white', {}],
  ])('%s posts and unwraps results', async (_name, call, path, body) => {
    reply({ results: 'each' })
    await expect(call()).resolves.toBe('each')
    expect(sent()).toEqual({ path, method: 'POST', body })
  })
})
