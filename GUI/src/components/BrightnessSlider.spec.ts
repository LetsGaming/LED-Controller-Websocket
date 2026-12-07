import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import BrightnessSlider from './BrightnessSlider.vue'

const slider = (value: number | null) => {
  const wrapper = mount(BrightnessSlider, { props: { value } })
  const input = wrapper.get('input')
  const drag = async (percent: number) => {
    input.element.value = String(percent)
    await input.trigger('input')
  }
  return { wrapper, input, drag }
}

describe('BrightnessSlider', () => {
  it('shows the brightness as percent', () => {
    const { wrapper, input } = slider(128)
    expect(wrapper.text()).toContain('50%')
    expect(input.element.value).toBe('50')
  })

  it('emits once, on release', async () => {
    const { wrapper, input, drag } = slider(0)
    await input.trigger('pointerdown')
    await drag(40)
    await drag(100)
    expect(wrapper.emitted('commit')).toBeUndefined()
    await input.trigger('pointerup')
    await input.trigger('change')
    expect(wrapper.emitted('commit')).toEqual([[255]])
  })

  it('ignores a new value while dragging and accepts one after', async () => {
    const { wrapper, input, drag } = slider(0)
    await input.trigger('pointerdown')
    await drag(40)
    await wrapper.setProps({ value: 255 })
    expect(input.element.value).toBe('40')
    await input.trigger('change')
    await wrapper.setProps({ value: 128 })
    expect(input.element.value).toBe('50')
  })

  it('takes the newest value when a touch ends without a move', async () => {
    const { wrapper, input } = slider(0)
    await input.trigger('pointerdown')
    await wrapper.setProps({ value: 255 })
    await input.trigger('pointerup')
    expect(input.element.value).toBe('100')
    expect(wrapper.emitted('commit')).toBeUndefined()
  })

  it('drops the drag when the browser cancels the pointer', async () => {
    const { wrapper, input, drag } = slider(128)
    await input.trigger('pointerdown')
    await drag(90)
    await input.trigger('pointercancel')
    expect(input.element.value).toBe('50')
    expect(wrapper.emitted('commit')).toBeUndefined()
  })

  it.each([
    ['pointerup before change', ['pointerup', 'change']],
    ['change before pointerup', ['change', 'pointerup']],
  ])('commits and stays put with %s', async (_, events) => {
    const { wrapper, input, drag } = slider(0)
    await input.trigger('pointerdown')
    await drag(40)
    for (const event of events) await input.trigger(event)
    expect(input.element.value).toBe('40')
    expect(wrapper.emitted('commit')).toEqual([[102]])
    await wrapper.setProps({ value: 255 })
    expect(input.element.value).toBe('100')
  })

  it('follows the strip again after a drag back to the start', async () => {
    const { wrapper, input, drag } = slider(128)
    await input.trigger('pointerdown')
    await drag(90)
    await drag(50)
    await input.trigger('pointerup')
    await wrapper.setProps({ value: 255 })
    expect(input.element.value).toBe('100')
    expect(wrapper.emitted('commit')).toBeUndefined()
  })

  it('commits a held arrow key once, on keyup', async () => {
    const { wrapper, input, drag } = slider(0)
    for (const percent of [1, 2, 3]) {
      await input.trigger('keydown', { key: 'ArrowRight' })
      await drag(percent)
      await input.trigger('change')
    }
    await wrapper.setProps({ value: 255 })
    expect(input.element.value).toBe('3')
    expect(wrapper.emitted('commit')).toBeUndefined()
    await input.trigger('keyup', { key: 'ArrowRight' })
    expect(wrapper.emitted('commit')).toEqual([[8]])
  })

  it('commits a held key when focus leaves before keyup', async () => {
    const { wrapper, input, drag } = slider(0)
    await input.trigger('keydown', { key: 'End' })
    await drag(100)
    await input.trigger('change')
    await input.trigger('blur')
    expect(wrapper.emitted('commit')).toEqual([[255]])
  })

  it('has no figure without a value until it is used', async () => {
    const { wrapper, drag } = slider(null)
    expect(wrapper.text()).not.toContain('%')
    await drag(30)
    expect(wrapper.text()).toContain('30%')
  })
})
