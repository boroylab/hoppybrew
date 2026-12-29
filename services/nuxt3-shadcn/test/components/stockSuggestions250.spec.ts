/**
 * Stock under a slightly other name (#250): the planning cards ask whether it
 * is the same, and count nothing of it before the brewer says so.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { computed, ref } from 'vue'
import FermentablesCard from '@/components/batch/planning/FermentablesCard.vue'
import HopsCard from '@/components/batch/planning/HopsCard.vue'
import MiscCard from '@/components/batch/planning/MiscCard.vue'
import WaterAdditionsCard from '@/components/batch/WaterAdditionsCard.vue'
import { choicesFor, type StockChoice } from '@/composables/batchStockList'
import type { BatchStockLine } from '@/composables/useInventoryLedger'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'

const BAG = { id: 7, name: 'Pale malt 1 kg', unit: 'kg', on_hand: 4 }
const line = (over: Partial<BatchStockLine> = {}): BatchStockLine => ({
  inventory_item_type: 'fermentable', inventory_item_id: 1, name: 'Pale Malt', amount: 5, unit: 'kg',
  on_hand: 0, on_hand_unit: null, stock_item: null, matched_by: null, suggestions: [BAG], status: 'open', ...over,
})
const BATCH = {
  id: 3, batch_name: 'Test batch',
  inventory_fermentables: [{ id: 1, name: 'Pale Malt', amount: 5 }],
  inventory_hops: [{ id: 2, name: 'Citra', amount: 50 }],
  inventory_miscs: [{ id: 3, name: 'Lactic acid', amount: 5, unit: 'ml' }],
}

async function planning(answers: BatchStockLine[][]) {
  const ledger = {
    fetchBatchStock: vi.fn(async () => answers.shift() ?? []),
    fetchWantedItems: vi.fn(async () => []),
    chooseBatchStock: vi.fn(async () => {}),
  }
  const toast = { error: vi.fn() }
  const rows = useBatchIngredientRows(computed(() => BATCH), ref(1), ledger as any, {
    save: async () => null, canEdit: () => true, toast,
  })
  await rows.fetchStockSnapshot()
  rows.hydrateFermentablesFromBatch()
  rows.hydrateHopsFromBatch()
  rows.hydrateMiscsFromBatch()
  await flushPromises()
  return { rows, ledger, toast }
}

const stubs = { Icon: true }
const card = (row: object, props = {}) =>
  mount(FermentablesCard, { props: { rows: [row], weight: '5', needShoppingCount: 0, onOrderCount: 0, ...props } as any, global: { stubs } })
const buttons = (wrapper: any): string[] => wrapper.findAll('button').map((b: any) => b.text())

describe('the planning rows', () => {
  it('count nothing of a suggestion, and all of it once it is confirmed', async () => {
    const { rows, ledger } = await planning([
      [line()],
      [line({ on_hand: 4, stock_item: BAG, matched_by: 'chosen', suggestions: [] })],
    ])
    expect(rows.fermentablesData.value[0]).toMatchObject({ stockAmount: 0, suggestions: [BAG] })
    expect(rows.fermentablesNeedShopping.value).toHaveLength(1)

    await rows.chooseStock('fermentable', 'Pale Malt', 7)

    expect(ledger.chooseBatchStock).toHaveBeenCalledWith(3, 'fermentable', 'Pale Malt', 7)
    const row = rows.fermentablesData.value[0]
    expect(row).toMatchObject({ stockAmount: 4, chosenStock: 'Pale malt 1 kg' })
    expect(row!.suggestions).toBeUndefined()
  })

  it('say when the choice was not saved, and leave the row as it was', async () => {
    const { rows, ledger, toast } = await planning([[line()]])
    ledger.chooseBatchStock.mockRejectedValueOnce(new Error('No answer'))
    await rows.chooseStock('fermentable', 'Pale Malt', 7)
    expect(toast.error).toHaveBeenCalledWith('The stock for Pale Malt was not saved: No answer')
    expect(rows.fermentablesData.value[0]!.stockAmount).toBe(0)
  })

  it('do not read 1400 ml of a malt as 1400 kg of it', async () => {
    const { rows } = await planning([[line({
      on_hand: 1400, on_hand_unit: 'ml', suggestions: [], matched_by: 'name',
      stock_item: { ...BAG, unit: 'ml', on_hand: 1400 },
    })]])
    const row = rows.fermentablesData.value[0]!
    expect(row).toMatchObject({ stockAmount: 0, stockNote: '1,400 ml' })
    // Nobody can say that it is missing.
    expect(rows.fermentablesNeedShopping.value).toHaveLength(0)
    const text = card(row).text()
    expect(text).toContain('1,400 ml')
    expect(text).toContain('Check')
    expect(text).not.toContain('-5.00kg')
  })
})

describe('the cards', () => {
  const ROW = {
    batch_item_id: 1, name: 'Pale Malt', amount: 5, originalAmount: 5, savedAmount: 5, percentage: 100,
    stockAmount: 0, stockUnit: 'kg', onOrder: false, orderAmount: 0, suggestions: [BAG],
  }

  it('ask whether it is the same, with how much there is', async () => {
    const wrapper = card(ROW)
    expect(wrapper.get('[data-testid="stock-suggestions"]').text()).toContain('Maybe the same: Pale malt 1 kg, 4 kg')
    await wrapper.get('[data-testid="stock-suggestions"] button').trigger('click')
    expect(wrapper.emitted('choose-stock')).toEqual([['Pale Malt', 7]])
  })

  it('say what was chosen, and take it back', async () => {
    const wrapper = card({ ...ROW, suggestions: undefined, chosenStock: 'Pale malt 1 kg', stockAmount: 4 })
    expect(wrapper.get('[data-testid="stock-chosen"]').text()).toContain('From your stock: Pale malt 1 kg')
    await wrapper.get('[data-testid="stock-chosen"] button').trigger('click')
    expect(wrapper.emitted('choose-stock')).toEqual([['Pale Malt', null]])
  })

  it('leave a viewer the text without the buttons', () => {
    const wrapper = card(ROW, { readOnly: true })
    expect(wrapper.text()).toContain('Maybe the same')
    expect(buttons(wrapper)).not.toContain('Use this stock')
  })

  it('ask nothing for what was taken already', () => {
    expect(card({ ...ROW, taken: true }).text()).not.toContain('Maybe the same')
  })

  it('do so for hops, miscs and water additions too', async () => {
    const hops = mount(HopsCard, {
      props: { rows: [{ ...ROW, name: 'Citra', use: 'Boil', stockUnit: 'g' }], weight: 5, ibu: null, onOrderCount: 0 } as any,
      global: { stubs },
    })
    const misc = { ...ROW, name: 'Lactic acid', unit: 'ml', stockUnit: 'ml', _idx: 0 }
    const miscs = mount(MiscCard, { props: { miscs: [misc] } as any, global: { stubs } })
    const water = mount(WaterAdditionsCard, { props: { waterMiscs: [misc] } as any, global: { stubs } })
    for (const wrapper of [hops, miscs, water]) {
      await wrapper.get('[data-testid="stock-suggestions"] button').trigger('click')
    }
    expect(hops.emitted('choose-stock')).toEqual([['Citra', 7]])
    expect(miscs.emitted('choose-stock')).toEqual([['Lactic acid', 7]])
    expect(water.emitted('chooseStock')).toEqual([['Lactic acid', 7]])
  })
})

describe('the list on brew day', () => {
  it('puts the suggested stock first', () => {
    const item = (id: number, name: string): StockChoice => ({ id, name, category: 'hop', unit: 'g', onHand: 10 })
    const saaz = line({ inventory_item_type: 'hop', name: 'Saaz gold', suggestions: [{ id: 2, name: 'Zatec', unit: 'g', on_hand: 10 }] })
    expect(choicesFor(saaz, [item(1, 'Gold'), item(2, 'Zatec')]).map((i) => i.id)).toEqual([2, 1])
  })
})
