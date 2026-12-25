import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { strings } from '../strings'
import type { Rgb } from '../types'
import Swatches from './Swatches.vue'

const swatches = (rgb: Rgb | null, disabled?: boolean) => mount(Swatches, { props: { rgb, disabled } })
const custom = (wrapper: ReturnType<typeof swatches>) =>
  wrapper.findAll('button').find((button) => button.text() === strings.customColor)!

describe('Swatches', () => {
  it('marks only the selected color with aria-pressed and a check', () => {
    const wrapper = swatches([255, 0, 0])
    const pressed = wrapper.findAll('[aria-pressed="true"]')
    expect(pressed).toHaveLength(1)
    expect(pressed[0].attributes('aria-label')).toBe('Red')
    expect(pressed[0].find('.check').exists()).toBe(true)
    expect(wrapper.findAll('.check')).toHaveLength(1)
    expect(wrapper.findAll('[aria-pressed]')).toHaveLength(8)
  })

  it('picks a swatch', async () => {
    const wrapper = swatches(null)
    await wrapper.get('[aria-label="Warm white"]').trigger('click')
    expect(wrapper.emitted('pick')).toEqual([[[255, 147, 41]]])
  })

  it('picks a custom color on release', async () => {
    const wrapper = swatches([255, 0, 0])
    expect(wrapper.find('input').exists()).toBe(false)
    await custom(wrapper).trigger('click')
    expect(custom(wrapper).attributes('aria-expanded')).toBe('true')
    const [hue] = wrapper.findAll('input')
    hue.element.value = '120'
    await hue.trigger('input')
    expect(wrapper.emitted('pick')).toBeUndefined()
    await hue.trigger('change')
    expect(wrapper.emitted('pick')).toEqual([[[0, 255, 0]]])
  })

  it('keeps the hue when the reported color is the one it sent', async () => {
    const wrapper = swatches([255, 0, 0])
    await custom(wrapper).trigger('click')
    const [hue, saturation] = wrapper.findAll('input')
    hue.element.value = '200'
    await hue.trigger('input')
    await hue.trigger('change')
    saturation.element.value = '0'
    await saturation.trigger('input')
    await saturation.trigger('change')
    await wrapper.setProps({ rgb: [255, 255, 255] })
    expect(hue.element.value).toBe('200')
  })

  it('shows no custom color for a strip that reports none, until a slider moves', async () => {
    const wrapper = swatches(null)
    await custom(wrapper).trigger('click')
    expect(wrapper.find('.color-bar .fill').exists()).toBe(false)
    const [hue] = wrapper.findAll('input')
    hue.element.value = '120'
    await hue.trigger('input')
    expect(wrapper.find('.color-bar .fill').exists()).toBe(true)
  })

  it('drops the custom color when the strip stops reporting one', async () => {
    const wrapper = swatches([255, 0, 0])
    await custom(wrapper).trigger('click')
    expect(wrapper.find('.color-bar .fill').exists()).toBe(true)
    await wrapper.setProps({ rgb: null })
    expect(wrapper.find('.color-bar .fill').exists()).toBe(false)
  })

  it('disables every control', () => {
    const buttons = swatches(null, true).findAll('button')
    expect(buttons.every((button) => button.attributes('disabled') !== undefined)).toBe(true)
  })
})
