/**
 * The recipe ingredient editor's rules (`composables/recipeIngredientEditor.ts`):
 * how a stored row fills the dialog, how the dialog becomes a request body,
 * and how a library entry prefills it.
 */
import { describe, expect, it } from 'vitest'

import {
  WRITE_SCHEMA,
  amountUnitOf,
  emptyIngredientForm,
  ingredientFormError,
  ingredientFormFrom,
  ingredientPayload,
  libraryMatch,
  prefillFromLibrary,
  withCurrent,
} from '@/composables/recipeIngredientEditor'
import { EBC_PER_SRM } from '@/lib/colour'
import { dryHopText } from '@/lib/hopTime'
import { WRITE_SCHEMA_KEYS } from '@/composables/writePayload'

describe('a new ingredient', () => {
  it('is sent with what the form holds, numbers as numbers and empty boxes as null', () => {
    const form = { ...emptyIngredientForm('hop'), name: ' Magnum ', amount: '20', alpha: '12,5', time: '60' }
    expect(ingredientPayload('hop', form, 'ebc')).toEqual({
      name: 'Magnum',
      amount: 20,
      type: null,
      alpha: 12.5,
      use: 'Boil',
      form: 'Pellet',
      time: 60,
      display_time: null,
      display_amount: null,
    })
  })

  it('takes a malt colour in EBC and stores SRM', () => {
    const form = { ...emptyIngredientForm('fermentable'), name: 'Munich', amount: '1', colour: '19.7' }
    const body = ingredientPayload('fermentable', form, 'ebc')
    expect(body.color).toBeCloseTo(19.7 / EBC_PER_SRM, 6)
    expect(body.type).toBe('Grain')
  })

  it('takes a malt colour in SRM as it is when the brewer reads SRM', () => {
    const form = { ...emptyIngredientForm('fermentable'), name: 'Munich', colour: '10' }
    expect(ingredientPayload('fermentable', form, 'srm').color).toBe(10)
  })

  it('sends the unit of a yeast or misc amount the way each schema holds it', () => {
    const yeast = { ...emptyIngredientForm('yeast'), name: 'US-05' }
    const yeastBody = ingredientPayload('yeast', yeast, 'ebc')
    expect(yeastBody).toMatchObject({ amount: 1, amount_is_weight: false })
    // The yeast schema has no `display_amount`; sending one is a 422.
    expect(yeastBody).not.toHaveProperty('display_amount')
    const misc = { ...emptyIngredientForm('misc'), name: 'Whirlfloc', amount: '1', unit: 'items' }
    expect(ingredientPayload('misc', misc, 'ebc')).toMatchObject({
      amount_is_weight: null,
      display_amount: '1 item',
    })
    const gypsum = { ...emptyIngredientForm('misc'), name: 'Gypsum', amount: '5' }
    expect(ingredientPayload('misc', gypsum, 'ebc')).toMatchObject({
      amount_is_weight: true,
      display_amount: '5 g',
    })
  })

  it('passes a value that is not a number through, for the server to name', () => {
    const form = { ...emptyIngredientForm('hop'), name: 'Magnum', alpha: 'lots' }
    expect(ingredientPayload('hop', form, 'ebc').alpha).toBe('lots')
  })

  it('needs a name', () => {
    expect(ingredientFormError(emptyIngredientForm('misc'))).toBe('Give the ingredient a name.')
    expect(ingredientFormError({ ...emptyIngredientForm('misc'), name: 'Salt' })).toBe('')
  })
})

describe('an edited ingredient', () => {
  const STORED_MALT = {
    id: 3,
    recipe_id: 42,
    name: 'Pale Ale Malt',
    type: 'Grain',
    amount: 4.5,
    color: 3.0456,
    origin: 'UK',
    stock_item_id: 17,
    color_source: 'brewfather',
  }

  it('keeps every stored field the write schema declares, and nothing else', () => {
    const form = ingredientFormFrom('fermentable', STORED_MALT, 'ebc')
    const initial = { ...form }
    form.amount = '5'
    const body = ingredientPayload('fermentable', form, 'ebc', STORED_MALT, initial)
    expect(body).toMatchObject({ origin: 'UK', stock_item_id: 17, amount: 5 })
    expect(body).not.toHaveProperty('id')
    expect(body).not.toHaveProperty('recipe_id')
    expect(body).not.toHaveProperty('color_source')
    for (const key of Object.keys(body)) expect(WRITE_SCHEMA_KEYS[WRITE_SCHEMA.fermentable]).toContain(key)
  })

  it('keeps a colour the brewer did not touch exactly as stored', () => {
    const form = ingredientFormFrom('fermentable', STORED_MALT, 'ebc')
    expect(form.colour).toBe('6') // 3.0456 SRM, shown in EBC to one place
    const initial = { ...form }
    form.name = 'Maris Otter'
    const body = ingredientPayload('fermentable', form, 'ebc', STORED_MALT, initial)
    expect(body.color).toBe(3.0456)
  })

  it('lets a changed yield count: the potential it had gives way (#374)', () => {
    const malt = { ...STORED_MALT, yield_: 70, potential: 1.032 }
    const initial = ingredientFormFrom('fermentable', malt, 'ebc')
    const saved = (change: Partial<typeof initial>) =>
      ingredientPayload('fermentable', { ...initial, ...change }, 'ebc', malt, initial)
    expect(saved({ yield: '65' })).toMatchObject({ yield_: 65, potential: null })
    expect(saved({ yield: '65', potential: '1.030' })).toMatchObject({ yield_: 65, potential: 1.03 })
    expect(saved({ amount: '5' })).toMatchObject({ yield_: 70, potential: 1.032 })
    // An emptied yield is no reason to lose the only figure left.
    expect(saved({ yield: '' })).toMatchObject({ yield_: null, potential: 1.032 })
  })

  const STORED_HOP = {
    id: 5,
    recipe_id: 42,
    name: 'Fuggle',
    amount: 28,
    alpha: 4.5,
    use: 'Boil',
    time: 60,
    display_amount: '28 g',
    display_time: '60 min',
  }

  it('keeps a display string while its number is unchanged and clears it when it changes', () => {
    const form = ingredientFormFrom('hop', STORED_HOP, 'ebc')
    const initial = { ...form }
    form.alpha = '5'
    expect(ingredientPayload('hop', form, 'ebc', STORED_HOP, initial)).toMatchObject({
      alpha: 5,
      display_amount: '28 g',
      display_time: '60 min',
    })
    form.amount = '30'
    form.time = '45'
    expect(ingredientPayload('hop', form, 'ebc', STORED_HOP, initial)).toMatchObject({
      amount: 30,
      display_amount: null,
      time: 45,
      display_time: null,
    })
  })

  it('reads the same number anew when the use turns minutes into days, or days into minutes (#370)', () => {
    const boiled = { ...STORED_HOP, time: 5, display_time: '5.0 min' }
    const initial = ingredientFormFrom('hop', boiled, 'ebc')
    const dry = ingredientPayload('hop', { ...initial, use: 'Dry Hop' }, 'ebc', boiled, initial)
    expect(dry).toMatchObject({ use: 'Dry Hop', time: 5, display_time: null })
    expect(dryHopText(dry)).toBe('5 days')

    // An older import holds the minutes of a dry hop: 5 days are 7200.
    const old = { ...STORED_HOP, use: 'Dry Hop', time: 7200, display_time: '5.0 days' }
    const asDays = ingredientFormFrom('hop', old, 'ebc')
    expect(asDays.time).toBe('5')
    expect(ingredientPayload('hop', { ...asDays, use: 'Boil' }, 'ebc', old, asDays)).toMatchObject({
      use: 'Boil',
      time: 5,
      display_time: null,
    })
  })

  it('reads the unit of a stored yeast or misc amount', () => {
    expect(amountUnitOf('yeast', { display_amount: '2 pkg' })).toBe('pkg')
    expect(amountUnitOf('yeast', { amount_is_weight: true })).toBe('g')
    expect(amountUnitOf('misc', { unit: 'item' })).toBe('items')
    expect(amountUnitOf('misc', { unit: 'ml' })).toBe('ml')
    expect(amountUnitOf('misc', { unit: 'tsp' })).toBe('tsp')
    // Nothing says it: no unit is guessed (#302).
    expect(amountUnitOf('misc', { unit: null })).toBe('')
  })

  it('offers a stored choice that is not in the list rather than losing it', () => {
    expect(withCurrent(['Boil', 'Dry Hop'], 'Aroma')).toEqual(['Boil', 'Dry Hop', 'Aroma'])
    expect(withCurrent(['Boil', 'Dry Hop'], 'Boil')).toEqual(['Boil', 'Dry Hop'])
  })
})

describe('the ingredient library', () => {
  const HOPS = [
    { id: 1, name: 'Citra', alpha_acid_min: 11, alpha_acid_max: 13, form: 'pellet' },
    { id: 2, name: 'Saaz', alpha_acid_typical: 3.5 },
  ]

  it('is matched by name, ignoring case and spaces', () => {
    expect(libraryMatch(HOPS, ' citra ')?.id).toBe(1)
    expect(libraryMatch(HOPS, 'Cit')).toBeNull()
    expect(libraryMatch([], 'Citra')).toBeNull()
  })

  it('prefills a hop: the typical alpha, else the middle of the range, and its form', () => {
    const form = prefillFromLibrary('hop', emptyIngredientForm('hop'), HOPS[0], 'ebc')
    expect(form).toMatchObject({ name: 'Citra', alpha: '12', form: 'Pellet', use: 'Boil' })
  })

  it('prefills a malt colour in the brewer unit, and its yield', () => {
    const entry = { id: 3, name: 'Munich I', type: 'grain', color_ebc_min: 14, color_ebc_max: 18, yield_percent: 80 }
    expect(prefillFromLibrary('fermentable', emptyIngredientForm('fermentable'), entry, 'ebc')).toMatchObject({
      colour: '16',
      yield: '80',
      type: 'Grain',
    })
    const srm = prefillFromLibrary('fermentable', emptyIngredientForm('fermentable'), entry, 'srm')
    expect(Number(srm.colour)).toBeCloseTo(16 / EBC_PER_SRM, 1)
  })

  it('prefills a yeast and a misc', () => {
    const yeast = { id: 4, name: 'US-05', type: 'ale', form: 'dry', attenuation_typical: 81 }
    expect(prefillFromLibrary('yeast', emptyIngredientForm('yeast'), yeast, 'ebc')).toMatchObject({
      type: 'Ale',
      form: 'Dry',
      attenuation: '81',
    })
    const misc = { id: 5, name: 'Irish Moss', type: 'fining', use: 'boil', amount_typical: 5, amount_unit: 'g' }
    expect(prefillFromLibrary('misc', emptyIngredientForm('misc'), misc, 'ebc')).toMatchObject({
      type: 'Fining',
      use: 'Boil',
      amount: '5',
      unit: 'g',
    })
  })

  it.each([
    ['tablet', '1', 'items'],
    ['ml', '1', 'ml'],
    ['tsp', '', 'g'],
  ])('takes the usual amount of a misc in its own unit: %s (#376)', (amount_unit, amount, unit) => {
    const misc = { id: 6, name: 'Campden tablet', type: 'other', use: 'mash', amount_typical: 1, amount_unit }
    expect(prefillFromLibrary('misc', emptyIngredientForm('misc'), misc, 'ebc')).toMatchObject({ amount, unit })
  })
})
