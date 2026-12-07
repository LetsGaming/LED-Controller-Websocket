import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import ParamSlider from './ParamSlider.vue'

const spec = { name: 'tail_length', min: 1, max: 50, default: 8, label: 'Tail length' }

describe('ParamSlider', () => {
  it('shows the label and value, never the identifier', () => {
    const wrapper = mount(ParamSlider, { props: { spec, value: 8 } })
    expect(wrapper.get('label').text()).toBe('Tail length')
    expect(wrapper.text()).toContain('8')
    expect(wrapper.html()).not.toContain('tail_length')
    expect(wrapper.get('input').attributes()).toMatchObject({ min: '1', max: '50' })
  })

  it('commits on release only', async () => {
    const wrapper = mount(ParamSlider, { props: { spec, value: 8 } })
    const input = wrapper.get('input')
    input.element.value = '20'
    await input.trigger('input')
    expect(wrapper.emitted('commit')).toBeUndefined()
    await input.trigger('change')
    expect(wrapper.emitted('commit')).toEqual([[20]])
  })
})
