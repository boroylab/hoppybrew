/**
 * The readings a figure may be worked out from (part of
 * `composables/useFermentationSeries`' chart).
 *
 * The server decides which these are (`modules/readings_that_count.py`) and
 * marks the rest: a reading dated in the future (`in_future`, #313), and a
 * gravity or temperature no beer has (`impossible`, #312). `chart-data` has
 * them left out already; this does the same for the plain list of readings.
 */
import type { FermentationReading } from '@/composables/useFermentationReadings'

type Judged = Partial<
  Pick<
    FermentationReading,
    'excluded' | 'in_future' | 'impossible' | 'gravity' | 'temperature' | 'ph' | 'pressure_bar' | 'notes'
  >
>

const saysSomething = (r: Judged) =>
  [r.gravity, r.temperature, r.ph, r.pressure_bar].some((value) => value != null) || !!r.notes

/** Without hidden and future readings, and without values that cannot be right. */
export function countedReadings<T extends Judged>(readings: T[]): T[] {
  return readings.flatMap((r) => {
    if (r.excluded || r.in_future) return []
    if (!r.impossible?.length) return [r]
    const left = { ...r }
    for (const value of r.impossible) left[value] = null
    return saysSomething(left) ? [left] : []
  })
}
