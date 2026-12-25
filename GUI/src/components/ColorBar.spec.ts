import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ColorBar from './ColorBar.vue'

describe('ColorBar', () => {
  it('shows the reported color and holds no text', () => {
    const wrapper = mount(ColorBar, { props: { rgb: [255, 90, 0] } })
    expect(wrapper.get('.fill').attributes('style')).toContain('rgb(255, 90, 0)')
    expect(wrapper.text()).toBe('')
  })

  it('names the color for assistive technology, and nothing without a color', () => {
    const wrapper = mount(ColorBar, { props: { rgb: [255, 0, 0], label: 'Red' } })
    expect(wrapper.get('.led-visually-hidden').text()).toBe('Red')
    expect(wrapper.get('.fill').attributes('aria-hidden')).toBe('true')
    expect(mount(ColorBar, { props: { rgb: null, label: 'Red' } }).text()).toBe('')
  })

  it('draws an off strip as a line with a tint of its color, without a fill or a name', () => {
    const wrapper = mount(ColorBar, { props: { rgb: [255, 255, 255], off: true, label: 'White' } })
    expect(wrapper.classes()).toContain('off')
    expect(wrapper.classes()).not.toContain('unknown')
    expect(wrapper.find('.fill').exists()).toBe(false)
    expect(wrapper.get('.line .tint').attributes('style')).toContain('rgb(255, 255, 255)')
    expect(wrapper.text()).toBe('')
    expect(mount(ColorBar, { props: { rgb: null, off: true } }).find('.tint').exists()).toBe(false)
  })

  it('marks an unknown color by shape', () => {
    const wrapper = mount(ColorBar, { props: { rgb: null } })
    expect(wrapper.find('.fill').exists()).toBe(false)
    expect(wrapper.classes()).toContain('unknown')
  })
})
