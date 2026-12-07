import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { strings } from '../strings'
import type { Rgb } from '../types'
import ColorListInput from './ColorListInput.vue'

const list = (count: number) =>
  mount(ColorListInput, { props: { colors: Array.from({ length: count }, (): Rgb => [255, 0, 0]) } })
const add = (wrapper: ReturnType<typeof list>) =>
  wrapper.findAll('button').find((button) => button.text() === strings.addColor)!
const removes = (wrapper: ReturnType<typeof list>) => wrapper.findAll('[aria-label^="Remove"]')

describe('ColorListInput', () => {
  it('cannot go below 2', async () => {
    const wrapper = list(3)
    await removes(wrapper)[0].trigger('click')
    expect(wrapper.emitted<Rgb[][]>('commit')![0][0]).toHaveLength(2)
    expect(removes(wrapper).every((button) => button.attributes('disabled') !== undefined)).toBe(true)
    await removes(wrapper)[0].trigger('click')
    expect(wrapper.emitted('commit')).toHaveLength(1)
  })

  it('cannot go above 8', async () => {
    const wrapper = list(7)
    await add(wrapper).trigger('click')
    expect(add(wrapper).attributes('disabled')).toBeDefined()
    await add(wrapper).trigger('click')
    expect(wrapper.emitted('commit')).toHaveLength(1)
    expect(wrapper.findAll('input')).toHaveLength(8)
  })

  it('commits a changed color', async () => {
    const wrapper = list(2)
    const input = wrapper.findAll('input')[1]
    input.element.value = '#0080ff'
    await input.trigger('change')
    expect(wrapper.emitted('commit')).toEqual([[[[255, 0, 0], [0, 128, 255]]]])
  })

  it.each([
    ['the last color is removed', 3, 2],
    ['the buttons get disabled', 3, 0],
  ])('keeps focus in the list when %s', async (_, count, index) => {
    const wrapper = mount(ColorListInput, {
      props: { colors: Array.from({ length: count }, (): Rgb => [255, 0, 0]) },
      attachTo: document.body,
      // An attached ion-icon fails to style itself in jsdom.
      global: { stubs: { IonIcon: true } },
    })
    const button = removes(wrapper)[index].element as HTMLButtonElement
    button.focus()
    await removes(wrapper)[index].trigger('click')
    await flushPromises()
    expect(document.activeElement).toBe(wrapper.findAll('input')[Math.min(index, 1)].element)
    wrapper.unmount()
  })

  it('moves focus to the new color when the list is full', async () => {
    const wrapper = mount(ColorListInput, {
      props: { colors: Array.from({ length: 7 }, (): Rgb => [255, 0, 0]) },
      attachTo: document.body,
      global: { stubs: { IonIcon: true } },
    })
    ;(add(wrapper).element as HTMLButtonElement).focus()
    await add(wrapper).trigger('click')
    await flushPromises()
    expect(document.activeElement).toBe(wrapper.findAll('input')[7].element)
    wrapper.unmount()
  })

  it('keeps an edit when the same colors arrive in a new array', async () => {
    const wrapper = list(2)
    await add(wrapper).trigger('click')
    await wrapper.setProps({ colors: [[255, 0, 0], [255, 0, 0]] })
    expect(wrapper.findAll('input')).toHaveLength(3)
  })

  it('follows new colors', async () => {
    const wrapper = list(2)
    await wrapper.setProps({ colors: [[0, 0, 255], [0, 255, 0]] })
    expect(wrapper.findAll('input')[0].element.value).toBe('#0000ff')
  })
})
