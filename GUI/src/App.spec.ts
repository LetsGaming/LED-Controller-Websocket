import { flushPromises, mount } from '@vue/test-utils'
import { IonicVue } from '@ionic/vue'
import { afterEach, describe, expect, it, vi } from 'vitest'
import App from './App.vue'
import router from './router'

const api = vi.hoisted(() => ({
  listStrips: vi.fn(async () => []),
  getStrip: vi.fn(async () => ({ id: 'a', name: 'Desk', state: { on: true, brightness: 1, rgb_color: null, effect: null, params: {} } })),
  listEffects: vi.fn(async () => []),
}))
vi.mock('./api/strips', () => api)

describe('App', () => {
  afterEach(() => vi.useRealTimers())

  it('reads and polls while a view is open, and stops after it', async () => {
    vi.useFakeTimers({ toFake: ['setInterval', 'clearInterval'] })
    router.push('/')
    await router.isReady()
    mount(App, { attachTo: document.body, global: { plugins: [[IonicVue, { mode: 'md', animated: false }], router] } })
    await vi.waitFor(() => expect(api.listStrips).toHaveBeenCalledTimes(1))
    await vi.advanceTimersByTimeAsync(30_000)
    expect(api.listStrips).toHaveBeenCalledTimes(2)

    await router.push('/all')
    await vi.waitFor(() => expect(document.body.textContent).toContain('All on'))
    await new Promise((resolve) => setTimeout(resolve, 100))
    await flushPromises()
    await vi.advanceTimersByTimeAsync(90_000)
    expect(api.listStrips).toHaveBeenCalledTimes(2)

    await router.push('/strip/a')
    await vi.waitFor(() => expect(api.getStrip).toHaveBeenCalledWith('a'))
    await vi.advanceTimersByTimeAsync(30_000)
    expect(api.listStrips).toHaveBeenCalledTimes(3)
  })
})
