/**
 * A batch's figures while it is planned (#298): the server works them out again
 * when its malt, hops or yeast are no longer the recipe's
 * (`batch_service.planned_figures`).
 */
import { isWortBased } from '@/lib/beverageTypes'
import { decimalMark } from '@/lib/numbers'
import { tx } from '@/lib/translate'

export interface PlannedFigures {
  og?: number | null
  fg?: number | null
  abv?: number | null
  est_og?: number | null
  est_fg?: number | null
  est_abv?: number | null
  /** What the ABV does with sugar that goes in after the boil, in the server's words. */
  abv_note?: string | null
  ibu?: number | null
  est_color?: number | null
  /** The typed or imported figures that stay, with what the ingredients give now. */
  worked_out?: Partial<Record<'og' | 'fg' | 'abv', number | null>> | null
}

type PlannedBatch<Recipe> = { recipe?: Recipe | null; planned_figures?: PlannedFigures | null; beverage_type?: string | null }

/** The batch's recipe with the figures of the batch's own ingredients. */
export const plannedRecipe = <Recipe extends object>(batch: PlannedBatch<Recipe>): (Recipe & PlannedFigures) | null | undefined =>
  batch.planned_figures ? { ...(batch.recipe as Recipe), ...batch.planned_figures } : batch.recipe

const SAID = { og: ['OG', 3, ''], fg: ['FG', 3, ''], abv: ['ABV', 1, '%'] } as const

/**
 * What to say when a figure somebody typed or imported stays although the malt
 * or the yeast is another; null when there is none, or both say the same.
 */
export function keptFigures(batch: PlannedBatch<object>): string | null {
  const planned = batch.planned_figures
  const kept: string[] = []
  const now: string[] = []
  for (const key of ['og', 'fg', 'abv'] as const) {
    const own = planned?.[key]
    const worked = planned?.worked_out?.[key]
    if (own == null || worked === undefined) continue
    const [label, digits, unit] = SAID[key]
    const say = (value: number) => `${label} ${decimalMark(value.toFixed(digits))}${unit}`
    if (worked !== null && say(worked) === say(own)) continue
    kept.push(say(own))
    if (worked !== null) now.push(say(worked))
  }
  if (!kept.length) return null
  const said = now.length
    ? tx('The recipe says {0}, as typed or imported, and that stays. The ingredients of this batch give about {1}.', [kept.join(', '), now.join(', ')])
    : tx('The recipe says {0}, as typed or imported, and that stays, although the ingredients of this batch are different.', [kept.join(', ')])
  const og = kept[0].startsWith('OG') && isWortBased(batch.beverage_type) ? planned?.og : null
  return og == null ? said : `${said} ${tx('Yeast and bitterness are counted at OG {0}.', [og.toFixed(3)])}`
}
