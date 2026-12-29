/**
 * Edit Order adds a note after the ones a line has, and an emptied box empties
 * the field (#267). The note replaced every line's notes, and an emptied
 * tracking number was left out of the request while the page said "Order
 * updated".
 */
import { describe, expect, it } from 'vitest'

import { orderEdits, withNote, type OrderEditForm } from '@/composables/orderDetail'
import { wantedItemUpdateRequestBody } from '@/composables/inventoryLedger/requestBodies'

const OPENED: OrderEditForm = {
  order_reference: 'ORD-1',
  supplier_id: 5,
  tracking_number: '1Z999',
  expected_delivery: '2026-06-01',
  notes: '',
}
/** What is sent for a line when the form is saved with these changes. */
const sent = (changes: Partial<OrderEditForm>, opened = OPENED) =>
  wantedItemUpdateRequestBody(orderEdits(opened, { ...opened, ...changes }))

describe('Edit Order (#267)', () => {
  it('sends an emptied field empty', () => {
    expect(sent({ tracking_number: '', expected_delivery: '', supplier_id: 0 })).toEqual({
      tracking_number: null,
      expected_delivery: null,
      ordered_from_supplier_id: null,
    })
  })

  it('sends only what was changed, so lines that differ stay as they are', () => {
    expect(sent({ tracking_number: '1Z888' })).toEqual({ tracking_number: '1Z888' })
    expect(sent({ supplier_id: 7 })).toEqual({ ordered_from_supplier_id: 7 })
    expect(sent({})).toEqual({})
    const without = { ...OPENED, supplier_id: null }
    expect(sent({ supplier_id: 0 }, without)).toEqual({})
  })

  it('puts a note after the ones there are, once', () => {
    expect(withNote('From the test shop', 'Two parcels')).toBe('From the test shop\nTwo parcels')
    expect(withNote(null, 'Two parcels')).toBe('Two parcels')
    expect(withNote('', 'Two parcels')).toBe('Two parcels')
    expect(withNote('From the test shop\nTwo parcels', 'Two parcels')).toBe('From the test shop\nTwo parcels')
  })
})
