import { describe, expect, it } from 'vitest'
import type { Schedule } from '../types'
import { scheduleSummary } from './scheduleSummary'

const schedule: Schedule = { enabled: true, on_at_sunset: false, on_time: '', sunset_offset: 0, off_time: '' }

describe('scheduleSummary', () => {
  it.each<[Partial<Schedule>, string]>([
    [{ enabled: false, on_time: '18:00' }, 'Not in use'],
    [{}, 'No times set'],
    [{ on_time: '18:00' }, 'Turns on at 18:00'],
    [{ off_time: '23:30' }, 'Turns off at 23:30'],
    [{ on_time: '18:00', off_time: '23:30' }, 'Turns on at 18:00, off at 23:30'],
    [{ on_at_sunset: true, on_time: '18:00' }, 'Turns on at sunset'],
    [{ on_at_sunset: true, sunset_offset: -15, off_time: '23:30' }, 'Turns on 15 min before sunset, off at 23:30'],
    [{ on_at_sunset: true, sunset_offset: 20 }, 'Turns on 20 min after sunset'],
  ])('%o reads %s', (changes, text) => {
    expect(scheduleSummary({ ...schedule, ...changes })).toBe(text)
  })
})
