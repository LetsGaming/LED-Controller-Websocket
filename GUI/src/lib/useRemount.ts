import { nextTick, ref } from 'vue'

/**
 * `revision` is a `:key` for controls that keep the user's input: a new key makes them show the
 * source value again. The focus stays on the control at the same position inside `root`.
 */
export function useRemount() {
  const revision = ref(0)
  const root = ref<HTMLElement>()
  const controls = (): HTMLElement[] => Array.from(root.value?.querySelectorAll<HTMLElement>('button, input') ?? [])

  async function remount(): Promise<void> {
    const focused = controls().indexOf(document.activeElement as HTMLElement)
    revision.value++
    await nextTick()
    if (focused >= 0) controls()[focused]?.focus()
  }

  return { revision, root, remount }
}
