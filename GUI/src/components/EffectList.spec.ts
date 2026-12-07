import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { EffectSpec } from '../types'
import EffectList from './EffectList.vue'

const effects: EffectSpec[] = [
  { name: 'color_chase', label: 'Color Chase', color: 'one', params: [] },
  { name: 'rainbow_cycle', label: 'Rainbow Cycle', color: 'none', params: [] },
]

describe('EffectList', () => {
  it('renders labels, never identifiers', () => {
    const wrapper = mount(EffectList, { props: { effects, selected: 'color_chase' } })
    expect(wrapper.findAll('button').map((button) => button.text())).toEqual(['Color Chase', 'Rainbow Cycle'])
    expect(wrapper.html()).not.toMatch(/color_chase|rainbow_cycle/)
  })

  it('marks the selected effect and emits the chosen name', async () => {
    const wrapper = mount(EffectList, { props: { effects, selected: 'color_chase' } })
    const [chase, rainbow] = wrapper.findAll('button')
    expect(chase.attributes('aria-pressed')).toBe('true')
    expect(chase.find('.check').exists()).toBe(true)
    expect(rainbow.attributes('aria-pressed')).toBe('false')
    await rainbow.trigger('click')
    expect(wrapper.emitted('select')).toEqual([['rainbow_cycle']])
  })
})
