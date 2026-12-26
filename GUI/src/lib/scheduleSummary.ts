import { strings } from '../strings'
import type { Schedule } from '../types'

/** The schedule in one line, worded so that it cannot be read as the state of the strip. */
export function scheduleSummary(schedule: Schedule): string {
  if (!schedule.enabled) return strings.scheduleNotInUse
  const { on_at_sunset: sunset, on_time: onTime, off_time: offTime, sunset_offset: offset } = schedule
  const events: string[] = []
  if (sunset) {
    if (offset < 0) events.push(strings.scheduleOnBefore(-offset))
    else events.push(offset ? strings.scheduleOnAfter(offset) : strings.scheduleOnAtSunset)
  } else if (onTime) events.push(strings.scheduleOnAt(onTime))
  if (offTime) events.push(strings.scheduleOffAt(offTime))
  return events.length ? strings.scheduleTurns(events.join(', ')) : strings.scheduleNoTimes
}
