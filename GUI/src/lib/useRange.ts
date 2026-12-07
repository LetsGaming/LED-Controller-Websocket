import { ref, watch } from 'vue'

const STEP_KEYS = new Set(['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown', 'PageUp', 'PageDown', 'Home', 'End'])

/**
 * State of a range input that commits on release (pointer up or key up). While the user holds
 * or moves the thumb, a new source value does not move it.
 */
export function useRange<T extends number | null>(source: () => T, commit: (value: number) => void) {
  const value = ref<number | null>(source())
  let start: number | null = null
  let held = false
  let moved = false
  let keying = false

  const read = (event: Event) => Number((event.target as HTMLInputElement).value)
  const grab = () => {
    held = true
    start = value.value
  }
  const reset = () => {
    held = false
    moved = false
    keying = false
    value.value = source()
  }
  const send = (next: number) => {
    held = false
    moved = false
    commit(next)
  }
  // The browser sends no `change` for a thumb that ends where it started.
  // It can send `change` before `pointerup`, which leaves nothing to release.
  const release = () => {
    if (!held || keying) return
    held = false
    if (!moved || value.value === start) reset()
  }
  const releaseKey = () => {
    if (!keying) return
    keying = false
    if (moved && value.value !== start) send(value.value!)
    else reset()
  }

  watch(source, (next) => {
    if (!held && !moved) value.value = next
  })

  const listeners = {
    pointerdown: grab,
    pointerup: release,
    pointercancel: reset,
    keydown: (event: KeyboardEvent) => {
      if (keying || !STEP_KEYS.has(event.key)) return
      keying = true
      grab()
    },
    keyup: (event: KeyboardEvent) => {
      if (STEP_KEYS.has(event.key)) releaseKey()
    },
    blur: () => (keying ? releaseKey() : release()),
    input: (event: Event) => {
      moved = true
      value.value = read(event)
    },
    // A held key sends `change` on every repeat.
    change: (event: Event) => {
      value.value = read(event)
      if (!keying) send(value.value)
    },
  }

  return { value, listeners }
}

export const rangeFill = (value: number | null, min: number, max: number) => ({
  '--led-range-fill': `${(((value ?? min) - min) / (max - min)) * 100}%`,
})
