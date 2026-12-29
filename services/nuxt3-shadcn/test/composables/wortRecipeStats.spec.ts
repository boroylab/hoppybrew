/** The figures Planning compares with the style: the recipe's own, never made up. */
import { describe, expect, it } from 'vitest'
import { wortRecipeStats } from '@/composables/batchPlanningPhase/ingredients'

describe('the planned figures of a beer', () => {
  it('are the estimates when nobody typed any, without a tail of decimals but for the colour, which is converted first', () => {
    expect(wortRecipeStats({ og: null, fg: null, abv: null, est_og: 1.0744, est_fg: 1.0149, est_abv: 7.81, ibu: 34.32762055887149, est_color: 12.17 })).toEqual({
      abv: 7.81, ibu: 34.3, og: 1.0744, fg: 1.0149, color: expect.closeTo(23.97, 1),
    })
  })

  it('are what was typed over the estimates', () => {
    expect(wortRecipeStats({ og: 1.05, fg: 1.01, abv: 5.2, est_og: 1.0744, est_fg: 1.0149, est_abv: 7.81, ibu: 30 })).toMatchObject({ abv: 5.2, og: 1.05, fg: 1.01 })
  })

  it('are missing when the recipe has none (#229)', () => {
    const none = { abv: null, ibu: null, og: null, fg: null, color: null }
    expect(wortRecipeStats({})).toEqual(none)
    expect(wortRecipeStats(null)).toEqual(none)
    expect(wortRecipeStats({ og: null, est_og: 1.05, ibu: null })).toEqual({ ...none, og: 1.05 })
  })

  it('keep a real 0, which no gravity is', () => {
    expect(wortRecipeStats({ abv: 0, est_abv: 5, ibu: 0, est_color: 0, og: 0, est_og: 1.02 })).toEqual({
      abv: 0, ibu: 0, og: 1.02, fg: null, color: 0,
    })
  })
})
