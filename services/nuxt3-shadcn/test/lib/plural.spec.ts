/**
 * `plural` and `withIds` (#600 item 4, #595 item 6).
 *
 * Counts read "1 items", "1 product(s)", "1 weeks ago" in a dozen places;
 * `plural` words a count once. `withIds` keeps the rows a Select can offer:
 * one with no id would have been bound to `''`, which radix refuses.
 */
import { describe, expect, it } from 'vitest'

import { beerStyleRefreshSummary } from '@/composables/beerStyleList'
import { relativeTo } from '@/composables/fermentationPlanFormat'
import { plural } from '@/lib/plural'
import { withIds } from '@/lib/withIds'

describe('plural', () => {
  it('says one thing in the singular and any other count in the plural', () => {
    expect(plural(1, 'item')).toBe('1 item')
    expect(plural(0, 'item')).toBe('0 items')
    expect(plural(2, 'item')).toBe('2 items')
  })

  it('takes an irregular plural', () => {
    expect(plural(1, 'batch', 'batches')).toBe('1 batch')
    expect(plural(3, 'batch', 'batches')).toBe('3 batches')
  })
})

describe('counts the app words (#600 item 4)', () => {
  it('"in 1 hour" for a plan step an hour away', () => {
    expect(relativeTo('2026-12-20T13:10:00Z', '2026-12-20T12:00:00Z')).toBe('in 1 hour')
    expect(relativeTo('2026-12-20T15:00:00Z', '2026-12-20T12:00:00Z')).toBe('in 3 hours')
  })

  it('"1 style in total" after a style refresh', () => {
    expect(beerStyleRefreshSummary({ total_count: 1 } as never)).toBe('nothing changed · 1 style in total')
  })
})

describe('withIds', () => {
  it('drops the rows with no id and keeps the order of the rest', () => {
    const rows = [{ id: 2, name: 'B' }, { name: 'none' }, { id: null, name: 'null' }, { id: 1, name: 'A' }]
    expect(withIds(rows).map((r) => r.name)).toEqual(['B', 'A'])
  })
})
