import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { strings } from '../strings'
import type { Schedule } from '../types'
import ScheduleSettings from './ScheduleSettings.vue'

const schedule: Schedule = { enabled: true, on_at_sunset: false, on_time: '', sunset_offset: 0, off_time: '' }

const open = (changes: Partial<Schedule> = {}) =>
  mount(ScheduleSettings, { props: { schedule: { ...schedule, ...changes } }, attachTo: document.body })
type Wrapper = ReturnType<typeof open>

const press = (wrapper: Wrapper, group: string, label: string) =>
  wrapper
    .get(`[role="group"][aria-label="${group}"]`)
    .findAll('button')
    .find((item) => item.text() === label)!
    .trigger('click')
const times = (wrapper: Wrapper) => wrapper.findAll<HTMLInputElement>('input[type="time"]')

describe('ScheduleSettings', () => {
  beforeEach(() => {
    vi.useFakeTimers()
  })

  afterEach(() => {
    vi.useRealTimers()
    document.body.innerHTML = ''
  })

  it('says that the times wait for the schedule to be on', () => {
    expect(open({ enabled: false }).text()).toContain(strings.scheduleUnused)
    expect(open().text()).not.toContain(strings.scheduleUnused)
  })

  it('switches the schedule', async () => {
    const wrapper = open()
    const toggle = wrapper.get('[role="switch"]')
    expect(toggle.attributes('aria-checked')).toBe('true')
    expect(wrapper.get(`#${toggle.attributes('aria-labelledby')}`).text()).toBe(strings.useSchedule)
    await toggle.trigger('click')
    expect(wrapper.emitted('change')).toEqual([[{ enabled: false }]])
  })

  it.each([
    [{ on_time: '07:00' }, strings.never, { on_at_sunset: false, on_time: '' }],
    [{}, strings.atTime, { on_at_sunset: false, on_time: '18:00' }],
    [{ on_at_sunset: true, on_time: '07:00' }, strings.atTime, { on_at_sunset: false, on_time: '07:00' }],
    [{}, strings.atSunset, { on_at_sunset: true }],
  ])('turns on: from %o choosing %s', async (start, label, expected) => {
    const wrapper = open(start)
    await press(wrapper, strings.turnOn, label)
    expect(wrapper.emitted('change')).toEqual([[expected]])
  })

  it.each([
    [{ off_time: '23:00' }, strings.never, { off_time: '' }],
    [{}, strings.atTime, { off_time: '00:00' }],
  ])('turns off: from %o choosing %s', async (start, label, expected) => {
    const wrapper = open(start)
    await press(wrapper, strings.turnOff, label)
    expect(wrapper.emitted('change')).toEqual([[expected]])
  })

  it('does nothing when the current choice is pressed again', async () => {
    const wrapper = open()
    await press(wrapper, strings.turnOn, strings.never)
    await press(wrapper, strings.turnOff, strings.never)
    expect(wrapper.emitted('change')).toBeUndefined()
  })

  it('shows a time field only for a time', () => {
    expect(times(open())).toHaveLength(0)
    expect(times(open({ on_time: '07:00', off_time: '23:00' })).map((input) => input.element.value)).toEqual([
      '07:00',
      '23:00',
    ])
    expect(times(open({ on_at_sunset: true, on_time: '07:00' }))).toHaveLength(0)
  })

  it('sends a finished time and skips an unfinished one', async () => {
    const wrapper = open({ off_time: '23:00' })
    const [input] = times(wrapper)
    input.element.value = ''
    await input.trigger('change')
    vi.runAllTimers()
    expect(wrapper.emitted('change')).toBeUndefined()
    input.element.value = '01:30'
    await input.trigger('change')
    vi.runAllTimers()
    expect(wrapper.emitted('change')).toEqual([[{ off_time: '01:30' }]])
  })

  const type = async (input: ReturnType<typeof times>[number], value: string) => {
    input.element.value = value
    await input.trigger('input')
    await input.trigger('change')
  }

  it('sends only the last value of a time that is typed part by part', async () => {
    const wrapper = open({ off_time: '23:00' })
    const [input] = times(wrapper)
    await type(input, '01:00')
    vi.advanceTimersByTime(500)
    await type(input, '01:30')
    expect(wrapper.emitted('change')).toBeUndefined()
    vi.advanceTimersByTime(1000)
    expect(wrapper.emitted('change')).toEqual([[{ off_time: '01:30' }]])
  })

  it.each([
    ['leaves the field', (input: ReturnType<typeof times>[number]) => input.trigger('blur')],
    ['presses Enter', (input: ReturnType<typeof times>[number]) => input.trigger('keydown', { key: 'Enter' })],
  ])('sends a typed time at once when the user %s', async (_name, finish) => {
    const wrapper = open({ off_time: '23:00' })
    const [input] = times(wrapper)
    await type(input, '01:30')
    await finish(input)
    expect(wrapper.emitted('change')).toEqual([[{ off_time: '01:30' }]])
    vi.runAllTimers()
    expect(wrapper.emitted('change')).toHaveLength(1)
  })

  it('shows a new value in a focused field that is not being edited', async () => {
    const wrapper = open({ off_time: '23:00' })
    const [input] = times(wrapper)
    input.element.focus()
    await wrapper.setProps({ schedule: { ...schedule, off_time: '22:00' } })
    expect(input.element.value).toBe('22:00')
  })

  it('does not overwrite a time that is being edited', async () => {
    const wrapper = open({ off_time: '23:00' })
    const [input] = times(wrapper)
    input.element.focus()
    input.element.value = '01:00'
    await input.trigger('input')
    await wrapper.setProps({ schedule: { ...schedule, off_time: '22:00' } })
    expect(input.element.value).toBe('01:00')
    input.element.blur()
    await wrapper.vm.$nextTick()
    expect(input.element.value).toBe('22:00')
  })

  it.each([
    [-30, strings.beforeSunset(30)],
    [0, strings.exactlySunset],
    [45, strings.afterSunset(45)],
  ])('describes an offset of %i minutes', (sunset_offset, text) => {
    expect(open({ on_at_sunset: true, sunset_offset }).text()).toContain(text)
  })

  it('describes the offset while the slider moves', async () => {
    const wrapper = open({ on_at_sunset: true })
    const range = wrapper.get<HTMLInputElement>('input[type="range"]')
    range.element.value = '-45'
    await range.trigger('input')
    expect(wrapper.text()).toContain(strings.beforeSunset(45))
    expect(wrapper.emitted('change')).toBeUndefined()
  })

  it('sends the offset', async () => {
    const wrapper = open({ on_at_sunset: true })
    const range = wrapper.get<HTMLInputElement>('input[type="range"]')
    range.element.value = '-45'
    await range.trigger('input')
    await range.trigger('change')
    expect(wrapper.emitted('change')).toEqual([[{ sunset_offset: -45 }]])
  })
})
