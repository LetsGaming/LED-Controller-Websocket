import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ColorBar from './ColorBar.vue'

describe('ColorBar', () => {
  it('shows the reported color and holds no text', () => {
    const wrapper = mount(ColorBar, { props: { rgb: [255, 90, 0] } })
    expect(wrapper.get('.fill').attributes('style')).toContain('rgb(255, 90, 0)')
    expect(wrapper.text()).toBe('')
  })

  it('marks an unknown color by shape', () => {
    const wrapper = mount(ColorBar, { props: { rgb: null } })
    expect(wrapper.find('.fill').exists()).toBe(false)
    expect(wrapper.classes()).toContain('unknown')
  })
})
