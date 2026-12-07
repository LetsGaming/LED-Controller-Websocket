import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import InlineMessage from './InlineMessage.vue'

describe('InlineMessage', () => {
  it('announces the text without a retry', () => {
    const wrapper = mount(InlineMessage, { props: { text: 'Broken. Try again.' } })
    expect(wrapper.get('[role="alert"]').text()).toBe('Broken. Try again.')
    expect(wrapper.find('button').exists()).toBe(false)
  })

  it('offers a retry', async () => {
    const wrapper = mount(InlineMessage, { props: { text: 'Broken.', retry: true } })
    await wrapper.get('button').trigger('click')
    expect(wrapper.emitted('retry')).toHaveLength(1)
  })
})
