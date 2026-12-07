import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import PowerButton from './PowerButton.vue'

const button = (on: boolean | null, disabled?: boolean) =>
  mount(PowerButton, { props: { on, stripName: 'Desk', disabled } })

describe('PowerButton', () => {
  it('names the strip and reports the pressed state', () => {
    const element = button(true).get('button')
    expect(element.attributes('aria-label')).toContain('Desk')
    expect(element.attributes('aria-pressed')).toBe('true')
    expect(button(false).get('button').attributes('aria-pressed')).toBe('false')
  })

  it('asks for the other state', async () => {
    const wrapper = button(false)
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('toggle')).toEqual([[true]])
  })

  it('is disabled and claims no state while the state is unknown', async () => {
    const wrapper = button(null)
    expect(wrapper.get('button').attributes('disabled')).toBeDefined()
    expect(wrapper.get('button').attributes('aria-pressed')).toBeUndefined()
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('toggle')).toBeUndefined()
  })
})
