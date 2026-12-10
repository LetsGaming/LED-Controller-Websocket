export type Rgb = [number, number, number]

export interface Schedule {
  enabled: boolean
  on_at_sunset: boolean
  /** HH:MM, or empty for never. */
  on_time: string
  /** Minutes. Negative is before sunset. */
  sunset_offset: number
  off_time: string
}

export interface StripState {
  on: boolean
  brightness: number
  rgb_color: Rgb | null
  effect: string | null
  params: Record<string, unknown>
  /** Missing when the strip has no schedule. */
  schedule?: Schedule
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
