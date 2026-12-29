/**
 * What is on order, counted once and in the unit of the row.
 *
 * Two additions of the same hop were each compared with the whole order, and
 * "1 pkg" of a hop was read as 1 g.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'
import { answerQuestions } from '@/lib/askFirst'

// Changing or deleting what is ordered asks first (orderedLines343.spec.ts).
let stop = () => {}
beforeEach(() => { stop = answerQuestions(() => true) })
afterEach(() => stop())

const hop = (id: number, amount: number, name = 'Test Hop') => ({ id, name, amount, use: 'Boil', time: 10 })
const wanted = (over: Record<string, unknown> = {}) => ({
  id: 950, custom_name: 'Test Hop', category: 'hop', status: 'ordered', quantity: 100, unit: 'g', ...over,
})

async function planning(batch: Record<string, unknown>, list: unknown[], stock: unknown[] = []) {
  const ledger = {
    fetchBatchStock: vi.fn(async () => stock),
    fetchWantedItems: vi.fn(async () => list),
    fetchWantedItem: vi.fn(async (id: number) => list.find((item) => (item as { id: number }).id === id)),
    updateWantedItem: vi.fn(async () => ({})),
    deleteWantedItem: vi.fn(async () => undefined),
  }
  const amounts = { save: vi.fn(async () => null as string | null), canEdit: () => true, toast: { error: vi.fn() } }
  const rows = useBatchIngredientRows(ref({ id: 7, ...batch }), ref(1), ledger as never, amounts)
  await rows.fetchStockSnapshot()
  rows.hydrateFermentablesFromBatch()
  rows.hydrateHopsFromBatch()
  await flushPromises()
  return { rows, ledger }
}

const orders = (list: { onOrder: boolean; orderAmount: number; orderNote?: string }[]) =>
  list.map((r) => [r.onOrder, r.orderAmount, r.orderNote])

describe('two rows of one name', () => {
  it('share what is on order, in the order of the card', async () => {
    const { rows } = await planning({ inventory_hops: [hop(1, 60), hop(2, 60)] }, [wanted()])
    expect(orders(rows.hopsData.value)).toEqual([[true, 100, undefined], [true, 40, undefined]])
  })

  it('leave nothing for the last one when the order is used up', async () => {
    const { rows } = await planning({ inventory_hops: [hop(1, 60), hop(2, 60)] }, [wanted({ quantity: 50 })])
    expect(orders(rows.hopsData.value)).toEqual([[true, 50, undefined], [false, 0, undefined]])
    expect(rows.hopsOnOrderCount.value).toBe(1)
  })

  it('take from the order only what the stock does not have', async () => {
    const line = { inventory_item_type: 'hop', inventory_item_id: 1, name: 'Test Hop', on_hand: 50, status: 'open' }
    const { rows } = await planning({ inventory_hops: [hop(1, 60), hop(2, 60)] }, [wanted()], [line])
    expect(rows.hopsData.value[1].orderAmount).toBe(90)
  })

  it('share it again when an amount changes', async () => {
    const { rows } = await planning({ inventory_hops: [hop(1, 60), hop(2, 60)] }, [wanted()])
    rows.hopsData.value[0].amount = 80
    await flushPromises()
    expect(rows.hopsData.value.map((h) => h.orderAmount)).toEqual([100, 20])
  })

  it('are both off the list when it is taken off', async () => {
    const { rows, ledger } = await planning({ inventory_hops: [hop(1, 60), hop(2, 60)] }, [wanted()])
    await rows.removeHopFromShoppingList(1)
    expect(ledger.deleteWantedItem).toHaveBeenCalledTimes(1)
    expect(orders(rows.hopsData.value)).toEqual([[false, 0, undefined], [false, 0, undefined]])
  })

  it('keep the order right when its amount is typed on the second', async () => {
    const malt = (id: number) => ({ id, name: 'Test Malt', amount: 3 })
    const { rows, ledger } = await planning(
      { inventory_fermentables: [malt(1), malt(2)] },
      [wanted({ custom_name: 'Test Malt', category: 'fermentable', quantity: 5000, unit: 'g' })]
    )
    expect(rows.fermentablesData.value.map((f) => f.orderAmount)).toEqual([5, 2])
    await rows.commitFermentableOrderAmount(1, { target: { value: '3' } } as never)
    expect(ledger.updateWantedItem).toHaveBeenCalledWith(950, { quantity: 6, unit: 'kg' })
    expect(rows.fermentablesData.value.map((f) => f.orderAmount)).toEqual([6, 3])
  })
})

describe('the unit of what is on order', () => {
  const pack = { package_size: '100g', package_unit: 'g', package_size_value: 100 }

  it('counts packs by their size, and an ounce as grams', async () => {
    const { rows } = await planning({ inventory_hops: [hop(1, 300)] }, [
      wanted({ quantity: 2, unit: 'pkg', linked_product: pack }),
      wanted({ id: 951, quantity: 1, unit: 'oz' }),
    ])
    expect(orders(rows.hopsData.value)).toEqual([[true, 228.35, undefined]])
  })

  it('says a pack of an unknown size, instead of a gram', async () => {
    const { rows } = await planning({ inventory_hops: [hop(1, 60)] }, [wanted({ quantity: 1, unit: 'pkg' })])
    expect(orders(rows.hopsData.value)).toEqual([[true, 0, '1 pkg']])

    const card = mount(HopsCard, {
      props: { rows: rows.hopsData.value, weight: 60, ibu: null, onOrderCount: 1 },
      global: { stubs: { Icon: true } },
    })
    const row = card.find('tbody tr').text()
    expect(row).toContain('1 pkg')
    expect(row).toContain('Check')
    expect(row).not.toMatch(/-59|Incoming/)
  })
})
