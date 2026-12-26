import { flushPromises } from '@vue/test-utils'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { strings } from '../strings'
import { apiMock, button, effects, mountView, strip, type View } from './fixtures'

const api = vi.hoisted(() => ({}) as ReturnType<typeof import('./fixtures').apiMock>)
const router = vi.hoisted(() => ({ navigate: vi.fn(), push: vi.fn(), back: vi.fn(), canGoBack: vi.fn() }))

vi.mock('../api/strips', () => api)
vi.mock('vue-router', async (original) => ({
  ...(await original<typeof import('vue-router')>()),
  useRoute: () => ({ params: { id: 'a' } }),
}))
vi.mock('@ionic/vue', async (original) => {
  const { onMounted } = await import('vue')
  return {
    ...(await original<typeof import('@ionic/vue')>()),
    onIonViewWillEnter: (hook: () => void) => onMounted(hook),
    onIonViewWillLeave: () => {},
    useIonRouter: () => router,
  }
})

const open = async () => mountView((await import('./StripView.vue')).default)

// The first import compiles the whole view. Inside a test that time would count against the test's limit.
beforeAll(() => import('./StripView.vue'), 60_000)
const failure = async (code = 'strip_timeout') => new (await import('../api/client')).ApiError('http', code)
const press = async (wrapper: View, label: string) => {
  await button(wrapper, label).trigger('click')
  await flushPromises()
}
const slide = async (wrapper: View, label: string, value: number) => {
  const id = wrapper.findAll('label').find((item) => item.text() === label)!.attributes('for')
  const input = wrapper.get<HTMLInputElement>(`[id="${id}"]`)
  input.element.value = String(value)
  await input.trigger('input')
  await input.trigger('change')
  await flushPromises()
}
const slider = (wrapper: View) => wrapper.get<HTMLInputElement>('input[type="range"]').element

describe('StripView', () => {
  beforeEach(() => {
    vi.resetModules()
    Object.assign(api, apiMock())
    router.navigate.mockReset()
    router.back.mockReset()
    router.canGoBack.mockReset()
    api.getStrip.mockResolvedValue(strip('a', 'Desk'))
    api.listStrips.mockResolvedValue([strip('a', 'Desk')])
    api.listEffects.mockResolvedValue(effects)
    api.startEffect.mockImplementation(async (_id: string, effect: string, params: Record<string, unknown>) =>
      strip('a', 'Desk', { effect: effect === 'custom_color' ? null : effect, params }),
    )
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  it('names the running effect in the state text', async () => {
    api.getStrip.mockResolvedValue(strip('a', 'Desk', { effect: 'blink' }))
    api.listStrips.mockResolvedValue([strip('a', 'Desk', { effect: 'blink' })])
    const wrapper = await open()
    expect(wrapper.get('p.state').text()).toBe(strings.onWithEffect(strings.selectedEffect('Pulsing', 'Blink')))
  })

  it('opens on Effects for a strip that runs an effect, and shows the effect once', async () => {
    api.getStrip.mockResolvedValue(strip('a', 'Desk', { effect: 'blink' }))
    api.listStrips.mockResolvedValue([strip('a', 'Desk', { effect: 'blink' })])
    const wrapper = await open()
    expect(button(wrapper, strings.effects).attributes('aria-pressed')).toBe('true')
    expect(wrapper.find('.preview canvas').exists()).toBe(true)
    expect(wrapper.find('.hero canvas').exists()).toBe(false)
    await press(wrapper, strings.color)
    await wrapper.setProps({})
    expect(button(wrapper, strings.color).attributes('aria-pressed')).toBe('true')
  })

  it('keeps the catalogue label of an effect without a preview', async () => {
    api.listEffects.mockResolvedValue([{ name: 'new_thing', label: 'New Thing', color: 'none', params: [] }])
    api.getStrip.mockResolvedValue(strip('a', 'Desk', { effect: 'new_thing' }))
    api.listStrips.mockResolvedValue([strip('a', 'Desk', { effect: 'new_thing' })])
    const wrapper = await open()
    expect(wrapper.get('p.state').text()).toBe(strings.onWithEffect('New Thing'))
  })

  it('reads the strip on open and names it in the only h1', async () => {
    const wrapper = await open()
    expect(api.getStrip).toHaveBeenCalledWith('a')
    expect(wrapper.findAll('h1').map((h1) => h1.text())).toEqual(['Desk'])
    expect(wrapper.text()).toContain(strings.on)
  })

  it('goes back, or home after a reload', async () => {
    const wrapper = await open()
    await press(wrapper, strings.back)
    expect(router.navigate).toHaveBeenCalledWith('/', 'back', 'replace')
    router.canGoBack.mockReturnValue(true)
    await press(wrapper, strings.back)
    expect(router.back).toHaveBeenCalled()
  })

  it('shows Reading and disables every control before the first read', async () => {
    api.getStrip.mockReturnValue(new Promise(() => {}))
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.reading)
    const controls = wrapper.findAll('input, button').filter((item) => item.attributes('aria-label') !== strings.back)
    expect(controls.length).toBeGreaterThan(5)
    expect(controls.every((item) => item.element.matches(':disabled'))).toBe(true)
  })

  it('says that an unknown strip does not respond and keeps a way home', async () => {
    api.getStrip.mockRejectedValue(await failure('unknown_strip'))
    api.listStrips.mockResolvedValue([])
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.notResponding)
    expect(wrapper.text()).toContain(strings.stripNotConnected)
    expect(wrapper.findAll('h1')).toHaveLength(1)
    expect(button(wrapper, strings.back).exists()).toBe(true)
    await press(wrapper, strings.retry)
    expect(api.getStrip).toHaveBeenCalledTimes(2)
  })

  it('says that the server cannot be reached', async () => {
    api.getStrip.mockRejectedValue(await failure())
    api.listStrips.mockRejectedValue(await failure())
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.serverDown)
  })

  it('shows a failed command inline and returns the slider to the strip value', async () => {
    api.setBrightness.mockRejectedValue(await failure())
    const wrapper = await open()
    slider(wrapper).focus()
    await slide(wrapper, strings.brightness, 90)
    expect(wrapper.get('[role="alert"]').text()).toContain('did not answer')
    expect(slider(wrapper).value).toBe('50')
    expect(document.activeElement).toBe(slider(wrapper))
    expect(wrapper.find('ion-toast').exists()).toBe(false)
  })

  it('sends a chosen color as custom_color', async () => {
    const wrapper = await open()
    await press(wrapper, strings.colorNames.blue)
    expect(api.startEffect).toHaveBeenCalledWith('a', 'custom_color', { red: 0, green: 128, blue: 255 })
  })

  it('returns the custom color sliders to the strip color after a failure', async () => {
    api.startEffect.mockRejectedValue(await failure())
    const wrapper = await open()
    await press(wrapper, strings.customColor)
    const hue = () => wrapper.findAll<HTMLInputElement>('input[type="range"]')[1]
    hue().element.value = '200'
    await hue().trigger('input')
    await hue().trigger('change')
    await flushPromises()
    expect(hue().element.value).toBe('0')
  })

  it('starts an effect without values and sends only what changed', async () => {
    const wrapper = await open()
    await press(wrapper, strings.effects)
    expect(wrapper.findAll('.effect').map((item) => item.text())).toEqual(['Blink', 'Fade', 'Custom Colors'])
    await press(wrapper, 'Blink')
    expect(api.startEffect).toHaveBeenLastCalledWith('a', 'blink', {})
    await slide(wrapper, 'Speed', 12)
    expect(api.startEffect).toHaveBeenLastCalledWith('a', 'blink', { speed: 12 })
    await press(wrapper, strings.colorNames.green)
    expect(api.startEffect).toHaveBeenLastCalledWith('a', 'blink', { red: 0, green: 255, blue: 0 })
  })

  it('shows the values that the strip returns', async () => {
    api.startEffect.mockResolvedValue(strip('a', 'Desk', { effect: 'blink', params: { speed: 9 } }))
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    expect(wrapper.findAll<HTMLInputElement>('input[type="range"]')[1].element.value).toBe('9')
  })

  it('takes both colors of a two color effect from swatches', async () => {
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Fade')
    const end = wrapper.findAll('[role="group"]').find((group) => group.attributes('aria-label') === strings.endColor)!
    await end.findAll('button').find((item) => item.attributes('aria-label') === strings.colorNames.red)!.trigger('click')
    await flushPromises()
    expect(api.startEffect).toHaveBeenLastCalledWith('a', 'fade', { to_red: 255, to_green: 0, to_blue: 0 })
  })

  it('shows the running effect, and returns the color list after a failed change', async () => {
    const colors = [[255, 0, 0], [0, 255, 0], [0, 0, 255]]
    api.getStrip.mockResolvedValue(strip('a', 'Desk', { effect: 'custom_rainbow_cycle', params: { colors } }))
    api.startEffect.mockRejectedValue(await failure())
    const wrapper = await open()
    await press(wrapper, strings.effects)
    expect(wrapper.findAll('input[type="color"]')).toHaveLength(3)
    await press(wrapper, strings.addColor)
    expect(wrapper.findAll('input[type="color"]')).toHaveLength(3)
    expect(wrapper.find('[role="alert"]').exists()).toBe(true)
  })

  it('does not mark an effect that failed to start', async () => {
    api.startEffect.mockRejectedValue(await failure())
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    expect(button(wrapper, 'Blink').attributes('aria-pressed')).toBe('false')
  })

  it('shows a failed effect at the end of the panel', async () => {
    api.startEffect.mockRejectedValue(await failure())
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    expect(wrapper.find('.hero').exists()).toBe(false)
    expect(wrapper.get('.panel > .messages:last-child [role="alert"]').text()).toContain('did not answer')
    expect(wrapper.findAll('[role="alert"]')).toHaveLength(1)
  })

  it('offers a retry when the effect list fails', async () => {
    api.listEffects.mockRejectedValueOnce(await failure())
    const wrapper = await open()
    await press(wrapper, strings.effects)
    expect(wrapper.text()).toContain(strings.effectsFailed)
    await press(wrapper, strings.retry)
    expect(wrapper.text()).toContain('Blink')
  })

  it('clears the server message after a successful retry', async () => {
    api.getStrip.mockRejectedValueOnce(await failure())
    api.listStrips.mockRejectedValueOnce(await failure())
    const wrapper = await open()
    expect(wrapper.text()).toContain(strings.serverDown)
    await press(wrapper, strings.retry)
    expect(wrapper.text()).not.toContain(strings.serverDown)
    // The Retry button is gone, and the focus must not fall back to the page.
    expect(document.activeElement?.tagName).toBe('H1')
  })

  const deferred = () => {
    let reject!: (reason: unknown) => void
    const promise = new Promise((_done, fail) => (reject = fail))
    return { promise, reject }
  }

  it('ignores an older brightness failure while a newer command is on the way', async () => {
    const first = deferred()
    api.setBrightness.mockReturnValueOnce(first.promise).mockReturnValueOnce(new Promise(() => {}))
    const wrapper = await open()
    await slide(wrapper, strings.brightness, 20)
    await slide(wrapper, strings.brightness, 80)
    first.reject(await failure())
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(slider(wrapper).value).toBe('80')
  })

  it('ignores an older effect failure while a newer effect is on the way', async () => {
    const first = deferred()
    api.startEffect.mockReturnValueOnce(first.promise).mockReturnValueOnce(new Promise(() => {}))
    const wrapper = await open()
    await press(wrapper, strings.effects)
    await press(wrapper, 'Blink')
    await press(wrapper, 'Fade')
    first.reject(await failure())
    await flushPromises()
    expect(wrapper.find('[role="alert"]').exists()).toBe(false)
    expect(button(wrapper, 'Fade').attributes('aria-pressed')).toBe('true')
  })

  it('keeps the name and values of a strip that leaves the list', async () => {
    const wrapper = await open()
    api.listStrips.mockResolvedValue([])
    const { useStrips } = await import('../state/strips')
    await useStrips().refresh()
    await flushPromises()
    expect(wrapper.get('h1').text()).toBe('Desk')
    expect(wrapper.text()).toContain(strings.notResponding)
    expect(slider(wrapper).value).toBe('50')
    expect(wrapper.find('.preview.muted').exists()).toBe(true)
  })
})

describe('StripView schedule', () => {
  const schedule = { enabled: true, on_at_sunset: false, on_time: '', sunset_offset: 0, off_time: '' }

  beforeEach(() => {
    vi.resetModules()
    Object.assign(api, apiMock())
    api.listEffects.mockResolvedValue(effects)
  })

  afterEach(() => {
    document.body.innerHTML = ''
  })

  const show = (state: Parameters<typeof strip>[2]) => {
    api.getStrip.mockResolvedValue(strip('a', 'Desk', state))
    api.listStrips.mockResolvedValue([strip('a', 'Desk', state)])
    return open()
  }

  it('is hidden for a strip without a schedule', async () => {
    const wrapper = await show({})
    expect(wrapper.text()).not.toContain(strings.schedule)
  })

  it('sends a change to the server', async () => {
    const wrapper = await show({ schedule })
    api.setSchedule.mockResolvedValue(strip('a', 'Desk', { schedule: { ...schedule, enabled: false } }))
    await press(wrapper, strings.scheduleNoTimes)
    await wrapper.get('[role="switch"]').trigger('click')
    await flushPromises()
    expect(api.setSchedule).toHaveBeenLastCalledWith('a', { enabled: false })
    expect(wrapper.get('[role="switch"]').attributes('aria-checked')).toBe('false')
    expect(button(wrapper, strings.scheduleNotInUse).attributes('aria-expanded')).toBe('true')
  })

  it('shows why a change failed', async () => {
    const wrapper = await show({ schedule })
    api.setSchedule.mockRejectedValue(await failure())
    await press(wrapper, strings.scheduleNoTimes)
    await wrapper.get('[role="switch"]').trigger('click')
    await flushPromises()
    expect(wrapper.text()).toContain('The strip did not answer')
    // The settings were built again, and the block must not close over the message.
    expect(wrapper.find('[role="switch"]').exists()).toBe(true)
  })

  it('says why sunset cannot be chosen, above the settings', async () => {
    const wrapper = await show({ schedule })
    api.setSchedule.mockRejectedValue(new (await import('../api/client')).ApiError('http', 'invalid_args'))
    await press(wrapper, strings.scheduleNoTimes)
    await press(wrapper, strings.atSunset)
    const alert = wrapper.get('[role="alert"]')
    expect(alert.text()).toBe(strings.sunsetUnavailable)
    const follows = alert.element.compareDocumentPosition(wrapper.get('[role="switch"]').element)
    expect(follows & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
  })

  it('keeps a half-typed time when a brightness command fails', async () => {
    const wrapper = await show({ schedule: { ...schedule, off_time: '23:00' } })
    api.setBrightness.mockRejectedValue(await failure())
    await press(wrapper, 'Turns off at 23:00')
    const time = wrapper.get<HTMLInputElement>('input[type="time"]')
    time.element.value = '01:00'
    await time.trigger('input')
    await slide(wrapper, strings.brightness, 90)
    expect(wrapper.get<HTMLInputElement>('input[type="time"]').element).toBe(time.element)
    expect(time.element.value).toBe('01:00')
  })
})
