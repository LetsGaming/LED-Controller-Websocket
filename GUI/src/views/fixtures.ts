import { flushPromises, mount } from '@vue/test-utils'
import { vi } from 'vitest'
import type { Component } from 'vue'
import type { EffectSpec, Strip, StripState } from '../types'

export const strip = (id: string, name: string, state: Partial<StripState> = {}): Strip => ({
  id,
  name,
  state: { on: true, brightness: 128, rgb_color: [255, 0, 0], effect: null, params: {}, ...state },
})

export const effects: EffectSpec[] = [
  { name: 'white', label: 'White', color: 'none', params: [] },
  { name: 'custom_color', label: 'Custom Color', color: 'one', params: [] },
  { name: 'blink', label: 'Blink', color: 'one', params: [{ name: 'speed', min: 1, max: 100, default: 50, label: 'Speed' }] },
  { name: 'fade', label: 'Fade', color: 'two', params: [] },
  { name: 'custom_rainbow_cycle', label: 'Custom Rainbow Cycle', color: 'list', params: [] },
]

export const apiMock = () => ({
  listStrips: vi.fn(),
  getStrip: vi.fn(),
  listEffects: vi.fn(),
  setPower: vi.fn(),
  setBrightness: vi.fn(),
  startEffect: vi.fn(),
  setSchedule: vi.fn(),
  allPower: vi.fn(),
  allBrightness: vi.fn(),
  allEffect: vi.fn(),
})

export async function mountView(view: Component) {
  const wrapper = mount(view, { attachTo: document.body })
  await flushPromises()
  return wrapper
}

export type View = Awaited<ReturnType<typeof mountView>>

export const button = (wrapper: View, label: string) => {
  const found = wrapper
    .findAll('button')
    .find((item) => (item.attributes('aria-label') ?? item.text()) === label)
  if (!found) throw new Error(`No button "${label}"`)
  return found
}
