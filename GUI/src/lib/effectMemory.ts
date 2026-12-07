const key = (stripId: string, effect: string) => `led.params.${stripId}.${effect}`

export function loadParams(stripId: string, effect: string): Record<string, unknown> {
  try {
    const value: unknown = JSON.parse(localStorage.getItem(key(stripId, effect)) ?? '{}')
    return typeof value === 'object' && value !== null && !Array.isArray(value)
      ? (value as Record<string, unknown>)
      : {}
  } catch {
    return {}
  }
}

export function saveParams(stripId: string, effect: string, params: Record<string, unknown>): void {
  try {
    localStorage.setItem(key(stripId, effect), JSON.stringify(params))
  } catch {
    // Storage can be full or blocked; the effect then starts with its defaults.
  }
}
