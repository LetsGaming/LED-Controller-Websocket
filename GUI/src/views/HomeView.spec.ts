import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { strings } from '../strings'
import { apiMock, button, effects, mountView, strip } from './fixtures'

const api = vi.hoisted(() => ({}) as ReturnType<typeof import('./fixtures').apiMock>)
const router = vi.hoisted(() => ({ navigate: vi.fn(), push: vi.fn(), back: vi.fn(), canGoBack: vi.fn() }))

vi.mock('../api/strips', () => api)
vi.mock('@ionic/vue', async (original) => {
  const { onMounted } = await import('vue')
  return {
    ...(await original<typeof import('@ionic/vue')>()),
    onIonViewWillEnter: (hook: () => void) => onMounted(hook),
    onIonViewWillLeave: () => {},
    useIonRouter: () => router,
  }
})

const open = async () => mountView((await import('./HomeView.vue')).default)

// The first import compiles the whole view. Inside a test that time would count against the test's limit.
beforeAll(() => import('./HomeView.vue'), 60_000)
const failure = async (kind: 'unreachable' | 'http', code?: string) =>
  new (await import('../api/client')).ApiError(kind, code)

describe('HomeView', () => {
  beforeEach(() => {
    vi.resetModules()
    Object.assign(api, apiMock())
    router.push.mockReset()
    api.listStrips.mockResolvedValue([strip('a', 'Desk'), strip('b', 'Shelf', { on: false })])
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('lists the strips on load, after the All strips row, under one h1', async () => {
    const wrapper = await open()
    expect(api.listStrips).toHaveBeenCalledTimes(1)
    expect(wrapper.findAll('h1')).toHaveLength(1)
    const text = wrapper.text()
    expect(text.indexOf(strings.allStrips)).toBeGreaterThan(-1)
    expect(text.indexOf(strings.allStrips)).toBeLessThan(text.indexOf('Desk'))
    expect(text).toContain('Shelf')
  })

  it('names the running effect of a strip that is on', async () => {
    api.listEffects.mockResolvedValue(effects)
    api.listStrips.mockResolvedValue([
      strip('a', 'Desk', { effect: 'blink' }),
      strip('b', 'Shelf', { on: false, effect: 'fade' }),
      strip('c', 'Door'),
      strip('d', 'Stairs', { effect: 'mystery_effect' }),
    ])
    const wrapper = await open()
    expect(wrapper.findAll('.tile .state').map((item) => item.text())).toEqual([
      strings.onWithEffect(strings.selectedEffect('Pulsing', 'Blink')),
      strings.off,
      strings.on,
      strings.on,
    ])
  })

  it('shows On when the effect list does not load', async () => {
    api.listEffects.mockRejectedValue(new Error('down'))
    api.listStrips.mockResolvedValue([strip('a', 'Desk', { effect: 'blink' })])
    const wrapper = await open()
    expect(wrapper.get('.tile .state').text()).toBe(strings.on)
  })

  it('says that strips were refused, also when no strip is connected', async () => {
    api.listStrips.mockResolvedValue(Object.assign([], { refused: 2 }))
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.refusedStrips(2))
  })

  it('says nothing about refused strips when there are none', async () => {
    const wrapper = await open()
    expect(wrapper.text()).not.toContain('refused')
  })

  it('opens the All strips screen and a strip', async () => {
    const wrapper = await open()
    await button(wrapper, strings.allStrips).trigger('click')
    await wrapper.get('.tile button').trigger('click')
    expect(router.push.mock.calls).toEqual([['/all'], ['/strip/a']])
  })

  it('says that the server cannot be reached and retries', async () => {
    api.listStrips.mockRejectedValue(await failure('unreachable'))
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.serverDown)
    expect(wrapper.text()).not.toContain(strings.noStrips)
    api.listStrips.mockResolvedValue([strip('a', 'Desk')])
    await button(wrapper, strings.retry).trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('Desk')
    expect(wrapper.text()).not.toContain(strings.serverDown)
    // The Retry button is gone, and the focus must not fall back to the page.
    expect(document.activeElement?.tagName).toBe('H1')
  })

  it('says how to connect a strip when there is none', async () => {
    api.listStrips.mockResolvedValue([])
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.noStrips)
    expect(wrapper.text()).not.toContain(strings.allStrips)
    expect(wrapper.findAll('h1')).toHaveLength(1)
  })

  it('shows a failed power command under the tile, without a toast', async () => {
    api.setPower.mockRejectedValue(await failure('http', 'strip_timeout'))
    api.getStrip.mockResolvedValue(strip('a', 'Desk'))
    const wrapper = await open()
    await button(wrapper, strings.power('Desk')).trigger('click')
    await flushPromises()
    const items = wrapper.findAll('li')
    expect(items[0].get('[role="alert"]').text()).toContain('did not answer')
    expect(items[1].find('[role="alert"]').exists()).toBe(false)
    expect(wrapper.find('ion-toast').exists()).toBe(false)
  })

  it('drops the failure of an older power command when a newer one succeeded', async () => {
    let fail!: (error: unknown) => void
    api.setPower
      .mockReturnValueOnce(new Promise((_, reject) => (fail = reject)))
      .mockResolvedValueOnce(strip('a', 'Desk', { on: false }))
    api.getStrip.mockResolvedValue(strip('a', 'Desk', { on: false }))
    const wrapper = await open()
    await button(wrapper, strings.power('Desk')).trigger('click')
    await button(wrapper, strings.power('Desk')).trigger('click')
    await flushPromises()
    fail(await failure('http', 'strip_timeout'))
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('offers a retry under a tile that does not respond', async () => {
    api.setPower.mockRejectedValue(await failure('http', 'strip_timeout'))
    api.getStrip.mockRejectedValueOnce(await failure('http', 'strip_timeout'))
    const wrapper = await open()
    await button(wrapper, strings.power('Desk')).trigger('click')
    await flushPromises()
    api.getStrip.mockResolvedValue(strip('a', 'Desk'))
    await button(wrapper, strings.retry).trigger('click')
    await flushPromises()
    expect(api.getStrip).toHaveBeenCalledTimes(2)
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
  })

  it('asks for the list when a single read fails on retry', async () => {
    api.setPower.mockRejectedValue(await failure('http', 'strip_timeout'))
    api.getStrip.mockRejectedValue(await failure('http', 'unknown_strip'))
    const wrapper = await open()
    await button(wrapper, strings.power('Desk')).trigger('click')
    await flushPromises()
    await button(wrapper, strings.retry).trigger('click')
    await flushPromises()
    expect(api.listStrips).toHaveBeenCalledTimes(2)
  })

  it('says once that the server is gone after a power press, and drops it on recovery', async () => {
    const wrapper = await open()
    api.setPower.mockRejectedValue(await failure('unreachable'))
    api.listStrips.mockRejectedValue(await failure('unreachable'))
    for (let press = 0; press < 2; press++) {
      await button(wrapper, strings.power('Desk')).trigger('click')
      await flushPromises()
      expect(wrapper.text().split(strings.serverDown)).toHaveLength(2)
    }
    api.listStrips.mockResolvedValue([strip('a', 'Desk')])
    await button(wrapper, strings.retry).trigger('click')
    await flushPromises()
    expect(wrapper.text()).not.toContain(strings.serverDown)
  })
})
