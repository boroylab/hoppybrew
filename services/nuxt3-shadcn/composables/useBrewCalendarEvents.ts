/**
 * The calendar's brew-cycle events. Which days a batch has, and which of them
 * are estimates, is decided on the server (`modules/batch_dates.py`, #241) for
 * the calendar, the timeline and the dashboard alike; this gives them their
 * name and colour.
 */
import type { BatchDates, BatchDay } from '~/composables/useBatches'
import { beverageTypeDefinition } from '@/lib/beverageTypes'
import { tx } from '@/lib/translate'

export type EventType =
  | 'brew-day'
  | 'dry-hop'
  | 'cold-crash'
  | 'package'
  | 'ready'
  | 'delivery'
  | 'task'

export interface CalendarEvent {
  id: string
  date: string // YYYY-MM-DD
  type: EventType
  title: string
  subtitle: string
  bgClass: string
  dotClass: string
  link: string
  /** Worked out from the fermentation profile or the recipe. */
  estimated?: boolean
}

export interface BrewStep {
  type: EventType
  day: BatchDay['type']
  label: string
  bgClass: string
  dotClass: string
}

export const BREW_STEPS: BrewStep[] = [
  { type: 'brew-day', day: 'brew_day', label: tx('Brew Day'), bgClass: 'bg-stage-brewing', dotClass: 'bg-stage-brewing' },
  { type: 'dry-hop', day: 'dry_hop', label: tx('Dry Hop'), bgClass: 'bg-hop', dotClass: 'bg-hop' },
  { type: 'cold-crash', day: 'cold_crash', label: tx('Cold Crash'), bgClass: 'bg-stage-conditioning', dotClass: 'bg-stage-conditioning' },
  { type: 'package', day: 'keg_day', label: tx('Package / Keg'), bgClass: 'bg-stage-packaging', dotClass: 'bg-stage-packaging' },
  // Gold, a beer in the glass: the green of a finished batch is the dry hop's.
  { type: 'ready', day: 'ready', label: tx('Ready to Drink'), bgClass: 'bg-malt', dotClass: 'bg-malt' },
]

/** The fields of a batch the calendar reads (`Batch` from useBatches fits). */
export interface CalendarBatch {
  id: number | string
  batch_name?: string | null
  batch_number?: string | number | null
  beverage_type?: string | null
}

/** What the day is called, and whether it is an estimate. */
export const estimateLabel = (label: string, estimated: boolean) =>
  estimated ? tx('{0} (estimate)', [label]) : label

export function toDateStr(d: Date): string {
  const y = d.getFullYear()
  const m = String(d.getMonth() + 1).padStart(2, '0')
  const day = String(d.getDate()).padStart(2, '0')
  return `${y}-${m}-${day}`
}

/** Every batch event the calendar shows, in batch order. */
export function buildBatchEvents(
  batches: CalendarBatch[],
  dates: Record<string, BatchDates>
): CalendarEvent[] {
  return batches.flatMap((batch) => {
    const title = batch.batch_name || tx('Batch #{0}', [batch.batch_number ?? batch.id])
    return (dates[String(batch.id)]?.dates ?? []).map((day, i): CalendarEvent => {
      const step = BREW_STEPS.find((s) => s.day === day.type)
      // A cider has its must day then.
      const name = step?.day === 'brew_day' ? beverageTypeDefinition(batch.beverage_type).brewDay.name : step?.label
      const label = estimateLabel(name ?? day.title, day.estimated)
      return {
        id: `batch-${batch.id}-${day.type}-${day.task_id ?? i}`,
        date: day.date,
        type: step?.type ?? 'task',
        title,
        subtitle: day.done ? `✓ ${label}` : label,
        bgClass: day.done ? 'bg-good' : step?.bgClass ?? 'bg-neutral',
        dotClass: day.done ? 'bg-good' : step?.dotClass ?? 'bg-neutral',
        link: `/batches/${batch.id}`,
        estimated: day.estimated,
      }
    })
  })
}
