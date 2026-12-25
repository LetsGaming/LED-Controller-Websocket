import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, nextTick, ref } from 'vue'

const hooks = vi.hoisted(() => ({ enter: [] as (() => void)[], leave: [] as (() => void)[] }))

vi.mock('@ionic/vue', () => ({
  onIonViewDidEnter: (hook: () => void) => hooks.enter.push(hook),
  onIonViewWillLeave: (hook: () => void) => hooks.leave.push(hook),
}))

async function page(title: ReturnType<typeof ref<string>>) {
  const { usePageEntry } = await import('./usePageEntry')
  const focus = vi.fn()
  mount(
    defineComponent({
      setup() {
        usePageEntry(title as never, focus)
        return () => h('div')
      },
    }),
  )
  return { focus, enter: hooks.enter.at(-1)!, leave: hooks.leave.at(-1)! }
}

describe('usePageEntry', () => {
  beforeEach(() => {
    vi.resetModules()
    hooks.enter.length = hooks.leave.length = 0
    document.title = 'before'
  })

  it('names the page in the title when it is shown, not before', async () => {
    const { enter } = await page(ref('Desk'))
    expect(document.title).toBe('before')
    enter()
    expect(document.title).toBe('Desk, LED Controller')
  })

  it('leaves the focus alone on the first page and moves it to the heading after a navigation', async () => {
    const first = await page(ref('Strips'))
    first.enter()
    expect(first.focus).not.toHaveBeenCalled()
    const second = await page(ref('Desk'))
    second.enter()
    expect(second.focus).toHaveBeenCalledTimes(1)
    first.enter()
    expect(first.focus).toHaveBeenCalledTimes(1)
  })

  it('follows a title that changes while the page is shown, and not after it was left', async () => {
    const title = ref('Strip')
    const { enter, leave } = await page(title)
    enter()
    title.value = 'Desk'
    await nextTick()
    expect(document.title).toBe('Desk, LED Controller')
    leave()
    title.value = 'Shelf'
    await nextTick()
    expect(document.title).toBe('Desk, LED Controller')
  })
})
