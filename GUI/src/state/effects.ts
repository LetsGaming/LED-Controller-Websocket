import { computed, ref } from 'vue'
import { listEffects } from '../api/strips'
import type { EffectSpec } from '../types'

// Both are plain colors to the user; the Color panel offers them.
const COLOR_ONLY = new Set(['white', 'custom_color'])

const all = ref<EffectSpec[] | null>(null)
const failed = ref(false)
let pending = false

async function load(): Promise<void> {
  if (all.value || pending) return
  pending = true
  failed.value = false
  try {
    all.value = await listEffects()
  } catch {
    failed.value = true
  } finally {
    pending = false
  }
}

const store = {
  effects: computed(() => all.value?.filter(({ name }) => !COLOR_ONLY.has(name)) ?? null),
  failed,
  load,
}

export const useEffects = () => store
