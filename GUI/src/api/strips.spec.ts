import { describe, expect, it, vi } from 'vitest'
import { request } from './client'
import * as api from './strips'

vi.mock('./client', async (original) => ({
  ...(await original<typeof import('./client')>()),
  request: vi.fn(),
}))

const reply = (body: unknown) => vi.mocked(request).mockReset().mockResolvedValue(body)

const strip = { id: 's1', name: 'Desk', state: {} }

const sent = () => {
  const [path, init] = vi.mocked(request).mock.calls[0]
  return { path, method: init?.method ?? 'GET', body: init?.body ? JSON.parse(init.body as string) : undefined }
}

describe('strip routes', () => {
  it.each([
    ['listStrips', () => api.listStrips(), '/led/strips', [strip]],
    ['getStrip', () => api.getStrip('a b/c'), '/led/strips/a%20b%2Fc', strip],
    ['listEffects', () => api.listEffects(), '/led/effects', []],
  ])('%s reads and unwraps data', async (_name, call, path, data) => {
    reply({ data })
    await expect(call()).resolves.toBe(data)
    expect(sent()).toEqual({ path, method: 'GET', body: undefined })
  })

  it.each([
    ['setPower', () => api.setPower('s1', false), '/led/strips/s1/power', { on: false }],
    ['setBrightness', () => api.setBrightness('s1', 128), '/led/strips/s1/brightness', { brightness: 128 }],
    ['startEffect', () => api.startEffect('s1', 'blink', { blinking_speed: 3 }), '/led/strips/s1/effect', { effect: 'blink', params: { blinking_speed: 3 } }],
    ['startEffect without params', () => api.startEffect('s1', 'white'), '/led/strips/s1/effect', { effect: 'white' }],
  ])('%s posts and unwraps data', async (_name, call, path, body) => {
    reply({ data: strip })
    await expect(call()).resolves.toBe(strip)
    expect(sent()).toEqual({ path, method: 'POST', body })
  })

  it.each([
    ['allPower', () => api.allPower(true), '/led/all/set_online_state', { online: true }],
    ['allBrightness', () => api.allBrightness(10), '/led/all/set_brightness', { brightness: 10 }],
    ['allEffect', () => api.allEffect('fade', { steps: 5 }), '/led/all/fade', { steps: 5 }],
    ['allEffect without params', () => api.allEffect('white'), '/led/all/white', {}],
  ])('%s posts and unwraps results', async (_name, call, path, body) => {
    const results: unknown[] = []
    reply({ results })
    await expect(call()).resolves.toBe(results)
    expect(sent()).toEqual({ path, method: 'POST', body })
  })

  it.each([
    ['listStrips', () => api.listStrips()],
    ['getStrip', () => api.getStrip('s1')],
    ['listEffects', () => api.listEffects()],
    ['setPower', () => api.setPower('s1', true)],
    ['allPower', () => api.allPower(true)],
  ])('%s rejects a wrong-shaped body', async (_name, call) => {
    for (const body of [null, {}, [], 'text', { data: null, results: null }, { data: 'x', results: {} }]) {
      reply(body)
      await expect(call()).rejects.toMatchObject({ name: 'ApiError', kind: 'http' })
    }
  })
})
