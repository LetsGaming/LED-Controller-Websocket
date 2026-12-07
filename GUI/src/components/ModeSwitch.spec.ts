import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ModeSwitch from './ModeSwitch.vue'

describe('ModeSwitch', () => {
  it('marks the current mode and asks for the other', async () => {
    const wrapper = mount(ModeSwitch, { props: { modelValue: 'color' } })
    const [color, effects] = wrapper.findAll('button')
    expect([color.text(), effects.text()]).toEqual(['Color', 'Effects'])
    expect(color.attributes('aria-pressed')).toBe('true')
    expect(effects.attributes('aria-pressed')).toBe('false')
    await effects.trigger('click')
    expect(wrapper.emitted('update:modelValue')).toEqual([['effects']])
  })
})
