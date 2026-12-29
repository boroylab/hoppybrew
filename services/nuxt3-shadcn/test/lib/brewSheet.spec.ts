/** The printed brew sheet has every step with its amount, temperature and time (#467). */
import { expect, it } from 'vitest'
import { brewSheetSections, type BrewSheetFacts } from '@/lib/brewSheet'
import { defaultBrewDayState } from '@/composables/brewDay'
import { plannedMashEndMinutes } from '@/composables/brewDayMash'
import { brewDayWater } from '@/composables/brewDayWater'

const BEER = {
  id: 1,
  batch_size: 20,
  recipe: { boil_time: 60 },
  inventory_fermentables: [
    { id: 1, name: 'Pale malt', amount: 4.5 },
    { id: 2, name: 'Sugar', amount: 0.3, mashed: false },
  ],
  inventory_hops: [
    { id: 1, name: 'Bittering hop', amount: 20, use: 'Boil', time: 60 },
    { id: 2, name: 'Aroma hop', amount: 30, use: 'Whirlpool', time: 20 },
    { id: 3, name: 'Dry hop', amount: 50, use: 'Dry Hop', time: 3 },
  ],
  inventory_miscs: [
    { id: 1, name: 'Gypsum', amount: 4, unit: 'g', use: 'Mash' },
    { id: 2, name: 'Fining', amount: 1, unit: 'items', use: 'Boil', time: 10 },
    { id: 3, name: 'Orange peel', amount: 5, unit: 'g', use: 'Secondary' },
  ],
  inventory_yeasts: [{ id: 1, name: 'Ale yeast', amount: 1, amount_is_weight: false }],
}
const STEPS = [
  { id: 1, name: 'Mash in', step_temp: 65, step_time: 60 },
  { id: 2, name: 'Mash out', step_temp: 76, step_time: 10, ramp_time: 11 },
]
const facts = (batch: object): BrewSheetFacts => ({
  state: defaultBrewDayState(),
  mashSteps: STEPS,
  mashProblem: '',
  mashEndMin: plannedMashEndMinutes(STEPS, {}),
  learnedRamps: {},
  water: brewDayWater(batch, null),
  pitching: { min: 18, max: 22, source: 'yeast', kind: 'ale' },
})
const written = (batch: object, more: Partial<BrewSheetFacts> = {}) =>
  brewSheetSections(batch, { ...facts(batch), ...more }).map(({ title, lines, notes }) => [
    title,
    ...notes,
    ...lines.map((line) => [line.when, line.name, line.amount].filter(Boolean).join(' | ')),
  ])

it('has the whole brew day in its order', () => {
  const sheet = written(BEER)
  expect(sheet[0]![0]).toBe('Water and malt')
  expect(sheet[0]).toContain('Pale malt | 4.5 kg')
  expect(sheet[0]!.some((line) => /^Mash water \| [\d.]+ L$/.test(line))).toBe(true)
  expect(sheet.slice(1)).toEqual([
    // 60 + 11 to heat up + 10.
    ['Mashing', 'The whole mash takes 81 min, with the time to heat up between the steps.',
      'into the mash | Gypsum | 4 g', '65 °C | Mash in | 60 min', '76 °C | Mash out (heat up for 11 min) | 10 min'],
    ['Boil', 'Boil length: 60 min', 'Additions — add at the marked time remaining',
      'usually in the boil | Sugar | 0.3 kg', '60 min | Bittering hop | 20 g', '10 min | Fining | 1 item'],
    ['Whirlpool / hopstand', '80 °C, 20 min', 'Aroma hop | 30 g'],
    ['Chilling', 'Pitch the yeast at 18–22 °C. That is what your yeast works at.', 'Ale yeast | 1 pkg'],
    ['Later', 'Dry Hop, 3 days | Dry hop | 50 g', 'Secondary | Orange peel | 5 g'],
    expect.arrayContaining(['Cleaning']),
  ])
})

it('says what is not known instead of leaving it out', () => {
  const [, mashing, boil] = written({ ...BEER, recipe: {} }, { mashSteps: [], mashEndMin: null })
  expect(mashing).toContain('No mash profile selected')
  expect(boil).toContain('The recipe has no boil time, so 60 min is counted.')
  const untimed = written(BEER, { mashSteps: [{ name: 'Rest', step_temp: 66 }], mashEndMin: null })
  expect(untimed[1]).toContain('66 °C | Rest | no time')
})

it('has the steps of a cider, and none of a beer', () => {
  const sheet = written({
    beverage_type: 'cider',
    batch_size: 10,
    inventory_fermentables: [{ id: 1, name: 'Apple juice', type: 'Juice', amount: 10, amount_is_weight: false }],
    inventory_miscs: [
      { id: 1, name: 'Campden', amount: 2, unit: 'items', use: 'Must' },
      { id: 2, name: 'Oak', amount: 10, unit: 'g', use: 'Secondary' },
    ],
    inventory_yeasts: [{ id: 1, name: 'Cider yeast', amount: 1, amount_is_weight: false }],
  })
  expect(sheet.slice(0, 4)).toEqual([
    ['Prepare must', 'Apple juice | 10 L'],
    ['Treat must', 'Then wait 24 h before the yeast.', 'Campden | 2 items'],
    ['Pitch yeast', 'Cider yeast | 1 pkg'],
    ['Later', 'Secondary | Oak | 10 g'],
  ])
  expect(sheet).toHaveLength(5)
})
