/**
 * A line that is ordered already, or another batch's (#343, #381).
 *
 * Planning finds a shopping-list line by the ingredient's name. One press on
 * the cart deleted a line that was ordered, with its price and order number,
 * and asked nothing. And batch Beta counted the hop that was ordered for Alfa.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, onTestFinished, vi } from 'vitest'
import { ref } from 'vue'
import type { ConfirmRequest } from '@/components/ConfirmDialog.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import StockHint from '@/components/batch/planning/StockHint.vue'
import { otherBatchOf, planningReason } from '@/composables/batchIngredientRows/orderedLines'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'
import { answerQuestions } from '@/lib/askFirst'

const BETA = {
  id: 7, batch_name: 'Beta', batch_number: '8',
  inventory_hops: [{ id: 1, name: 'Test Hop', amount: 100, use: 'Boil', time: 10 }],
  inventory_fermentables: [{ id: 2, name: 'Test Malt', amount: 5 }],
}
const line = (over: Record<string, unknown> = {}) => ({
  id: 31, custom_name: 'Test Hop', category: 'hop', quantity: 100, unit: 'g', status: 'shipped',
  order_reference: 'STOCK-1', order_cost: 7, order_cost_gross: '8.40', vat_rate: '0.2',
  reason: 'Batch planning - Beta (#8)', ...over,
})
const FOR_ALFA = { reason: 'Batch planning - Alfa (#7)' }
const malt = (over: Record<string, unknown> = {}) =>
  line({ id: 32, custom_name: 'Test Malt', category: 'fermentable', quantity: 3, unit: 'kg', ...over })

/** Beta's planning page; `now` is what the server says of a line by the time it is pressed. */
async function planning(list: ReturnType<typeof line>[], answer: boolean, now = list) {
  const asked: ConfirmRequest[] = []
  onTestFinished(answerQuestions((question) => { asked.push(question); return answer }))
  const ledger = {
    fetchBatchStock: vi.fn(async () => []),
    fetchWantedItems: vi.fn(async () => list),
    fetchWantedItem: vi.fn(async (id: number) => now.find((item) => item.id === id)),
    updateWantedItem: vi.fn(async () => ({})),
    deleteWantedItem: vi.fn(async () => undefined),
  }
  const toast = { error: vi.fn() }
  const rows = useBatchIngredientRows(ref(BETA), ref(1), ledger as never, {
    save: async () => null, canEdit: () => true, toast,
  })
  rows.hydrateFermentablesFromBatch()
  rows.hydrateHopsFromBatch()
  await flushPromises()
  return { rows, ledger, asked, toast }
}
const box = (value: string) => ({ target: { value } }) as unknown as Event

describe('the cart beside an ordered hop', () => {
  it('says what is ordered and for how much, and keeps it on "no"', async () => {
    const { rows, ledger, asked } = await planning([line()], false)
    await rows.removeHopFromShoppingList(0)
    expect(asked).toHaveLength(1)
    for (const fact of ['100 g', '€8.40', 'STOCK-1']) expect(asked[0].description).toContain(fact)
    expect(ledger.deleteWantedItem).not.toHaveBeenCalled()
    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: true, orderAmount: 100, wantedItemId: 31 })
  })

  it('deletes it on "yes"', async () => {
    const { rows, ledger } = await planning([line()], true)
    await rows.removeHopFromShoppingList(0)
    expect(ledger.deleteWantedItem).toHaveBeenCalledWith(31)
    expect(rows.hopsData.value[0].onOrder).toBe(false)
  })

  it('asks too when it was ordered after this page was read', async () => {
    const own = { reason: 'Batch planning - Beta (#8)', status: 'wanted' }
    const { rows, ledger, asked } = await planning([line(own)], false, [line({ ...own, status: 'ordered' })])
    await rows.removeHopFromShoppingList(0)
    expect(asked).toHaveLength(1)
    expect(ledger.deleteWantedItem).not.toHaveBeenCalled()
  })

  it('takes this batch\'s own line off the list at once, and asks when it is another batch\'s by now', async () => {
    const own = await planning([line({ status: 'wanted', reason: 'Batch planning - Beta' })], false)
    await own.rows.removeHopFromShoppingList(0)
    expect(own.asked).toEqual([])
    expect(own.ledger.deleteWantedItem).toHaveBeenCalledWith(31)

    const others = await planning([line({ status: 'wanted' })], false, [line({ status: 'wanted', ...FOR_ALFA })])
    await others.rows.removeHopFromShoppingList(0)
    expect(others.asked[0].description).toContain('Alfa (#7)')
    expect(others.ledger.deleteWantedItem).not.toHaveBeenCalled()
  })
})

describe('several lines of one name', () => {
  it('takes off the newest, and shows what is still to come', async () => {
    const own = { status: 'wanted', reason: 'Batch planning - Beta (#8)' }
    const list = [line(own), line({ ...own, id: 35, quantity: 50 })]
    const { rows, ledger } = await planning(list, true)
    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: true, orderAmount: 150, wantedItemId: 35 })
    ledger.deleteWantedItem.mockImplementation(async () => { list.pop() })

    await rows.removeHopFromShoppingList(0)
    expect(ledger.deleteWantedItem).toHaveBeenLastCalledWith(35)
    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: true, orderAmount: 100, wantedItemId: 31 })

    await rows.removeHopFromShoppingList(0)
    expect(ledger.deleteWantedItem).toHaveBeenLastCalledWith(31)
    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: false, orderAmount: 0 })
  })
})

describe('the box for the malt on order', () => {
  it('asks before it changes what is ordered, and shows the old amount on "no"', async () => {
    const { rows, ledger, asked } = await planning([malt()], false)
    await rows.commitFermentableOrderAmount(0, box('4'))
    expect(asked[0].title).toContain('4 kg')
    expect(asked[0].description).toContain('STOCK-1')
    expect(ledger.updateWantedItem).not.toHaveBeenCalled()
    expect(rows.fermentablesData.value[0].orderAmount).toBe(3)
  })

  it('changes it on "yes", and its own line on the list without a question', async () => {
    const yes = await planning([malt()], true)
    await yes.rows.commitFermentableOrderAmount(0, box('4'))
    expect(yes.ledger.updateWantedItem).toHaveBeenCalledWith(32, { quantity: 4 })

    const own = await planning([malt({ status: 'wanted', reason: 'Batch planning - Beta (#8)' })], false)
    await own.rows.commitFermentableOrderAmount(0, box('4'))
    expect(own.asked).toEqual([])
    expect(own.ledger.updateWantedItem).toHaveBeenCalledWith(32, { quantity: 4 })
  })
})

describe('whose order it is (#381)', () => {
  it('tells two batches of one name apart by their number', () => {
    const batch = { batch_name: 'Batch', batch_number: 7 }
    expect(otherBatchOf({ reason: planningReason(batch) }, batch)).toBeNull()
    expect(otherBatchOf({ reason: planningReason({ ...batch, batch_number: 8 }) }, batch)).toBe('Batch (#8)')
    // From before the number was written, or typed by hand: it does not say.
    expect(otherBatchOf({ reason: 'Batch planning - Batch' }, batch)).toBeNull()
    expect(otherBatchOf({ reason: 'For the party' }, batch)).toBeNull()
    expect(otherBatchOf({}, batch)).toBeNull()
  })

  const said = async (list: ReturnType<typeof line>[]) => {
    const { rows } = await planning(list, false)
    const card = mount(HopsCard, {
      props: { rows: rows.hopsData.value, weight: 100, ibu: null, onOrderCount: 1 },
      global: { stubs: { Icon: true } },
    })
    const note = card.find('[data-testid="ordered-for"]')
    return note.exists() ? note.text() : null
  }

  it('stands under the ingredient, with how much', async () => {
    const alfas = 'On the shopping list for Alfa (#7): 100 g. Not counted here.'
    expect(await said([line(FOR_ALFA)])).toBe(alfas)
    expect(await said([line(FOR_ALFA), line({ id: 33 })])).toBe(alfas)
    expect(await said([line(FOR_ALFA), line({ ...FOR_ALFA, id: 33, quantity: 1, unit: null })]))
      .toBe('On the shopping list for Alfa (#7): 100 g + 1 pkg. Not counted here.')
    expect(await said([line()])).toBeNull()
  })

  it('is not counted for another batch: the hop is still to be ordered', async () => {
    const { rows } = await planning([line(FOR_ALFA), malt(FOR_ALFA)], false)
    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: false, orderAmount: 0 })
    expect(rows.hopsData.value[0].wantedItemId).toBeUndefined()
    expect(rows.fermentablesNeedShopping.value).toHaveLength(1)
  })

  it('counts its own part, and a line that does not say whose it is', async () => {
    const { rows } = await planning(
      [line(FOR_ALFA), line({ id: 33, quantity: 60 }), line({ id: 34, quantity: 15, reason: null })], false
    )
    expect(rows.hopsData.value[0]).toMatchObject({ onOrder: true, orderAmount: 75, wantedItemId: 34 })
  })

  it('says which other batch needs what is on the shelf', () => {
    const rows = [{ name: 'Test Hop', amount: 100, neededBy: [{ name: 'Alfa (#7)', amount: '100 g' }] }]
    const hint = (row: object) => mount(StockHint, { props: { row: row as never } })
    expect(hint(rows[0]).text()).toBe('Alfa (#7) needs 100 g of this stock too. There is not enough for all.')
    expect(hint({ ...rows[0], taken: true }).text()).toBe('')
  })
})
