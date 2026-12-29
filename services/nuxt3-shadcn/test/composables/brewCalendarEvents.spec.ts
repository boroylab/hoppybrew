/**
 * The batch events of the calendar and of the exported calendar file. Which
 * days a batch has is the server's rule (`tests/test_modules/test_batch_dates.py`):
 * what these hold is that nothing is added to them here (#241).
 */
import { describe, it, expect } from 'vitest'
import { buildBatchEvents } from '@/composables/useBrewCalendarEvents'
import type { BatchDay, BatchPhase } from '@/composables/useBatches'
import { buildBatchesIcs } from '@/lib/batchTimeline'

const day = (type: BatchDay['type'], date: string, over: Partial<BatchDay> = {}): BatchDay =>
  ({ type, date, title: type, task_id: null, done: false, estimated: false, ...over })

const events = (...dates: BatchDay[]) =>
  buildBatchEvents([{ id: 7, batch_name: 'Orchard cider' }], { '7': { dates, phases: [] } })

describe('buildBatchEvents', () => {
  it('shows the days the batch has and no other', () => {
    expect(events(day('brew_day', '2026-12-01'), day('keg_day', '2026-12-18')).map((e) => [e.type, e.date, e.subtitle])).toEqual([
      ['brew-day', '2026-12-01', 'Brew Day'],
      ['package', '2026-12-18', 'Package / Keg'],
    ])
    expect(buildBatchEvents([{ id: 8, batch_name: 'Mild' }], {})).toEqual([])
  })

  it('calls the first day of a cider its must day, here, on the timeline and in the file', () => {
    const dates = { '7': { dates: [day('brew_day', '2026-12-01', { task_id: 1 })], phases: [{ key: 'brew' as const, start: '2026-12-01', end: '2026-12-02', estimated: false, current: false }] } }
    const batch = { id: '7', batch_name: 'Dry one' }
    expect(buildBatchEvents([{ ...batch, beverage_type: 'cider' }], dates)[0].subtitle).toBe('Must day')
    expect(buildBatchEvents([{ ...batch, beverage_type: 'beer' }], dates)[0].subtitle).toBe('Brew Day')
    expect(buildBatchesIcs([{ ...batch, beverage_type: 'cider' }], dates)).toContain('SUMMARY:Dry one - Must day')
  })

  it('says which day is an estimate, and which is done', () => {
    const [crash, hop] = events(day('cold_crash', '2026-12-10', { estimated: true }), day('dry_hop', '2026-12-05', { task_id: 3, done: true }))
    expect(crash).toMatchObject({ subtitle: 'Cold Crash (estimate)', estimated: true })
    expect(hop).toMatchObject({ subtitle: '✓ Dry Hop', bgClass: 'bg-good', estimated: false })
  })

  it('shows a task by its own name, and two on one day apart', () => {
    const found = events(day('task', '2026-12-05', { task_id: 3, title: 'Buy hoses' }), day('dry_hop', '2026-12-05'), day('dry_hop', '2026-12-05'))
    expect(found[0]).toMatchObject({ type: 'task', subtitle: 'Buy hoses', title: 'Orchard cider', link: '/batches/7' })
    expect(new Set(found.map((e) => e.id)).size).toBe(3)
  })
})

describe('buildBatchesIcs', () => {
  const phase = (key: BatchPhase['key'], start: string, end: string | null, over: Partial<BatchPhase> = {}): BatchPhase =>
    ({ key, start, end, estimated: false, current: false, ...over })
  const now = new Date('2026-12-26T12:00:00Z')
  const spans = (ics: string | null) =>
    [...(ics ?? '').matchAll(/DATE:(\d+)\r\nDTEND;VALUE=DATE:(\d+)\r\nSUMMARY:(.*)\r\n/g)].map((m) => m.slice(1))

  it('starts the conditioning of a cider on the day it was packaged', () => {
    const phases = [
      phase('brew', '2026-11-29', '2026-11-30'),
      phase('fermentation', '2026-11-29', '2026-12-20'),
      phase('conditioning', '2026-12-20', null, { current: true }),
    ]
    expect(spans(buildBatchesIcs([{ id: '7', batch_name: 'Dry, still' }], { '7': { dates: [], phases } }, now))).toEqual([
      ['20261129', '20261130', 'Dry\\, still - Brew Day'],
      ['20261129', '20261220', 'Dry\\, still - Fermentation'],
      // Up to today: when it ends is not known.
      ['20261220', '20261227', 'Dry\\, still - Conditioning'],
    ])
  })

  it('keeps the name of an event whose day moved, so a calendar replaces it (#411)', () => {
    const uids = (brew: string, end: string) =>
      [...buildBatchesIcs([{ id: '7', batch_name: 'Pils' }], { '7': { dates: [], phases: [phase('brew', brew, end), phase('fermentation', end, null)] } }, now)!.matchAll(/UID:(.*)\r\n/g)].map((m) => m[1])
    expect(uids('2027-01-03', '2027-01-04')).toEqual(['hoppybrew-7-brewday', 'hoppybrew-7-fermentation'])
    expect(uids('2027-01-10', '2027-01-11')).toEqual(uids('2027-01-03', '2027-01-04'))
  })

  it('says what is an estimate, and has no file without a day', () => {
    const phases = [phase('cold_crash', '2027-01-04', '2027-01-06', { estimated: true })]
    expect(spans(buildBatchesIcs([{ id: '7', batch_name: 'Pils' }], { '7': { dates: [], phases } }, now))).toEqual([
      ['20270104', '20270106', 'Pils - Cold Crash (estimate)'],
    ])
    expect(buildBatchesIcs([{ id: '7', batch_name: 'Pils' }], {}, now)).toBeNull()
  })
})
