/** A hop's time is minutes, and days for a dry hop: changing the use must not carry the number over. */
import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { ref } from 'vue'
import RecipeIngredientDialog from '@/components/recipe/RecipeIngredientDialog.vue'
import { emptyIngredientForm } from '@/composables/recipeIngredientEditor'

const slot = { template: '<div><slot /></div>' }
const stubs = {
  Dialog: slot, DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot, DialogFooter: slot,
}

function dialog() {
  const form = ref({ ...emptyIngredientForm('hop'), name: 'Magnum', time: '60' })
  const wrapper = mount(RecipeIngredientDialog, {
    props: { kind: 'hop', editing: true, library: [], colourUnit: 'ebc', error: '', saving: false, open: true, form: form.value },
    global: { stubs },
  })
  const time = () => (wrapper.get('#ingredient-hop-time').element as HTMLInputElement).value
  const label = () => wrapper.get('label[for="ingredient-hop-time"]').text()
  return { wrapper, time, label, use: (use: string) => wrapper.get('#ingredient-hop-use').setValue(use) }
}

describe('the time of a hop whose use changes', () => {
  it('starts empty for a dry hop, and comes back with the boil', async () => {
    const { wrapper, time, label, use } = dialog()
    expect([time(), label()]).toEqual(['60', 'Time (min)'])

    await use('Dry Hop')
    expect([time(), label()]).toEqual(['', 'Time (days)'])
    await wrapper.get('#ingredient-hop-time').setValue('4')

    await use('Boil')
    expect([time(), label()]).toEqual(['60', 'Time (min)'])
    await use('Dry Hop')
    expect(time()).toBe('4')
  })

  it('stays between two uses that are both in minutes', async () => {
    const { time, use } = dialog()
    await use('Whirlpool')
    expect(time()).toBe('60')
  })
})
