/**
 * Only what is mashed takes mash water (#230).
 *
 * The planning card gave sugar, extract and late additions 2.5 L of mash water
 * and 1 L of absorption per kilogram, and made up 5 kg of grain for a batch
 * without any. The server says which rows are mashed (`mashed`).
 */
import { mount } from '@vue/test-utils'
import { describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'

import { mashPhRequestBody } from '@/composables/brewDayMash'
import { useBatchIngredientRows } from '@/composables/useBatchIngredientRows'
import { useBatchWaterVolumes } from '@/composables/useBatchWaterVolumes'

const MALT = { id: 1, name: 'Pilsner Malt', type: 'Grain', amount: 4, color: 3, mashed: true }
const SUGAR = { id: 2, name: 'Table Sugar', type: 'Sugar', amount: 2, color: 0, mashed: false }
const FRUIT = { id: 3, name: 'Raspberry', type: 'Fruit', amount: 1, color: 0, mashed: false }

/** The two composables as the planning page wires them. */
async function plan(fermentables: Record<string, unknown>[], scale = 1) {
  let water!: ReturnType<typeof useBatchWaterVolumes>
  let rows!: ReturnType<typeof useBatchIngredientRows>
  mount(
    defineComponent({
      setup() {
        const scaleFactor = ref(scale)
        rows = useBatchIngredientRows(
          ref({ id: 7, batch_size: 20, inventory_fermentables: fermentables }),
          scaleFactor,
          { fetchBatchStock: vi.fn(async () => []), fetchWantedItems: vi.fn(async () => []) } as never,
          { save: vi.fn(async () => null), canEdit: () => true, toast: { error: vi.fn() } }
        )
        water = useBatchWaterVolumes({
          mashedGrainKg: () => rows.mashedWeight.value,
          boilTime: ref(60),
          batchSize: ref(20),
          equipment: ref(null),
          batch: () => null,
          save: vi.fn(),
        })
        rows.hydrateFermentablesFromBatch()
        return () => null
      },
    })
  )
  await nextTick()
  return { water: water.waterValues, rows }
}

describe('the mash water of a batch', () => {
  it('counts the malt, not the sugar and the fruit', async () => {
    const { water, rows } = await plan([MALT, SUGAR, FRUIT])
    // 4 kg at 2.5 L/kg.
    expect(water.mashWater).toBe(10)
    // The card's total is still everything that is weighed out.
    expect(rows.fermentablesWeight.value).toBe('7.00')
  })

  it('is the same as without the sugar', async () => {
    const [withSugar, without] = [await plan([MALT, SUGAR]), await plan([MALT])]
    expect(withSugar.water).toEqual(without.water)
  })

  it('follows the grain at the size being typed', async () => {
    // Twice the size, twice the malt: 8 kg at 2.5 L/kg.
    expect((await plan([MALT], 2)).water.mashWater).toBe(20)
  })

  it('counts every row the server says nothing about', async () => {
    const { water } = await plan([{ ...MALT, mashed: undefined }, { ...MALT, id: 9, amount: 1, mashed: null }])
    expect(water.mashWater).toBe(12.5)
  })

  it.each([
    ['an extract batch', [{ ...SUGAR, type: 'Dry Extract', name: 'Light DME' }]],
    ['a batch without malt', []],
  ])('is none for %s', async (_, fermentables) => {
    const { water } = await plan(fermentables)
    expect(water.mashWater).toBe(0)
    // Everything goes into the kettle; nothing is absorbed.
    expect(water.spargeWater).toBe(water.totalWater)
    expect(water.totalWater).toBeGreaterThan(20)
  })
})

describe('the mash pH on brew day', () => {
  it('is worked out from what is mashed', () => {
    const body = mashPhRequestBody({ calcium: 50 }, [MALT, SUGAR, FRUIT], 'srm')
    expect(body?.grist.map((malt) => malt.name)).toEqual(['Pilsner Malt'])
    expect(mashPhRequestBody({ calcium: 50 }, [SUGAR], 'srm')).toBeNull()
  })
})
