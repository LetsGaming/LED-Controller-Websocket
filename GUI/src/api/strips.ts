import type { EffectSpec, Strip, StripResult } from '../types'
import { request } from './client'

const stripPath = (id: string) => `/led/strips/${encodeURIComponent(id)}`

const post = (body: unknown): RequestInit => ({ method: 'POST', body: JSON.stringify(body) })

async function data<T>(path: string, init?: RequestInit): Promise<T> {
  return (await request<{ data: T }>(path, init)).data
}

async function all(command: string, body: unknown): Promise<StripResult[]> {
  return (await request<{ results: StripResult[] }>(`/led/all/${encodeURIComponent(command)}`, post(body))).results
}

export const listStrips = () => data<Strip[]>('/led/strips')
export const getStrip = (id: string) => data<Strip>(stripPath(id))
export const listEffects = () => data<EffectSpec[]>('/led/effects')

export const setPower = (id: string, on: boolean) => data<Strip>(`${stripPath(id)}/power`, post({ on }))

export const setBrightness = (id: string, value: number) =>
  data<Strip>(`${stripPath(id)}/brightness`, post({ brightness: value }))

export const startEffect = (id: string, effect: string, params?: Record<string, unknown>) =>
  data<Strip>(`${stripPath(id)}/effect`, post({ effect, params }))

export const allPower = (on: boolean) => all('set_online_state', { online: on })
export const allBrightness = (value: number) => all('set_brightness', { brightness: value })
export const allEffect = (effect: string, params: Record<string, unknown> = {}) => all(effect, params)
