/**
 * How long a misc is in: spice, fruit, finings, an additive of a cider (#316).
 *
 * `time` is stored in minutes, for the fermenter too: that is what Brewfather's
 * import and BeerXML give, 10080 for 7 days. A brewer thinks in days there, so
 * the boxes ask for days and the pages say days. The server's rule is in
 * `modules/dry_hop_time.py`.
 *
 * A number typed before the box asked for days cannot be told apart: a 7 at
 * Secondary may be days or minutes. It stays "7 min", as it is stored, and the
 * edit window shows it with "min" beside it, which can be changed to days.
 */
import { DAY, daysText, minutesText, shownMinutes } from '@/lib/hopTime'
import { tx } from '@/lib/translate'

export type TimeUnit = 'min' | 'days'

export interface TimedAddition {
  use?: unknown
  time?: unknown
  display_time?: unknown
}

/** Where an addition stays for days: the fermenter, before, during and after. */
export const isFermenterUse = (use: unknown): boolean =>
  /^\s*(primary|secondary|tertiary|ferment|must|stabili[sz]e)/i.test(String(use ?? ''))

/** The unit the time box starts with. */
export const timeUnitFor = (use: unknown): TimeUnit => (isFermenterUse(use) ? 'days' : 'min')

/** The stored time in minutes. A 7 beside the text "7 days" is those days. */
export function additionMinutes({ time, display_time }: TimedAddition): number | undefined {
  if (time === null || time === undefined || time === '') return undefined
  const number = Number(time)
  if (!Number.isFinite(number)) return undefined
  const shown = shownMinutes(display_time)
  const isDays = shown !== undefined && Math.abs(number * DAY - shown) <= 0.25 * shown
  return number > 0 && isDays ? number * DAY : number
}

/** What a box holds, in the unit beside it, as minutes. */
export const minutesFrom = (typed: number, unit: TimeUnit): number =>
  unit === 'days' ? Math.round(typed * DAY * 100) / 100 : typed

/** The stored time as the edit window opens it: whole quarters of a day in days. */
export function additionTimeBox(row: TimedAddition): { time: number | undefined; unit: TimeUnit } {
  const minutes = additionMinutes(row)
  const inDays = isFermenterUse(row.use) && (!minutes || minutes >= DAY || minutes % (DAY / 4) === 0)
  return inDays ? { time: minutes && minutes / DAY, unit: 'days' } : { time: minutes, unit: 'min' }
}

/** "7 days", "12 hours", "15 min"; '' without a time. */
export function additionTimeText(row: TimedAddition): string {
  const { time, unit } = additionTimeBox(row)
  if (time === undefined) return ''
  if (unit === 'days') return time ? daysText(time) : ''
  return time === 0 ? tx('Flameout') : minutesText(time)
}
