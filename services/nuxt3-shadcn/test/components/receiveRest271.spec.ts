/**
 * Less arrived than was ordered (#271): the brewer is asked what is with the
 * rest. 200 g received of 500 g closed the whole line without a word.
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'

import ReceiveRestQuestion from '@/components/inventory/ReceiveRestQuestion.vue'
import { receiveOrderRequestBody } from '@/composables/inventoryLedger/requestBodies'
import { missingText, restUnanswered, stillToCome } from '@/composables/receiveRest'
import { receiveBody, receiveCostNote } from '@/composables/receiveCost'
import { emptyReceiveForm, receiveFormFor } from '@/composables/shoppingList'
import type { ReceiveOrderInput, WantedItem } from '@/composables/useInventoryLedger'

const PACK = { id: 4, price: 5, package_size: '100g', package_unit: 'g', package_size_value: 100 }
const item = (over: Partial<WantedItem> = {}) => ({ id: 1, quantity: 500, unit: 'g', order_cost: 20, ...over }) as WantedItem
const form = (received_quantity: number, unit = 'g', more: Partial<ReceiveOrderInput> = {}): ReceiveOrderInput => ({
  ...emptyReceiveForm(), received_quantity, unit, ...more,
})

describe('what is missing', () => {
  it.each([
    ['part of it came', item(), form(200), '300 g'],
    ['all of it came', item(), form(500), ''],
    ['more came', item(), form(510), ''],
    ['counted in another unit', item(), form(0.2, 'kg'), '0.3 kg'],
    ['a pound as grams', item({ quantity: 1, unit: 'lb' }), form(453.6), ''],
    ['packs of a known size', item({ quantity: 3, unit: 'pkg', linked_product: PACK }), form(200), '100 g'],
    ['packs nobody knows the size of', item({ quantity: 3, unit: 'pkg' }), form(200), ''],
    ['nothing typed yet', item(), form(0), ''],
  ])('%s', (_name, row, received, missing) => {
    expect(missingText(row, received)).toBe(missing)
  })

  it('has to be answered before it is received', () => {
    expect(restUnanswered(item(), form(200))).toBe(true)
    expect(restUnanswered(item(), form(200, 'g', { rest: 'to_come' }))).toBe(false)
    expect(restUnanswered(item(), form(500))).toBe(false)
  })
})

describe('the question', () => {
  const ask = (row: WantedItem, received: ReceiveOrderInput) =>
    mount(ReceiveRestQuestion, { props: { item: row, form: received } })

  it('is not there when everything came', () => {
    expect(ask(item(), form(500)).find('fieldset').exists()).toBe(false)
  })

  it('sends the answer', async () => {
    const received = form(200)
    const question = ask(item(), received)
    expect(question.get('legend').text()).toBe('300 g missing')
    expect(question.findAll('input').map((i) => i.attributes('value'))).toEqual(['to_come', 'not_paid', 'paid'])
    expect(receiveOrderRequestBody(received)).not.toHaveProperty('rest')

    await question.get('input[value="to_come"]').setValue(true)
    expect(receiveOrderRequestBody(received)).toHaveProperty('rest', 'to_come')
  })

  it('does not ask about the money of a line without a cost', () => {
    const question = ask(item({ order_cost: null as never }), form(200))
    expect(question.findAll('input').map((i) => i.attributes('value'))).toEqual(['to_come', 'not_paid'])
  })
})

describe('the price typed on receiving', () => {
  const at = (row: WantedItem, unit_cost: number, received = 500) => {
    const sent = { ...receiveFormFor(row, row.linked_product), received_quantity: received, unit: 'g', unit_cost }
    return [receiveCostNote(row, sent), receiveOrderRequestBody(receiveBody(row, sent)).price_paid] as const
  }
  const priced = item({ order_cost: 20, order_cost_gross: 24.6, vat_rate: 0.23 })
  const bare = item({ order_cost: undefined })
  const estimated = item({ order_cost: undefined, estimated_cost: 10 })

  it.each([
    ['the order’s own', priced, 0.0492, 500, '', undefined],
    ['another than the order’s', priced, 0.04, 500, "This comes to €20.00, and the order says €24.60. Spending keeps the order's price.", undefined],
    ['of a part, which the question is about', priced, 0.0492, 200, '', undefined],
    ['left at the estimate', estimated, 0.02, 500, "Estimated from the shop's price. Correct it when the invoice says otherwise.", undefined],
    ['corrected from the estimate', estimated, 0.0246, 500, 'The order has no price, so Spending counts €12.30 for this line.', true],
    ['on a line without any', bare, 0.0492, 500, 'The order has no price, so Spending counts €24.60 for this line.', true],
    ['none at all', bare, 0, 500, '', undefined],
  ])('%s', (_name, row, unitCost, received, note, paid) => {
    expect(at(row, unitCost, received)).toEqual([note, paid])
  })
})

it('says what is still to come', () => {
  expect(stillToCome({ quantity: 300, unit: 'g' })).toBe('Received. Still to come: 300 g')
  expect(stillToCome(null)).toBeNull()
})
