import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Freshness } from '../state/strips'
import { strings } from '../strings'
import type { Strip } from '../types'
import StripTile from './StripTile.vue'

const strip: Strip = {
  id: 'a',
  name: 'Desk',
  state: { on: true, brightness: 200, rgb_color: [255, 0, 0], effect: 'color_chase', params: {} },
}

const tile = (freshness: Freshness, updatedAt: number | null = Date.now()) =>
  mount(StripTile, { props: { strip, freshness, updatedAt } })

describe('StripTile', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  it('names the color in the body and announces a strip that stops responding', async () => {
    const plain = { ...strip, state: { ...strip.state, effect: null } }
    const wrapper = mount(StripTile, { props: { strip: plain, freshness: 'fresh', updatedAt: Date.now() } })
    expect(wrapper.get('button').text()).toContain(strings.colorNames.red)
    expect(wrapper.get('[role="status"]').text()).toBe('')
    await wrapper.setProps({ freshness: 'failed' })
    expect(wrapper.get('[role="status"]').text()).toBe(`Desk: ${strings.notResponding}`)
  })

  it('shows the running effect, and an unlit line for a strip that is off', async () => {
    const wrapper = tile('fresh')
    expect(wrapper.find('canvas.effect-preview').exists()).toBe(true)
    expect(wrapper.find('.color-bar').exists()).toBe(false)
    await wrapper.setProps({ strip: { ...strip, state: { ...strip.state, on: false } } })
    expect(wrapper.find('canvas.effect-preview').exists()).toBe(false)
    expect(wrapper.get('.color-bar').classes()).toContain('off')
    expect(wrapper.get('button').text()).not.toContain(strings.colorNames.red)
  })

  it('opens from the body and toggles power in place', async () => {
    const wrapper = tile('fresh')
    const [body, power] = wrapper.findAll('button')
    await power.trigger('click')
    expect(wrapper.emitted('power')).toEqual([[false]])
    expect(wrapper.emitted('open')).toBeUndefined()
    await body.trigger('click')
    expect(wrapper.emitted('open')).toHaveLength(1)
    expect(body.element.contains(power.element)).toBe(false)
  })

  it('shows no value before the first read', () => {
    const wrapper = tile('never', null)
    expect(wrapper.text()).toContain(strings.reading)
    expect(wrapper.text()).not.toContain(strings.on)
    expect(wrapper.findAll('button')[1].attributes('disabled')).toBeDefined()
  })

  it('says when a stale value was read and keeps counting', async () => {
    const wrapper = tile('stale', Date.now() - 120_000)
    expect(wrapper.text()).toContain('Updated 2 min ago')
    await vi.advanceTimersByTimeAsync(60_000)
    expect(wrapper.text()).toContain('Updated 3 min ago')
  })

  it('keeps the last values of a strip that does not respond', () => {
    const wrapper = tile('failed')
    expect(wrapper.text()).toContain(strings.notResponding)
    expect(wrapper.text()).toContain(strings.on)
  })

  it('has nothing to keep when the first read failed', () => {
    const wrapper = tile('failed', null)
    expect(wrapper.text()).toContain(strings.notResponding)
    expect(wrapper.findAll('button')[1].attributes('disabled')).toBeDefined()
  })

  it('says that the body opens the strip', () => {
    const body = tile('fresh').findAll('button')[0]
    expect(body.get('.led-visually-hidden').text()).toBe(strings.openStrip)
  })

  it('renders no raw effect identifier', () => {
    expect(tile('fresh').html()).not.toContain('color_chase')
  })
})
