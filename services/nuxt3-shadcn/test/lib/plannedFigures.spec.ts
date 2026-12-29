/** A planned batch's figures are its own malt's, hops' and yeast's (#298). */
import { describe, expect, it } from 'vitest'
import { wortRecipeStats } from '@/composables/batchPlanningPhase/ingredients'
import { batchFlavourInput } from '@/lib/flavours/expected'
import { keptFigures, plannedRecipe } from '@/lib/plannedFigures'

const recipe = { name: 'Pale', og: null, fg: null, abv: null, est_og: 1.073, est_fg: 1.015, est_abv: 7.5, ibu: 46, est_color: 5 }
const planned_figures = { og: null, fg: null, abv: null, est_og: 1.101, est_fg: 1.02, est_abv: 10.3, ibu: 66, est_color: 7, worked_out: null }

describe('the figures of a planned batch', () => {
  it('are the recipe’s until its ingredients change, then those the server worked out', () => {
    expect(plannedRecipe({ recipe })).toBe(recipe)
    expect(plannedRecipe({ recipe: null })).toBeNull()
    const batch = { recipe, planned_figures }
    expect(plannedRecipe(batch)?.name).toBe('Pale')
    expect(wortRecipeStats(plannedRecipe(batch))).toMatchObject({ og: 1.101, fg: 1.02, abv: 10.3, ibu: 66 })
    expect(batchFlavourInput(batch)).toMatchObject({ og: 1.101, abv: 10.3, ibu: 66 })
    expect(keptFigures(batch)).toBeNull()
  })

  it('a figure that cannot be worked out any more is missing, not the old one', () => {
    const gone = { ...planned_figures, est_og: null, est_fg: null, est_abv: null, ibu: null }
    expect(wortRecipeStats(plannedRecipe({ recipe, planned_figures: gone }))).toMatchObject({ og: null, abv: null, ibu: null })
  })
})

describe('a typed or imported figure that stays', () => {
  const own = { ...planned_figures, og: 1.05, fg: 1.01, abv: 5.2 }

  it('is named with what the ingredients give now', () => {
    const note = keptFigures({ planned_figures: { ...own, worked_out: { og: 1.0783, fg: 1.0157, abv: 8.21 } } })
    expect(note).toContain('OG 1.050, FG 1.010, ABV 5.2%')
    expect(note).toContain('OG 1.078, FG 1.016, ABV 8.2%')
    expect(note).toContain('counted at OG 1.050')
  })

  it('is not named when both say the same, or its ingredients did not change', () => {
    expect(keptFigures({ planned_figures: { ...own, worked_out: null } })).toBeNull()
    expect(keptFigures({ planned_figures: { ...own, worked_out: { og: 1.0502 } } })).toBeNull()
    const note = keptFigures({ planned_figures: { ...own, worked_out: { og: 1.0502, fg: 1.0157 } } })
    expect(note).toContain('FG 1.010')
    expect(note).not.toContain('OG')
  })

  it('is named alone when the ingredients cannot say', () => {
    expect(keptFigures({ planned_figures: { ...own, worked_out: { og: null } } })).toContain('OG 1.050')
  })

  it('counts no yeast and no bitterness for a cider', () => {
    expect(keptFigures({ beverage_type: 'cider', planned_figures: { ...own, worked_out: { og: 1.06 } } })).not.toContain('counted')
  })
})
