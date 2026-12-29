/**
 * How long a hop is in: minutes, and days for a dry hop.
 *
 * A recipe imported from BeerXML by HoppyBrew 2.17.0 or older holds the minutes
 * of a dry hop instead, 4320 for 3 days. The rule that tells the two apart is
 * the server's `modules/dry_hop_time.py`, for a stored row (#222, #223).
 */
import { plural } from '@/lib/plural'
import { tx } from '@/lib/translate'

export const DAY = 24 * 60
/** Nobody dry hops for more than a year: a number above this is minutes. */
const MOST_DAYS = 365
const SHOWN = /^\s*(\d+(?:[.,]\d+)?)\s*(min|h|day|week)/i
const SHOWN_MINUTES: Record<string, number> = { min: 1, h: 60, day: DAY, week: 7 * DAY }

export interface TimedHop {
  use?: unknown
  time?: unknown
  display_time?: unknown
}

/** "Dry Hop", "dry hop", "Dry-hop": the use of a dry-hop addition. */
export const isDryHop = (use: unknown): boolean => /dry/i.test(String(use ?? ''))

/** The minutes a text such as "3 days" stands for. */
export function shownMinutes(shown: unknown): number | undefined {
  const [, count, unit] = SHOWN.exec(String(shown ?? '')) ?? []
  return count && unit ? Number(count.replace(',', '.')) * SHOWN_MINUTES[unit.toLowerCase()]! : undefined
}

function daysOf(time: number, shown: unknown): number {
  const minutes = shownMinutes(shown)
  if (minutes !== undefined) {
    const alike = (value: number) => Math.abs(value - minutes) <= 0.25 * minutes
    if (alike(time * DAY)) return time
    if (alike(time)) return time / DAY
  }
  return time > MOST_DAYS ? time / DAY : time
}

/** The hop's time: days for a dry hop, minutes for another; undefined without one. */
export function hopTime({ use, time, display_time }: TimedHop): number | undefined {
  if (time === null || time === undefined || time === '') return undefined
  const number = Number(time)
  if (!isDryHop(use) || !Number.isFinite(number)) return number
  return daysOf(number, display_time)
}

/** Minutes as they are read: "15 min", and "7 days" for an addition to the fermenter. */
export const minutesText = (minutes: number): string =>
  minutes >= DAY ? daysText(minutes / DAY) : tx('{0} min', [minutes])

/** "5 days", or "12 hours" when it is less than a day; '' without a time. */
export function dryHopText(hop: TimedHop): string {
  const days = hopTime(hop)
  return !days || !Number.isFinite(days) ? '' : daysText(days)
}

/** Days as they are read: "5 days", "12 hours". */
export function daysText(days: number): string {
  const rounded = (value: number) => Math.round(value * 10) / 10
  return days < 1 ? plural(rounded(days * 24), 'hour') : plural(rounded(days), 'day')
}
