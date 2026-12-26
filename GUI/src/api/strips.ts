import type { EffectSpec, Schedule, Strip, StripResult } from '../types'
import { ApiError, request } from './client'

const stripPath = (id: string) => `/led/strips/${encodeURIComponent(id)}`

const post = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })

const isStrip = (value: unknown): boolean => typeof (value as Strip | null | undefined)?.state === 'object'

async function field<T>(key: string, valid: (value: unknown) => boolean, path: string, init?: RequestInit): Promise<T> {
  const body = await request<Record<string, unknown> | null>(path, init)
  const value = body?.[key]
  if (!valid(value)) throw new ApiError('http')
  return value as T
}

const list = <T>(path: string) => field<T[]>('data', Array.isArray, path)
const one = (path: string, init?: RequestInit) => field<Strip>('data', isStrip, path, init)
const all = (command: string, body: unknown) =>
  field<StripResult[]>('results', Array.isArray, `/led/all/${encodeURIComponent(command)}`, post(body))

/** The connected strips, and how many were just refused for a wrong or missing key. */
export type StripList = Strip[] & { refused?: number }

export async function listStrips(): Promise<StripList> {
  const body = await request<{ data?: unknown; refused?: unknown } | null>('/led/strips')
  if (!Array.isArray(body?.data)) throw new ApiError('http')
  return Object.assign(body.data as Strip[], { refused: typeof body.refused === 'number' ? body.refused : 0 })
}
export const getStrip = (id: string) => one(stripPath(id))
export const listEffects = () => list<EffectSpec>('/led/effects')

export const setPower = (id: string, on: boolean) => one(`${stripPath(id)}/power`, post({ on }))

export const setBrightness = (id: string, value: number) =>
  one(`${stripPath(id)}/brightness`, post({ brightness: value }))

export const startEffect = (id: string, effect: string, params?: Record<string, unknown>) =>
  one(`${stripPath(id)}/effect`, post({ effect, params }))

export const setSchedule = (id: string, changes: Partial<Schedule>) =>
  one(`${stripPath(id)}/schedule`, post(changes))

export const allPower = (on: boolean) => all('set_online_state', { online: on })
export const allBrightness = (value: number) => all('set_brightness', { brightness: value })
export const allEffect = (effect: string, params: Record<string, unknown> = {}) => all(effect, params)
