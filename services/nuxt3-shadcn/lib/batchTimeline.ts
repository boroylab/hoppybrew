/**
 * A batch's phases on the timeline and in the exported calendar file. The days
 * come from the server (`modules/batch_dates.py`, #241), like the calendar's.
 */
import type { Batch, BatchDates, BatchPhase } from '@/composables/useBatches'
import { calendarDay } from '@/composables/calendarDay'
import { estimateLabel } from '@/composables/useBrewCalendarEvents'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

/** The phases in order, in the calendar's colours. */
export const BATCH_PHASES: { key: BatchPhase['key']; label: string; bgClass: string }[] = [
  { key: 'brew', label: tx('Brew Day'), bgClass: 'bg-stage-brewing' },
  { key: 'fermentation', label: tx('Fermentation'), bgClass: 'bg-stage-fermenting' },
  { key: 'cold_crash', label: tx('Cold Crash'), bgClass: 'bg-stage-conditioning/60' },
  { key: 'conditioning', label: tx('Conditioning'), bgClass: 'bg-stage-conditioning' },
  { key: 'ready', label: tx('Ready to Drink'), bgClass: 'bg-stage-complete' },
]

/** `beverageType`: a cider has its must day first. */
export const phaseLabel = (phase: BatchPhase, beverageType?: unknown): string =>
  estimateLabel(
    phase.key === 'brew' ? beverageTypeDefinition(beverageType).brewDay.name : BATCH_PHASES.find((p) => p.key === phase.key)!.label,
    phase.estimated
  )

/** The day `days` after a `YYYY-MM-DD`. */
export function dayAfter(day: string, days = 1): string {
  const date = new Date(`${day}T12:00:00`)
  date.setDate(date.getDate() + days)
  return calendarDay(date)!
}

/**
 * The day after the last one to draw. A phase whose end is not known runs until
 * today while the batch is in it; of any other only the first day is known.
 */
export function phaseEnd(phase: BatchPhase, today: string): string {
  if (phase.end) return phase.end
  return dayAfter(phase.current && phase.start < today ? today : phase.start)
}

/**
 * An event's name: the batch and the phase, never a date. A calendar replaces
 * the event of that name, so one that moves is not there twice (#411).
 */
const UID: Record<BatchPhase['key'], string> = {
  brew: 'brewday',
  fermentation: 'fermentation',
  cold_crash: 'coldcrash',
  conditioning: 'conditioning',
  ready: 'ready',
}

const compact = (day: string) => day.replace(/-/g, '')
const icsText = (text: string) => text.replace(/([\\;,])/g, '\\$1').replace(/\r?\n/g, ' ')

/** The batches' phases as an iCalendar file; null when there are none. */
export function buildBatchesIcs(
  batches: Pick<Batch, 'id' | 'batch_name' | 'beverage_type'>[],
  dates: Record<string, BatchDates>,
  now = new Date()
): string | null {
  const stamp = now.toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')
  const today = calendarDay(now)!
  const events = batches.flatMap((batch) => {
    const phases = dates[String(batch.id)]?.phases ?? []
    return phases.flatMap((phase) => [
      'BEGIN:VEVENT',
      `UID:hoppybrew-${batch.id}-${UID[phase.key]}`,
      `DTSTAMP:${stamp}`,
      `DTSTART;VALUE=DATE:${compact(phase.start)}`,
      `DTEND;VALUE=DATE:${compact(phaseEnd(phase, today))}`,
      `SUMMARY:${icsText(`${batch.batch_name || 'Batch'} - ${phaseLabel(phase, batch.beverage_type)}`)}`,
      'END:VEVENT',
    ])
  })
  if (!events.length) return null
  return [
    'BEGIN:VCALENDAR',
    'VERSION:2.0',
    'PRODID:-//HoppyBrew//Batch Schedules//EN',
    'CALSCALE:GREGORIAN',
    'METHOD:PUBLISH',
    ...events,
    'END:VCALENDAR',
  ].join('\r\n')
}
