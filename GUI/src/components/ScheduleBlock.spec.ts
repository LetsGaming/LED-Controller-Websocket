import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { Schedule } from '../types'
import ScheduleBlock from './ScheduleBlock.vue'

const schedule: Schedule = { enabled: true, on_at_sunset: false, on_time: '18:00', sunset_offset: 0, off_time: '' }

describe('ScheduleBlock', () => {
  it('shows the schedule in one line and its settings only when opened', async () => {
    const wrapper = mount(ScheduleBlock, { props: { schedule } })
    const summary = wrapper.get('button')
    expect(summary.text()).toBe('Turns on at 18:00')
    expect(summary.attributes('aria-expanded')).toBe('false')
    expect(wrapper.find('[role="switch"]').exists()).toBe(false)
    await summary.trigger('click')
    expect(summary.attributes('aria-expanded')).toBe('true')
    expect(wrapper.get('[role="switch"]').attributes('aria-checked')).toBe('true')
  })

  it('passes a change on and stays open when the settings are built again', async () => {
    const wrapper = mount(ScheduleBlock, { props: { schedule, revision: 0 } })
    await wrapper.get('button').trigger('click')
    await wrapper.get('[role="switch"]').trigger('click')
    expect(wrapper.emitted('change')).toEqual([[{ enabled: false }]])
    await wrapper.setProps({ revision: 1 })
    expect(wrapper.find('[role="switch"]').exists()).toBe(true)
  })
})
