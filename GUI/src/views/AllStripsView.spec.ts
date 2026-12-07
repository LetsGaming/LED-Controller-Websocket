import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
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
    localStorage.clear()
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

  it('keeps the failures of one command when another one follows', async () => {
    api.allPower.mockResolvedValue(mixed)
    const wrapper = await open()
    await press(wrapper, strings.allOff)
    await slide(wrapper, 40)
    expect(alerts(wrapper)).toHaveLength(2)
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

  it('places the unused brightness in the middle, without a figure', async () => {
    const wrapper = await open()
    const input = wrapper.get<HTMLInputElement>('input[type="range"]')
    expect(input.element.value).toBe('50')
    expect(input.attributes('aria-valuetext')).toBe(strings.notSet)
    expect(wrapper.text()).not.toContain('%')
  })
})
