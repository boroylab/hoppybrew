/** A misc in the fermenter is timed in days, kept in minutes (#316). */
import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import { ref } from 'vue'
import RecipeIngredientDialog from '@/components/recipe/RecipeIngredientDialog.vue'
import {
  emptyIngredientForm,
  ingredientFormFrom,
  ingredientPayload,
  prefillFromLibrary,
  type IngredientForm,
} from '@/composables/recipeIngredientEditor'
import { additionTimeText, minutesFrom, timeUnitFor } from '@/lib/additionTime'

describe('the time of an addition, as it is read', () => {
  it.each([
    ['Secondary', 10080, null, '7 days'],
    ['Primary', 1440, null, '1 day'],
    ['Must', 720, null, '12 hours'],
    ['Secondary', 7, '7 days', '7 days'],
    // Days or minutes: nobody can tell, so it is what is stored.
    ['Secondary', 7, null, '7 min'],
    ['Secondary', 0, null, ''],
    ['Boil', 10, null, '10 min'],
    ['Boil', 0, null, 'Flameout'],
    ['Boil', null, null, ''],
  ])('%s, %s stored with "%s" is "%s"', (use, time, display_time, text) => {
    expect(additionTimeText({ use, time, display_time })).toBe(text)
  })

  it('is asked for in days in the fermenter, also for a cider', () => {
    expect(['Primary', 'Secondary', 'Must', 'Stabilise'].map(timeUnitFor)).toEqual(Array(4).fill('days'))
    expect(['Boil', 'Mash', 'Bottling', ''].map(timeUnitFor)).toEqual(Array(4).fill('min'))
    expect([minutesFrom(7, 'days'), minutesFrom(1.1, 'days'), minutesFrom(7, 'min')]).toEqual([10080, 1584, 7])
  })
})

const stored = (over: Record<string, unknown>) => ({ id: 1, name: 'Vanilla', type: 'Spice', use: 'Secondary', amount: 10, amount_is_weight: true, ...over })

describe('the edit window', () => {
  const edit = (row: Record<string, unknown>, change: Partial<IngredientForm>) => {
    const opened = ingredientFormFrom('misc', row, 'ebc')
    return { opened, body: ingredientPayload('misc', { ...opened, ...change }, 'ebc', row, opened) }
  }

  it('sends 7 days as 10080 minutes', () => {
    const form = { ...emptyIngredientForm('misc', { miscUses: ['Primary'] }), name: 'Vanilla', time: '7' }
    expect(ingredientPayload('misc', form, 'ebc')).toMatchObject({ time: 10080, display_time: null })
  })

  it('opens 10080 minutes as 7 days', () => {
    expect(ingredientFormFrom('misc', stored({ time: 10080 }), 'ebc')).toMatchObject({ time: '7', timeUnit: 'days' })
  })

  it('opens an old 7 as 7 min, and one choice makes it days', () => {
    const { opened, body } = edit(stored({ time: 7 }), { timeUnit: 'days' })
    expect(opened).toMatchObject({ time: '7', timeUnit: 'min' })
    expect(body.time).toBe(10080)
  })

  it('leaves the time alone when something else is changed', () => {
    expect(edit(stored({ time: 7 }), { amount: '12' }).body.time).toBe(7)
    expect(edit(stored({ time: 1000 }), { amount: '12' }).body.time).toBe(1000)
  })

  it('does not carry minutes over to days', async () => {
    const slot = { template: '<div><slot /></div>' }
    const form = ref({ ...emptyIngredientForm('misc'), name: 'Vanilla', time: '10' })
    const wrapper = mount(RecipeIngredientDialog, {
      props: { kind: 'misc', editing: true, library: [], colourUnit: 'ebc', error: '', saving: false, open: true, form: form.value },
      global: {
        stubs: { Dialog: slot, DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot, DialogFooter: slot },
      },
    })
    const time = () => (wrapper.get('#ingredient-misc-time').element as HTMLInputElement).value
    expect(wrapper.find('#ingredient-misc-time-unit').exists()).toBe(false)

    await wrapper.get('#ingredient-misc-use').setValue('Secondary')
    expect(time()).toBe('')
    expect((wrapper.get('#ingredient-misc-time-unit').element as HTMLSelectElement).value).toBe('days')
    // Two boxes called "Unit" could not be told apart (#460).
    const labels = wrapper.findAll('label').map((label) => label.text())
    expect(new Set(labels).size).toBe(labels.length)

    await wrapper.get('#ingredient-misc-use').setValue('Boil')
    expect(time()).toBe('10')
  })

  it('nor when the library says where it goes', () => {
    const form = { ...emptyIngredientForm('misc'), time: '10' }
    const next = prefillFromLibrary('misc', form, { id: 1, name: 'Oak', use: 'secondary' }, 'ebc')
    expect(next).toMatchObject({ use: 'Secondary', time: '', timeUnit: 'days' })
  })
})
