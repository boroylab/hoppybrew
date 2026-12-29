/**
 * When the wort is cold enough to pitch, and when it is too cold (#260).
 *
 * The aim is the yeast's own range; without one, the first step of the
 * batch's fermentation plan; and only with neither, a general figure for the
 * kind of yeast, which is said to be one and never shown as "ready".
 */
import type { BrewDayYeastLine } from '@/composables/brewDay'
import { isLagerYeast } from '@/lib/yeastPitch'

export interface PitchingRange {
  min: number
  max: number
  source: 'yeast' | 'plan' | 'general'
  /** Which general figure it is. */
  kind: 'ale' | 'lager'
}

/** Most packets of ale and lager yeast name a range close to these, in °C. */
const GENERAL = { ale: { min: 18, max: 22 }, lager: { min: 8, max: 14 } } as const
/** A fermentation plan names one temperature; this close to it is at it. */
const PLAN_SLACK_C = 2
/** Kveik works at 40 °C; a "range" above this was written in Fahrenheit. */
const YEAST_MAX_C = 45

const degrees = (value: unknown): number | null => {
  if (value === null || value === undefined || value === '') return null
  const n = Number(value)
  return Number.isFinite(n) && n > 0 && n <= YEAST_MAX_C ? n : null
}

/** A yeast's own range; without its lowest figure, the lager one stands in. */
function yeastRange(yeast: BrewDayYeastLine): { min: number; max: number } | null {
  const max = degrees(yeast.max_temperature)
  if (max === null) return null
  const min = degrees(yeast.min_temperature) ?? Math.min(GENERAL.lager.min, max)
  return min <= max ? { min, max } : null
}

/** The lowest temperature of yeasts that do not say their highest, or null. */
function lowestOnly(yeasts: BrewDayYeastLine[]): number | null {
  const lowest = yeasts
    .filter((yeast) => degrees(yeast.max_temperature) === null)
    .map((yeast) => degrees(yeast.min_temperature))
    .filter((min) => min !== null)
  return lowest.length ? Math.max(...lowest) : null
}

/** What to chill to, for these yeasts and this plan (°C of its first step). */
export function pitchingRange(
  yeasts: BrewDayYeastLine[],
  planStart: number | string | null | undefined
): PitchingRange {
  const kind = yeasts.some(isLagerYeast) ? 'lager' : 'ale'
  const ranges = yeasts.map(yeastRange).filter((r) => r !== null)
  if (ranges.length) {
    // Two yeasts: where both work, or the first one's where they never do.
    const min = Math.max(...ranges.map((r) => r.min))
    const max = Math.min(...ranges.map((r) => r.max))
    return { ...(min <= max ? { min, max } : ranges[0]!), source: 'yeast', kind }
  }
  // Only a lowest figure: colder is too cold, and how warm is not known.
  const lowest = lowestOnly(yeasts) ?? 0
  const start = degrees(planStart)
  if (start !== null && start + PLAN_SLACK_C >= lowest) {
    return { min: Math.max(lowest, start - PLAN_SLACK_C), max: start + PLAN_SLACK_C, source: 'plan', kind }
  }
  const { min, max } = GENERAL[kind]
  if (!lowest) return { min, max, source: 'general', kind }
  return { min: lowest, max: Math.max(max, lowest + max - min), source: 'general', kind }
}

/**
 * - `check`: no liquid wort has this temperature
 * - `warm` / `cold`: keep chilling, or let it warm up again
 * - `likely`: right for most yeasts, but nothing is known about this one
 * - `ready`: in the yeast's range, or at the plan's first step
 */
export type PitchingState = 'check' | 'warm' | 'cold' | 'likely' | 'ready'

export function pitchingState(
  temperature: number | null,
  range: PitchingRange
): PitchingState | null {
  if (temperature === null || !Number.isFinite(temperature)) return null
  // Strong wort boils a little above 100 °C.
  if (temperature < 0 || temperature > 105) return 'check'
  if (temperature > range.max) return 'warm'
  if (temperature < range.min) return 'cold'
  return range.source === 'general' ? 'likely' : 'ready'
}
