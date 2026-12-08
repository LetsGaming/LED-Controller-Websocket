import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { PREVIEW_PIXELS } from '../lib/effectPreview'
import EffectPreview from './EffectPreview.vue'

const context = { fillStyle: '', fillRect: vi.fn() }
const request = vi.fn()
const cancel = vi.fn()
const red = { red: 255, green: 0, blue: 0 }
const props = { effect: 'blink', params: red }
const reducedMotion = (matches: boolean) => vi.stubGlobal('matchMedia', () => ({ matches }))

describe('EffectPreview', () => {
  beforeEach(() => {
    let id = 0
    request.mockReset().mockImplementation(() => ++id)
    cancel.mockReset()
    context.fillRect.mockReset()
    vi.stubGlobal('requestAnimationFrame', request)
    vi.stubGlobal('cancelAnimationFrame', cancel)
    reducedMotion(false)
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(context as never)
  })

  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })

  it('is a canvas that assistive technology ignores', () => {
    const wrapper = mount(EffectPreview, { props })
    expect(wrapper.element.tagName).toBe('CANVAS')
    expect(wrapper.attributes('aria-hidden')).toBe('true')
    wrapper.unmount()
  })

  it('shares one loop and stops it with the last preview', () => {
    const first = mount(EffectPreview, { props })
    const second = mount(EffectPreview, { props })
    expect(request).toHaveBeenCalledTimes(1)
    request.mock.calls[0][0](0)
    expect(context.fillRect).toHaveBeenCalledTimes(2 * (PREVIEW_PIXELS + 1))
    expect(context.fillStyle).toBe('rgb(255, 0, 0)')
    first.unmount()
    expect(cancel).not.toHaveBeenCalled()
    second.unmount()
    expect(cancel).toHaveBeenCalledWith(2)
  })

  it('draws a still frame and schedules no loop with reduced motion', async () => {
    reducedMotion(true)
    const wrapper = mount(EffectPreview, { props })
    expect(context.fillStyle).toBe('rgb(255, 0, 0)')
    await wrapper.setProps({ params: { red: 0, green: 255, blue: 0 } })
    expect(context.fillStyle).toBe('rgb(0, 255, 0)')
    expect(request).not.toHaveBeenCalled()
    wrapper.unmount()
  })

  it('draws nothing without a canvas context', () => {
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue(null)
    reducedMotion(true)
    expect(() => mount(EffectPreview, { props }).unmount()).not.toThrow()
  })
})
