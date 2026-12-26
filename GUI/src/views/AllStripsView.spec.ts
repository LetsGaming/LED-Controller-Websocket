import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { strings } from '../strings'
import { apiMock, button, effects, mountView, type View } from './fixtures'

const api = vi.hoisted(() => ({}) as ReturnType<typeof import('./fixtures').apiMock>)
const router = vi.hoisted(() => ({ navigate: vi.fn(), push: vi.fn(), back: vi.fn(), canGoBack: vi.fn() }))

vi.mock('../api/strips', () => api)
vi.mock('@ionic/vue', async (original) => ({
  ...(await original<typeof import('@ionic/vue')>()),
  useIonRouter: () => router,
}))

const open = async () => mountView((await import('./AllStripsView.vue')).default)

// The first import compiles the whole view. Inside a test that time would count against the test's limit.
beforeAll(() => import('./AllStripsView.vue'), 60_000)
const press = async (wrapper: View, label: string) => {
  await button(wrapper, label).trigger('click')
  await flushPromises()
}
const ok = [{ id: 'a', name: 'Desk', ok: true, error: null }]
const mixed = [
  ...ok,
  { id: 'b', name: 'Shelf', ok: false, error: { code: 'strip_timeout', message: 'server text' } },
  { id: 'c', name: 'Stairs', ok: false, error: { code: 'strip_error', message: 'server text' } },
]
const alerts = (wrapper: View) => wrapper.findAll('[role="alert"]').map((item) => item.text())

describe('AllStripsView', () => {
  beforeEach(() => {
    vi.resetModules()
    Object.assign(api, apiMock())
    api.listEffects.mockResolvedValue(effects)
    api.allPower.mockResolvedValue(ok)
    api.allBrightness.mockResolvedValue(ok)
    api.allEffect.mockResolvedValue(ok)
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('has one h1, reads no strip and shows no brightness figure', async () => {
    const wrapper = await open()
    expect(wrapper.findAll('h1').map((h1) => h1.text())).toEqual([strings.allStrips])
    expect(wrapper.text()).not.toContain('%')
    expect(api.listStrips).not.toHaveBeenCalled()
    expect(api.getStrip).not.toHaveBeenCalled()
  })

  it('names each strip that failed, and clears that after a success', async () => {
    api.allPower.mockResolvedValueOnce(mixed)
    const wrapper = await open()
    await press(wrapper, strings.allOff)
    expect(api.allPower).toHaveBeenCalledWith(false)
    expect(alerts(wrapper)).toHaveLength(2)
    expect(alerts(wrapper)[0]).toContain('Shelf')
    expect(alerts(wrapper)[1]).toContain('Stairs')
    expect(wrapper.text()).not.toContain('server text')
    await press(wrapper, strings.allOn)
    expect(alerts(wrapper)).toHaveLength(0)
  })

  it('shows one message when the request fails', async () => {
    const { ApiError } = await import('../api/client')
    api.allBrightness.mockRejectedValue(new ApiError('unreachable'))
    const wrapper = await open()
    const input = wrapper.get<HTMLInputElement>('input[type="range"]')
    input.element.value = '40'
    await input.trigger('input')
    await input.trigger('change')
    await flushPromises()
    expect(alerts(wrapper)).toEqual([expect.stringContaining(strings.serverDown)])
    expect(wrapper.text()).not.toContain('%')
  })

  it('says when no strip is connected', async () => {
    api.allPower.mockResolvedValue([])
    const wrapper = await open()
    await press(wrapper, strings.allOn)
    expect(alerts(wrapper)).toEqual([strings.noStrips])
  })

  it('sends a color and keeps the parameters of a started effect', async () => {
    const wrapper = await open()
    await press(wrapper, strings.colorNames.red)
    expect(api.allEffect).toHaveBeenLastCalledWith('custom_color', { red: 255, green: 0, blue: 0 })
    expect(button(wrapper, strings.colorNames.red).attributes('aria-pressed')).toBe('true')
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    expect(button(wrapper, 'Blink').attributes('aria-pressed')).toBe('true')
    expect(wrapper.text()).toContain('Speed')
  })

  const slide = async (wrapper: View, value: number) => {
    const input = wrapper.get<HTMLInputElement>('input[type="range"]')
    input.element.value = String(value)
    await input.trigger('input')
    await input.trigger('change')
    await flushPromises()
  }
  const deferred = () => {
    let resolve!: (value: unknown) => void
    const promise = new Promise((done) => (resolve = done))
    return { promise, resolve }
  }

  it('shows effect failures at the end of the panel', async () => {
    api.allEffect.mockResolvedValue(mixed.slice(1))
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    expect(wrapper.findAll('.panel > .messages:last-child [role="alert"]')).toHaveLength(2)
    expect(alerts(wrapper)).toHaveLength(2)
  })

  it('keeps the failures of one command when another one follows', async () => {
    api.allPower.mockResolvedValue(mixed)
    const wrapper = await open()
    await press(wrapper, strings.allOff)
    await slide(wrapper, 40)
    expect(alerts(wrapper)).toHaveLength(2)
  })

  it('says to how many strips a power command went, and nothing after a failure', async () => {
    const wrapper = await open()
    expect(wrapper.get('.sent').text()).toBe('')
    await press(wrapper, strings.allOff)
    expect(wrapper.get('.sent').text()).toBe(strings.sentTo(1))
    api.allPower.mockResolvedValue(mixed)
    await press(wrapper, strings.allOn)
    expect(wrapper.get('.sent').text()).toBe('')
  })

  it('ignores an older answer that arrives last', async () => {
    const first = deferred()
    const second = deferred()
    api.allBrightness.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const wrapper = await open()
    await slide(wrapper, 20)
    await slide(wrapper, 80)
    second.resolve(ok)
    await flushPromises()
    first.resolve(mixed)
    await flushPromises()
    expect(alerts(wrapper)).toHaveLength(0)
    expect(wrapper.get('output').text()).toBe('80%')
  })

  it('keeps an accepted value on screen when a newer command fails', async () => {
    const first = deferred()
    const second = deferred()
    api.allBrightness.mockReturnValueOnce(first.promise).mockReturnValueOnce(second.promise)
    const wrapper = await open()
    await slide(wrapper, 20)
    await slide(wrapper, 80)
    first.resolve(ok)
    await flushPromises()
    second.resolve([{ id: 'a', name: 'Desk', ok: false, error: { code: 'strip_timeout', message: 'server text' } }])
    await flushPromises()
    expect(alerts(wrapper)).toHaveLength(1)
    expect(wrapper.get('output').text()).toBe('20%')
  })

  it('does not let an older color answer replace a newer one', async () => {
    const first = deferred()
    api.allEffect.mockReturnValueOnce(first.promise)
    const wrapper = await open()
    await press(wrapper, strings.colorNames.red)
    await press(wrapper, strings.colorNames.blue)
    first.resolve(ok)
    await flushPromises()
    expect(button(wrapper, strings.colorNames.blue).attributes('aria-pressed')).toBe('true')
  })

  const speed = (wrapper: View) => wrapper.findAll<HTMLInputElement>('input[type="range"]')[1]
  const slideSpeed = async (wrapper: View, value: number) => {
    speed(wrapper).element.value = String(value)
    await speed(wrapper).trigger('input')
    await speed(wrapper).trigger('change')
    await flushPromises()
  }

  it('starts an effect without values and keeps each change on screen', async () => {
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    expect(api.allEffect).toHaveBeenLastCalledWith('blink', {})
    await slideSpeed(wrapper, 12)
    expect(api.allEffect).toHaveBeenLastCalledWith('blink', { speed: 12 })
    await press(wrapper, strings.colorNames.green)
    expect(api.allEffect).toHaveBeenLastCalledWith('blink', { red: 0, green: 255, blue: 0 })
    expect(speed(wrapper).element.value).toBe('12')
    expect(button(wrapper, strings.colorNames.green).attributes('aria-pressed')).toBe('true')
  })

  it('takes no color from custom_color without one', async () => {
    const wrapper = await open()
    // The effect list does not offer custom_color, so the panel callback is called directly.
    await wrapper.findComponent({ name: 'LightPanel' }).props('run')('custom_color', {})
    await flushPromises()
    expect(wrapper.findComponent({ name: 'Swatches' }).props('rgb')).toBeNull()
  })

  it('places the unused brightness in the middle, without a figure', async () => {
    const wrapper = await open()
    const input = wrapper.get<HTMLInputElement>('input[type="range"]')
    expect(input.element.value).toBe('50')
    expect(input.attributes('aria-valuetext')).toBe(strings.notSet)
    expect(wrapper.text()).not.toContain('%')
  })
})
