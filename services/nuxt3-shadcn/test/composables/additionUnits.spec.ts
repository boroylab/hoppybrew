/**
 * An addition is shown in its own unit (#227): 6.5 ml of lactic acid was
 * "6.5g" on planning and "6.5" on brew day. The server says the unit (`unit`
 * on the batch's row); a row that lost it shows the number alone.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import BrewDayBrewBill from '@/components/batch/brewday/BrewDayBrewBill.vue'
import MiscCard from '@/components/batch/planning/MiscCard.vue'
import WaterAdditionsCard from '@/components/batch/WaterAdditionsCard.vue'
import { brewDayBoilAdditions } from '@/composables/brewDay'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'
import { amountText } from '@/lib/amountText'

const MISCS = [
  { id: 1, name: 'Lactic acid', type: 'Water Agent', use: 'Boil', time: 10, amount: 6.5, unit: 'ml' },
  { id: 2, name: 'Finings', type: 'Fining', use: 'Boil', time: 10, amount: 1, unit: 'item' },
  { id: 3, name: 'Lost', type: 'Spice', use: 'Boil', time: 10, amount: 4, unit: null },
]

async function rowsOf(stock: Record<string, unknown>[] = []) {
  const addToShoppingList = vi.fn()
  const rows = useBatchIngredientRows(
    ref({ id: 7, batch_size: 20, inventory_miscs: MISCS }),
    ref(1),
    { fetchBatchStock: vi.fn(async () => stock), fetchWantedItems: vi.fn(async () => []), addToShoppingList } as never,
    { save: vi.fn(async () => null), canEdit: () => true, toast: { error: vi.fn() } }
  )
  await rows.fetchStockSnapshot()
  rows.hydrateMiscsFromBatch()
  await flushPromises()
  return rows
}

describe('amountText', () => {
  it.each([
    [6.5, 'ml', '6.5 ml'],
    [0.1 + 0.2, 'g', '0.3 g'],
    [1, 'items', '1 item'],
    [2, 'item', '2 items'],
    [0, 'g', '0 g'],
    ['5', 'g', '5 g'],
    [4, null, '4'],
    [null, 'g', ''],
    ['', 'g', ''],
  ])('%s %s is "%s"', (amount, unit, text) => {
    expect(amountText(amount, unit)).toBe(text)
  })
})

describe('the additions on planning', () => {
  it('have the unit of the batch, or none', async () => {
    const rows = await rowsOf()
    expect(rows.miscsData.value.map((m) => m.unit)).toEqual(['ml', 'item', ''])
  })

  it('compare with stock counted in that unit', async () => {
    const line = (id: number, unit: string, onHand: number) => ({
      inventory_item_type: 'misc', inventory_item_id: id, unit, on_hand: onHand, status: 'open',
    })
    const rows = await rowsOf([line(1, 'ml', 250), line(2, 'item', 40)])
    expect(rows.miscsData.value.map((m) => m.stockAmount)).toEqual([250, 40, 0])
  })

  it('are shown with it on both cards', async () => {
    const rows = await rowsOf()
    const listed = rows.miscsData.value.map((misc, _idx) => ({ ...misc, _idx }))
    const stubs = { global: { stubs: { Icon: true } } }
    const card = mount(MiscCard, { props: { batchId: 7, miscs: listed }, ...stubs }).text()
    expect(card).toContain('6.5 ml')
    expect(card).toContain('1 item')
    expect(card).not.toMatch(/4\s?g/)
    expect(mount(WaterAdditionsCard, { props: { waterMiscs: listed }, ...stubs }).text()).toContain('6.5 ml')
  })
})

describe('the additions on brew day', () => {
  it('have their unit in the boil and on the brew bill', () => {
    expect(brewDayBoilAdditions([], MISCS).map((a) => a.amount)).toEqual(['6.5 ml', '1 item', '4'])
    const bill = mount(BrewDayBrewBill, {
      props: { fermentables: [], hops: [], miscs: MISCS, yeasts: [] },
      global: { stubs: { Icon: true } },
    }).text()
    expect(bill).toContain('6.5 ml')
    expect(bill).toContain('1 item')
  })
})
