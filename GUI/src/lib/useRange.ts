import { ref, watch } from 'vue'

/**
 * State of a range input that commits on release. While the user holds or moves the thumb,
 * a new source value does not move it.
 */
export function useRange<T extends number | null>(source: () => T, commit: (value: number) => void) {
  const value = ref<number | null>(source())
  let held = false
  let moved = false

  const reset = () => {
    held = false
    moved = false
    value.value = source()
  }
  const release = () => {
    held = false
    if (!moved) reset()
  }

  watch(source, (next) => {
    if (!held && !moved) value.value = next
  })

  const listeners = {
    pointerdown: () => {
      held = true
    },
    pointerup: release,
    blur: release,
    pointercancel: reset,
    input: (event: Event) => {
      moved = true
      value.value = Number((event.target as HTMLInputElement).value)
    },
    change: (event: Event) => {
      held = false
      moved = false
      value.value = Number((event.target as HTMLInputElement).value)
      commit(value.value)
    },
  }

  return { value, listeners }
}

export const rangeFill = (value: number | null, min: number, max: number) => ({
  '--led-range-fill': `${(((value ?? min) - min) / (max - min)) * 100}%`,
})
