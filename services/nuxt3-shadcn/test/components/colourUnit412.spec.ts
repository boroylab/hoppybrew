/**
 * The colour unit chosen in Settings counts on a batch, in the style
 * comparisons and in the scaling window too (#412). The same malt was
 * "2 SRM" on the recipe and "4 EBC" in the batch made from it.
 */
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { ref } from 'vue'

import FermentablesCard from '@/components/batch/planning/FermentablesCard.vue'
import StyleComparisonCard from '@/components/batch/StyleComparisonCard.vue'
import StyleBlock from '@/components/recipe/StyleBlock.vue'
import { asBrewedRows, withColourIn, type AsBrewed } from '@/composables/asBrewed'
import type { FermentablePlanningRow } from '@/composables/useBatchIngredientRows'
import { useRecipeScaling } from '@/composables/useRecipeScaling'
import { useUserPreferences } from '@/composables/useUserPreferences'
import { srmToEbc } from '@/lib/colour'

const choose = (unit: 'ebc' | 'srm') => { useUserPreferences().preferences.value.colorUnit = unit }
afterEach(() => choose('ebc'))

const stubs = { Icon: true, NuxtLink: true, StockHint: true }
const MALT: FermentablePlanningRow = {
  batch_item_id: 31, name: 'Pilsner malt', amount: 4.5, originalAmount: 4.5, savedAmount: 4.5, percentage: 100,
  stockAmount: 10, stockUnit: 'kg', onOrder: false, orderAmount: 0, color: 2,
}

describe.each([
  ['srm', '2 SRM', ['SRM', '1', '40+', '8'], '8 SRM', '5 - 10', 'Recipe: 7.6 SRM', 'Colour (SRM)'],
  ['ebc', '4 EBC', ['EBC', '2', '79+', '15'], '15 EBC', '10 - 20', 'Recipe: 15.0 EBC', 'Colour (EBC)'],
] as const)('with %s chosen', (unit, malt, bar, brewed, range, recipe, label) => {
  it('is that unit everywhere', () => {
    choose(unit)
    const grist = mount(FermentablesCard, {
      props: { rows: [MALT], weight: '4.50', needShoppingCount: 0, onOrderCount: 0 },
      global: { stubs },
    })
    expect(grist.text()).toContain(malt)

    const card = mount(StyleComparisonCard, {
      props: {
        recipeStats: { abv: 5, ibu: 30, og: 1.05, fg: 1.01, color: srmToEbc(7.6) },
        styleGuide: { abv: null, ibu: null, og: null } as never, styleName: 'Any', figures: ['colour'],
      },
      global: { stubs },
    })
    expect(card.findAll('span').map((s) => s.text()).slice(-4)).toEqual(bar)

    const asBrewed = {
      basis: null,
      figures: [{ key: 'colour', label: 'Colour', unit: 'EBC', value: srmToEbc(7.6), planned: srmToEbc(7.6), status: 'expected', note: null }],
    } as AsBrewed
    expect(asBrewedRows(withColourIn(asBrewed, unit))[0]).toMatchObject({ value: brewed, planned: brewed, change: null })

    const targets = mount(StyleBlock, { props: { styleGuideline: { srm_min: 5, srm_max: 10 }, recipeSRM: 7.6 } }).text()
    for (const text of [label, range, recipe]) expect(targets).toContain(text)

    expect(useRecipeScaling(ref(null)).metricComparison.value.at(-1)?.label).toBe(label)
  })
})
