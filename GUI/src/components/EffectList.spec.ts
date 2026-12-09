import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { strings } from '../strings'
import type { EffectSpec } from '../types'
import EffectList from './EffectList.vue'
import EffectPreview from './EffectPreview.vue'

const spec = (name: string, label: string, color: EffectSpec['color'] = 'one'): EffectSpec => ({
  name,
  label,
  color,
  params: [],
})
const effects = [
  spec('rainbow_cycle', 'Rainbow Cycle', 'none'),
  spec('scanner_effect', 'Scanner Effect'),
  spec('color_chase', 'Color Chase'),
  spec('blink', 'Blink'),
]

const list = (selected: string | null = null, extra: EffectSpec[] = [], params: Record<string, unknown> = {}) =>
  mount(EffectList, { props: { effects: [...effects, ...extra], selected, params } })
type List = ReturnType<typeof list>

const chips = (wrapper: List) => wrapper.findAll('.chip')
const tiles = (wrapper: List) => wrapper.findAll('.effect')
const names = (wrapper: List) => tiles(wrapper).map((tile) => tile.text())
const headings = (wrapper: List) => wrapper.findAll('h2').map((heading) => heading.text())

describe('EffectList', () => {
  it('offers All and only the groups that have effects', async () => {
    const wrapper = list()
    expect(chips(wrapper).map((chip) => chip.text())).toEqual([strings.allEffects, 'Moving', 'Pulsing', 'Rainbow'])
    expect(chips(wrapper).map((chip) => chip.attributes('aria-pressed'))).toEqual(['true', 'false', 'false', 'false'])
    await chips(wrapper)[2].trigger('click')
    expect(chips(wrapper).map((chip) => chip.attributes('aria-pressed'))).toEqual(['false', 'false', 'true', 'false'])
  })

  it('shows group headings for All, and only the sorted tiles of a filter', async () => {
    const wrapper = list()
    expect(headings(wrapper)).toEqual(['Moving', 'Pulsing', 'Rainbow'])
    expect(names(wrapper)).toEqual(['Color Chase', 'Scanner', 'Blink', 'Cycle'])
    expect(wrapper.html()).not.toMatch(/color_chase|rainbow_cycle/)
    await chips(wrapper)[1].trigger('click')
    expect(headings(wrapper)).toEqual([])
    expect(names(wrapper)).toEqual(['Color Chase', 'Scanner'])
  })

  it('shows the selected effect large, with group, name and description', async () => {
    const wrapper = list('color_chase')
    const hero = wrapper.get('.hero')
    expect(hero.findComponent(EffectPreview).props('effect')).toBe('color_chase')
    expect(hero.text()).toContain(strings.selectedEffect('Moving', 'Color Chase'))
    expect(hero.text()).toContain('A short block of light runs from one end to the other.')
    await chips(wrapper)[2].trigger('click')
    expect(wrapper.find('.hero').exists()).toBe(true)
  })

  it('shows no large preview without a selection', () => {
    expect(list().find('.hero').exists()).toBe(false)
  })

  it('marks the selected tile and emits the chosen name', async () => {
    const wrapper = list('color_chase')
    const [chase, scanner] = tiles(wrapper)
    expect(chase.attributes('aria-pressed')).toBe('true')
    expect(chase.find('.check').exists()).toBe(true)
    expect(scanner.attributes('aria-pressed')).toBe('false')
    await scanner.trigger('click')
    expect(wrapper.emitted('select')).toEqual([['scanner_effect']])
  })

  it('gives the selected tile all values and the others only the colour', () => {
    const params = { red: 1, green: 2, blue: 3, speed: 4 }
    const [chase, scanner] = tiles(list('color_chase', [], params))
    expect(chase.findComponent(EffectPreview).props('params')).toEqual(params)
    expect(scanner.findComponent(EffectPreview).props('params')).toEqual({ red: 1, green: 2, blue: 3 })
  })

  it('puts an unknown effect under Other', () => {
    const wrapper = list(null, [spec('new_thing', 'New Thing')])
    expect(chips(wrapper).at(-1)!.text()).toBe('Other')
    expect(headings(wrapper).at(-1)).toBe('Other')
    expect(names(wrapper).at(-1)).toBe('New Thing')
  })
})
