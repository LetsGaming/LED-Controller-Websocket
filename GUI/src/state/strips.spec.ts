import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { computed } from 'vue'
import type { ApiError as ApiErrorClass } from '../api/client'
import type { Strip } from '../types'
import type { useStrips } from './strips'

vi.mock('../api/strips', () => ({
  listStrips: vi.fn(),
  getStrip: vi.fn(),
  setPower: vi.fn(),
  setBrightness: vi.fn(),
  startEffect: vi.fn(),
}))

const strip = (id: string, brightness = 100): Strip => ({
  id,
  name: id,
  state: { on: true, brightness, rgb_color: null, effect: null, params: {} },
})

const deferred = <T>() => {
  let resolve!: (value: T) => void
  let reject!: (reason: unknown) => void
  const promise = new Promise<T>((res, rej) => {
    resolve = res
    reject = rej
  })
  return { promise, resolve, reject }
}

let api: typeof import('../api/strips')
let ApiError: typeof ApiErrorClass

const unreachable = () => new ApiError('unreachable')
const gone = () => new ApiError('http', 'unknown_strip')

let visibility: DocumentVisibilityState
let store: ReturnType<typeof useStrips>
let stop: (() => void) | undefined

const brightness = (id = 'a') => store.strips.value.find((s) => s.id === id)?.state.brightness

const load = async (...list: Strip[]) => {
  vi.mocked(api.listStrips).mockResolvedValueOnce(list)
  await store.refresh()
}

beforeEach(async () => {
  vi.useFakeTimers()
  visibility = 'visible'
  vi.resetModules()
  api = await import('../api/strips')
  ApiError = (await import('../api/client')).ApiError
  vi.resetAllMocks()
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(() => visibility)
  store = (await import('./strips')).useStrips()
})

afterEach(() => {
  stop?.()
  stop = undefined
  vi.useRealTimers()
})

describe('useStrips', () => {
  it('is a singleton', async () => {
    const { useStrips } = await import('./strips')
    expect(useStrips().strips).toBe(store.strips)
  })

  it('starts with nothing read', () => {
    expect(store.loaded.value).toBe(false)
    expect(store.serverDown.value).toBe(false)
    expect(store.freshness('a')).toBe('never')
    expect(store.updatedAt('a')).toBeNull()
  })

  it('reads the list', async () => {
    vi.setSystemTime(5000)
    await load(strip('a'))
    expect(store.strips.value).toEqual([strip('a')])
    expect(store.loaded.value).toBe(true)
    expect(store.freshness('a')).toBe('fresh')
    expect(store.updatedAt('a')).toBe(5000)
  })

  it('reports the server as down and keeps the strips', async () => {
    await load(strip('a'))
    vi.mocked(api.listStrips).mockRejectedValueOnce(unreachable())
    await store.refresh()
    expect(store.serverDown.value).toBe(true)
    expect(store.strips.value).toEqual([strip('a')])
    expect(store.freshness('a')).toBe('stale')

    await load(strip('a'))
    expect(store.serverDown.value).toBe(false)
    expect(store.freshness('a')).toBe('fresh')
  })

  it('does not count a failed first read as loaded', async () => {
    vi.mocked(api.listStrips).mockRejectedValueOnce(unreachable())
    await store.refresh()
    expect(store.serverDown.value).toBe(true)
    expect(store.loaded.value).toBe(false)
  })

  it('does not report an empty list as server down', async () => {
    await load()
    expect(store.serverDown.value).toBe(false)
    expect(store.loaded.value).toBe(true)
    expect(store.strips.value).toEqual([])
  })

  it('keeps the values of a failed single read', async () => {
    await load(strip('a'))
    vi.mocked(api.getStrip).mockRejectedValueOnce(unreachable())
    await store.refreshOne('a')
    expect(brightness()).toBe(100)
    expect(store.freshness('a')).toBe('failed')
    expect(store.serverDown.value).toBe(false)
  })

  it('marks an unknown strip as failed', async () => {
    vi.mocked(api.getStrip).mockRejectedValueOnce(gone())
    await store.refreshOne('x')
    expect(store.freshness('x')).toBe('failed')
    expect(store.strips.value).toEqual([])
  })

  it('marks a strip that left the list as failed', async () => {
    await load(strip('a'))
    await load()
    expect(store.strips.value).toEqual([])
    expect(store.freshness('a')).toBe('failed')
  })

  it('adds a strip read before the list', async () => {
    vi.mocked(api.getStrip).mockResolvedValueOnce(strip('a'))
    await store.refreshOne('a')
    expect(store.strips.value).toEqual([strip('a')])
    expect(store.freshness('a')).toBe('fresh')
  })

  it('turns stale after 30 s, also for a computed', async () => {
    await load(strip('a'))
    const state = computed(() => store.freshness('a'))
    await vi.advanceTimersByTimeAsync(30_000)
    expect(state.value).toBe('fresh')
    await vi.advanceTimersByTimeAsync(1000)
    expect(state.value).toBe('stale')
  })

  it('keeps a young value fresh while a read is pending', async () => {
    await load(strip('a'))
    vi.mocked(api.getStrip).mockReturnValueOnce(deferred<Strip>().promise)
    void store.refreshOne('a')
    vi.mocked(api.listStrips).mockReturnValueOnce(deferred<Strip[]>().promise)
    void store.refresh()
    expect(store.freshness('a')).toBe('fresh')
    await vi.advanceTimersByTimeAsync(31_000)
    expect(store.freshness('a')).toBe('stale')
  })

  it('polls often enough that a value does not turn stale between two answers', async () => {
    await load(strip('a'))
    vi.mocked(api.listStrips).mockClear()
    const stop = store.startPolling()
    await vi.advanceTimersByTimeAsync(29_000)
    expect(api.listStrips).toHaveBeenCalledTimes(1)
    stop()
  })

  it('does not call a strip silent while the server cannot be reached', async () => {
    await load(strip('a'))
    vi.mocked(api.listStrips).mockRejectedValueOnce(new ApiError('unreachable'))
    await store.refresh()
    expect(store.serverDown.value).toBe(true)
    expect(store.freshness('a')).toBe('stale')
  })

  it.each([
    ['setPower', () => store.setPower('a', false), [['a', false]]],
    ['setBrightness', () => store.setBrightness('a', 7), [['a', 7]]],
    ['startEffect', () => store.startEffect('a', 'fade', { steps: 2 }), [['a', 'fade', { steps: 2 }]]],
  ] as const)('%s applies the returned state', async (name, call, args) => {
    await load(strip('a'))
    vi.mocked(api[name]).mockResolvedValueOnce(strip('a', 7))
    await expect(call()).resolves.toBeNull()
    expect(vi.mocked(api[name]).mock.calls).toEqual(args)
    expect(brightness()).toBe(7)
    expect(api.getStrip).not.toHaveBeenCalled()
  })

  it('returns a command error, changes nothing and reads again', async () => {
    await load(strip('a'))
    await vi.advanceTimersByTimeAsync(31_000)
    const error = new ApiError('http', 'strip_timeout')
    vi.mocked(api.setBrightness).mockRejectedValueOnce(error)
    vi.mocked(api.getStrip).mockReturnValueOnce(deferred<Strip>().promise)
    await expect(store.setBrightness('a', 7)).resolves.toBe(error)
    expect(brightness()).toBe(100)
    expect(store.freshness('a')).toBe('stale')
    expect(store.updatedAt('a')).toBe(Date.now() - 31_000)
    expect(api.getStrip).toHaveBeenCalledWith('a')
  })

  it('drops a single read that is older than a command', async () => {
    await load(strip('a'))
    const slow = deferred<Strip>()
    vi.mocked(api.getStrip).mockReturnValueOnce(slow.promise)
    const read = store.refreshOne('a')
    vi.mocked(api.setBrightness).mockResolvedValueOnce(strip('a', 7))
    await store.setBrightness('a', 7)
    slow.resolve(strip('a', 100))
    await read
    expect(brightness()).toBe(7)
    expect(store.freshness('a')).toBe('fresh')
  })

  it('drops a failure that is older than a command', async () => {
    await load(strip('a'))
    const slow = deferred<Strip>()
    vi.mocked(api.getStrip).mockReturnValueOnce(slow.promise)
    const read = store.refreshOne('a')
    vi.mocked(api.setBrightness).mockResolvedValueOnce(strip('a', 7))
    await store.setBrightness('a', 7)
    slow.reject(unreachable())
    await read
    expect(store.freshness('a')).toBe('fresh')
  })

  it('drops the part of an older list that a command replaced', async () => {
    await load(strip('a'), strip('b'))
    const slow = deferred<Strip[]>()
    vi.mocked(api.listStrips).mockReturnValueOnce(slow.promise)
    const read = store.refresh()
    vi.mocked(api.setBrightness).mockResolvedValueOnce(strip('a', 7))
    await store.setBrightness('a', 7)
    slow.resolve([strip('a', 100), strip('b', 50)])
    await read
    expect(brightness('a')).toBe(7)
    expect(brightness('b')).toBe(50)
  })

  it.each(['resolve', 'reject'] as const)('drops an older list that %ss after a newer one', async (outcome) => {
    const slow = deferred<Strip[]>()
    vi.mocked(api.listStrips).mockReturnValueOnce(slow.promise)
    const read = store.refresh()
    await load(strip('b'))
    if (outcome === 'resolve') slow.resolve([strip('a')])
    else slow.reject(unreachable())
    await read
    expect(store.strips.value).toEqual([strip('b')])
    expect(store.serverDown.value).toBe(false)
    expect(store.freshness('b')).toBe('fresh')
  })

  it('does not bring back a strip that a newer list removed', async () => {
    await load(strip('a'))
    const slow = deferred<Strip>()
    vi.mocked(api.getStrip).mockReturnValueOnce(slow.promise)
    const read = store.refreshOne('a')
    await load()
    slow.resolve(strip('a'))
    await read
    expect(store.strips.value).toEqual([])
  })

  it('reads again when a command answer is older than a read', async () => {
    await load(strip('a'))
    const slow = deferred<Strip>()
    vi.mocked(api.setBrightness).mockReturnValueOnce(slow.promise)
    const command = store.setBrightness('a', 7)
    vi.mocked(api.getStrip).mockResolvedValueOnce(strip('a', 100)).mockResolvedValueOnce(strip('a', 7))
    await store.refreshOne('a')
    slow.resolve(strip('a', 7))
    await command
    await vi.advanceTimersByTimeAsync(0)
    expect(api.getStrip).toHaveBeenCalledTimes(2)
    expect(brightness()).toBe(7)
  })

  it('lists a strip whose newer single read failed before the first list', async () => {
    vi.setSystemTime(5000)
    const slow = deferred<Strip[]>()
    vi.mocked(api.listStrips).mockReturnValueOnce(slow.promise)
    const list = store.refresh()
    vi.mocked(api.getStrip).mockRejectedValueOnce(unreachable())
    await store.refreshOne('a')
    slow.resolve([strip('a')])
    await list
    expect(store.strips.value).toEqual([strip('a')])
    expect(store.freshness('a')).toBe('failed')
    expect(store.updatedAt('a')).toBe(5000)
  })

  it('reads the list when a command cannot reach the server', async () => {
    await load(strip('a'))
    vi.mocked(api.setPower).mockRejectedValueOnce(unreachable())
    vi.mocked(api.listStrips).mockRejectedValueOnce(unreachable())
    await store.setPower('a', false)
    await vi.advanceTimersByTimeAsync(0)
    expect(store.serverDown.value).toBe(true)
    expect(api.getStrip).not.toHaveBeenCalled()
  })

  it.each([
    ['single read', async () => {
      vi.mocked(api.getStrip).mockResolvedValueOnce(strip('a', 7))
      await store.refreshOne('a')
    }],
    ['command', async () => {
      vi.mocked(api.setBrightness).mockResolvedValueOnce(strip('a', 7))
      await store.setBrightness('a', 7)
    }],
  ])('ignores a list failure older than a successful %s', async (_name, succeed) => {
    await load(strip('a'))
    const slow = deferred<Strip[]>()
    vi.mocked(api.listStrips).mockReturnValueOnce(slow.promise)
    const list = store.refresh()
    await succeed()
    slow.reject(unreachable())
    await list
    expect(store.serverDown.value).toBe(false)
    expect(store.freshness('a')).toBe('fresh')
  })

  it.each([
    ['single read', async () => {
      vi.mocked(api.getStrip).mockResolvedValueOnce(strip('a'))
      await store.refreshOne('a')
    }],
    ['command', async () => {
      vi.mocked(api.setBrightness).mockResolvedValueOnce(strip('a'))
      await store.setBrightness('a', 7)
    }],
  ])('clears server down after a newer successful %s', async (_name, succeed) => {
    await load(strip('a'))
    vi.mocked(api.listStrips).mockRejectedValueOnce(unreachable())
    await store.refresh()
    await succeed()
    expect(store.serverDown.value).toBe(false)
  })

  it('stays server down when the successful read is older than the failed list', async () => {
    const slow = deferred<Strip>()
    vi.mocked(api.getStrip).mockReturnValueOnce(slow.promise)
    const read = store.refreshOne('a')
    vi.mocked(api.listStrips).mockRejectedValueOnce(unreachable())
    await store.refresh()
    slow.resolve(strip('a'))
    await read
    expect(store.serverDown.value).toBe(true)
  })

  it('keeps a strip removed when an older command answers after the list', async () => {
    await load(strip('a'))
    const slow = deferred<Strip>()
    vi.mocked(api.setBrightness).mockReturnValueOnce(slow.promise)
    const command = store.setBrightness('a', 7)
    await load()
    vi.mocked(api.getStrip).mockRejectedValueOnce(gone())
    slow.resolve(strip('a', 7))
    await expect(command).resolves.toBeNull()
    await vi.advanceTimersByTimeAsync(0)
    expect(store.strips.value).toEqual([])
    expect(store.freshness('a')).toBe('failed')
  })

  it('polls every 30 s and on focus until stopped', async () => {
    vi.mocked(api.listStrips).mockResolvedValue([])
    stop = store.startPolling()
    await vi.advanceTimersByTimeAsync(60_000)
    expect(api.listStrips).toHaveBeenCalledTimes(2)
    window.dispatchEvent(new Event('focus'))
    expect(api.listStrips).toHaveBeenCalledTimes(3)
    stop()
    window.dispatchEvent(new Event('focus'))
    await vi.advanceTimersByTimeAsync(60_000)
    expect(api.listStrips).toHaveBeenCalledTimes(3)
  })

  it('does not poll a hidden document', async () => {
    vi.mocked(api.listStrips).mockResolvedValue([])
    visibility = 'hidden'
    stop = store.startPolling()
    await vi.advanceTimersByTimeAsync(90_000)
    window.dispatchEvent(new Event('focus'))
    expect(api.listStrips).not.toHaveBeenCalled()
  })
})
