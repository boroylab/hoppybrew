/** An addition's amount as it is, the same on the recipe and in the batch (#302). */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import MiscsBlock from '@/components/recipe/MiscsBlock.vue'
import RecipeIngredientDialog from '@/components/recipe/RecipeIngredientDialog.vue'
import { ingredientFormFrom, ingredientPayload } from '@/composables/recipeIngredientEditor'
import { additionText } from '@/lib/amountText'

const row = (over: Record<string, unknown>) => ({ id: 1, name: 'Lactic acid', use: 'Mash', ...over })

describe('the amount of an addition', () => {
  it.each([
    [{ amount: 3.4, unit: 'ml', amount_is_weight: false }, '3.4 ml'],
    [{ amount: 0.25, unit: 'g', amount_is_weight: true }, '0.25 g'],
    // Another program's rounded text beside the exact number.
    [{ amount: 0.25, unit: 'g', display_amount: '0.3 g' }, '0.25 g'],
    [{ amount: 5, unit: null }, '5'],
    [{ amount: 2, unit: 'items', display_amount: '2 items' }, '2 items'],
    [{ amount: 1, unit: 'item', display_amount: '1 item' }, '1 item'],
    [{ amount: 4.93, unit: 'ml', display_amount: '1 tsp' }, '1 tsp'],
    // A shared recipe's row has the text only.
    [{ amount: 5, display_amount: '5 g' }, '5 g'],
    [{ amount: null, unit: null }, ''],
    [{ amount: 0, unit: 'g' }, '0 g'],
  ])('%o is "%s"', (over, text) => {
    expect(additionText(over)).toBe(text)
  })

  it('is on the recipe page', () => {
    const wrapper = mount(MiscsBlock, {
      props: { miscs: [row({ amount: 3.4, unit: 'ml' }), row({ id: 2, name: 'Old', amount: 5, unit: null })] as never },
      global: { stubs: { Icon: true, IngredientLinkDialog: true } },
    })
    const amounts = wrapper.findAll('.text-right .font-semibold').map((cell) => cell.text())
    expect(amounts).toEqual(['3.4 ml', '5'])
  })
})

describe('changing only the number', () => {
  const saved = (stored: Record<string, unknown>, amount: string) => {
    const opened = ingredientFormFrom('misc', stored, 'ebc')
    return ingredientPayload('misc', { ...opened, amount }, 'ebc', stored, opened)
  }

  it('does not make grams of an addition without a unit', () => {
    expect(saved(row({ amount: 5, unit: null }), '6')).toMatchObject({
      amount: 6, amount_is_weight: null, display_amount: null,
    })
  })

  it('keeps a unit the list does not have', () => {
    expect(saved(row({ amount: 2, unit: 'tsp', display_amount: '2 tsp' }), '3')).toMatchObject({
      amount: 3, amount_is_weight: null, display_amount: '3 tsp',
    })
  })

  it('shows no unit in the edit window', () => {
    const slot = { template: '<div><slot /></div>' }
    const unitOf = (unit: string | null) => {
      const form = ingredientFormFrom('misc', row({ amount: 5, unit }), 'ebc')
      const wrapper = mount(RecipeIngredientDialog, {
        props: { kind: 'misc', editing: true, library: [], colourUnit: 'ebc', error: '', saving: false, open: true, form },
        global: {
          stubs: { Dialog: slot, DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot, DialogFooter: slot },
        },
      })
      const select = wrapper.get('#ingredient-misc-unit').element as HTMLSelectElement
      return select.selectedOptions[0]?.textContent
    }
    expect([unitOf(null), unitOf('ml'), unitOf('tsp')]).toEqual(['—', 'ml', 'tsp'])
  })
})
