import { reactive, ref } from 'vue'
import { ApiError } from '../api/client'
import * as api from '../api/strips'
import type { Schedule, Strip } from '../types'

export type Freshness = 'never' | 'fresh' | 'stale' | 'failed'

const FRESH_MS = 30_000
// Shorter than FRESH_MS, so that the next answer arrives before a value counts as old.
const POLL_MS = 25_000

interface Reading {
  seq: number
  at: number | null
  failed: boolean
}

const strips = ref<Strip[]>([])
const serverDown = ref(false)
const loaded = ref(false)
const refused = ref(0)
const readings = reactive(new Map<string, Reading>())
// Date.now() is not reactive: this makes freshness() re-run when a value expires.
const clock = ref(0)

let lastSeq = 0
let listSeq = 0
let answeredSeq = 0

function reading(id: string): Reading {
  if (!readings.has(id)) readings.set(id, { seq: 0, at: null, failed: false })
  return readings.get(id)!
}

// Records the request as the newest answer for the strip, unless a newer one is already applied.
function claim(id: string, seq: number): boolean {
  const entry = reading(id)
  if (seq < entry.seq) return false
  entry.seq = seq
  return true
}

function answered(seq: number): void {
  answeredSeq = Math.max(answeredSeq, seq)
  if (seq > listSeq) serverDown.value = false
}

function markRead(id: string): void {
  Object.assign(reading(id), { at: Date.now(), failed: false })
  setTimeout(() => clock.value++, FRESH_MS + 1)
}

function markFailed(id: string, seq: number): void {
  if (claim(id, seq)) reading(id).failed = true
}

function apply(strip: Strip, seq: number): boolean {
  if (!claim(strip.id, seq)) return false
  const index = strips.value.findIndex(({ id }) => id === strip.id)
  if (index < 0) strips.value.push(strip)
  else strips.value[index] = strip
  markRead(strip.id)
  return true
}

function applyList(list: Strip[], seq: number): void {
  const current = new Map(strips.value.map((strip) => [strip.id, strip]))
  const next: Strip[] = []
  for (const strip of list) {
    if (claim(strip.id, seq)) {
      next.push(strip)
      markRead(strip.id)
    } else {
      const newer = current.get(strip.id)
      if (!newer) reading(strip.id).at = Date.now()
      next.push(newer ?? strip)
    }
    current.delete(strip.id)
  }
  for (const [id, strip] of current) {
    if (claim(id, seq)) reading(id).failed = true
    else next.push(strip)
  }
  strips.value = next
}

async function refresh(): Promise<void> {
  const seq = ++lastSeq
  try {
    const list = await api.listStrips()
    answered(seq)
    if (seq < listSeq) return
    listSeq = seq
    applyList(list, seq)
    refused.value = list.refused ?? 0
    serverDown.value = false
    loaded.value = true
  } catch {
    if (seq < listSeq) return
    listSeq = seq
    if (seq > answeredSeq) serverDown.value = true
    for (const { id } of strips.value) markFailed(id, seq)
  }
}

async function refreshOne(id: string): Promise<void> {
  const seq = ++lastSeq
  try {
    const strip = await api.getStrip(id)
    answered(seq)
    apply(strip, seq)
  } catch {
    markFailed(id, seq)
  }
}

async function command(id: string, send: () => Promise<Strip>): Promise<ApiError | null> {
  const seq = ++lastSeq
  try {
    // A read sent after this command can hold the state from before it.
    const strip = await send()
    answered(seq)
    if (!apply(strip, seq)) void refreshOne(id)
    return null
  } catch (error) {
    if (!(error instanceof ApiError)) throw error
    void (error.kind === 'unreachable' ? refresh() : refreshOne(id))
    return error
  }
}

function freshness(id: string): Freshness {
  void clock.value
  const entry = readings.get(id)
  // Without the server nothing says that the strip is the problem: its value is only old.
  if (entry?.failed && !serverDown.value) return 'failed'
  if (!entry || entry.at === null) return 'never'
  return entry.failed || Date.now() - entry.at > FRESH_MS ? 'stale' : 'fresh'
}

const updatedAt = (id: string): number | null => readings.get(id)?.at ?? null

function startPolling(): () => void {
  const poll = () => {
    if (document.visibilityState !== 'hidden') void refresh()
  }
  const timer = setInterval(poll, POLL_MS)
  window.addEventListener('focus', poll)
  return () => {
    clearInterval(timer)
    window.removeEventListener('focus', poll)
  }
}

const store = {
  strips,
  serverDown,
  loaded,
  freshness,
  updatedAt,
  refused,
  refresh,
  refreshOne,
  setPower: (id: string, on: boolean) => command(id, () => api.setPower(id, on)),
  setBrightness: (id: string, value: number) => command(id, () => api.setBrightness(id, value)),
  startEffect: (id: string, effect: string, params?: Record<string, unknown>) =>
    command(id, () => api.startEffect(id, effect, params)),
  setSchedule: (id: string, changes: Partial<Schedule>) => command(id, () => api.setSchedule(id, changes)),
  startPolling,
}

export const useStrips = () => store
