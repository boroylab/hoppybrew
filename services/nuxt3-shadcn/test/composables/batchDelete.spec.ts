/**
 * The question asked before a batch is deleted (#497, #238).
 */
import { describe, expect, it } from 'vitest'
import { batchDeleteQuestion, suggestsPuttingBack, takenFromStock } from '@/composables/batchDelete'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'

describe('batchDeleteQuestion', () => {
  it('names the batch the way the header does, not as the placeholder "Batch"', () => {
    const question = batchDeleteQuestion({
      batch_name: 'Batch',
      batch_number: '32',
      status: 'conditioning',
      recipe: { name: 'Abbey Tripel' } as any,
    })
    expect(question.title).toBe('Delete "Abbey Tripel (batch #32)"?')
    expect(question.description).toContain('cannot be undone')
  })

  it('says a fermenting batch is fermenting, and no other', () => {
    for (const status of ['planning', 'brewing', 'fermenting', 'conditioning', 'complete', 'archived']) {
      const { description } = batchDeleteQuestion({ batch_name: 'Mild', batch_number: '3', status: status as any })
      expect(description.includes('fermenting right now'), status).toBe(status === 'fermenting')
    }
  })

  it('still makes sense with nothing to name the batch by', () => {
    expect(batchDeleteQuestion(null).title).toBe('Delete this batch?')
  })
})

describe('what is said about the stock', () => {
  it('counts what the batch took, not what an import took or what is still to take', () => {
    const line = (status: BatchStockLine['status']) =>
      ({ name: status, status, taken: { quantity: 2, unit: 'kg', stock_item_name: 'Pale Malt' } }) as BatchStockLine
    expect(takenFromStock([line('open'), line('taken'), line('imported')]).map((l) => l.name)).toEqual(['taken'])
  })

  it('does not offer to put back what came from no stock item', () => {
    const line = { name: 'Pale Malt', status: 'taken', taken: { quantity: 2, unit: 'kg', stock_item_name: null } }
    expect(takenFromStock([line as BatchStockLine])).toEqual([])
  })

  it('suggests putting it back only for a batch that is still planned', () => {
    expect(suggestsPuttingBack({ status: 'planning' })).toBe(true)
    for (const status of ['brewing', 'fermenting', 'conditioning', 'complete', 'archived']) {
      expect(suggestsPuttingBack({ status: status as any }), status).toBe(false)
    }
  })
})
