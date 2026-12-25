import { nextTick } from 'vue'

/** Moves the focus to a fallback when the focused control left the page, as Retry does after it worked. */
export async function keepFocus(fallback: () => void): Promise<void> {
  await nextTick()
  if (document.activeElement === null || document.activeElement === document.body) fallback()
}
