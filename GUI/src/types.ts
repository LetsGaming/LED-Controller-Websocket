export type Rgb = [number, number, number]

export interface StripState {
  on: boolean
  brightness: number
  rgb_color: Rgb | null
  effect: string | null
  params: Record<string, unknown>
}

export interface Strip {
  id: string
  name: string
  state: StripState
}

export interface ParamSpec {
  name: string
  min: number
  max: number
  default: number
  label: string
}

export interface EffectSpec {
  name: string
  label: string
  color: 'none' | 'one' | 'two' | 'list'
  params: ParamSpec[]
}

export interface StripResult {
  id: string
  name: string
  ok: boolean
  error: { code: string; message: string } | null
}
