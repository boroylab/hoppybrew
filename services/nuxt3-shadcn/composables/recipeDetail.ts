/**
 * Pure helpers of the recipe page (pages/recipes/[id]/index.vue): the colour
 * swatch, the style name and id, the edit form and its PATCH body, the batch a
 * recipe starts, the snapshot banner's batch label and the stock-link pairs.
 *
 * Extracted from the page with the logic unchanged (#66). Top-level composables
 * are auto-imported, so every name here says it belongs to the recipe page.
 */
import { gravityBoxValue } from '@/composables/recipeVitals'
import { isFilled } from '@/lib/numberBox'
import { getBeerHexFromColor, NO_COLOUR } from '@/lib/beerColor'
import { tx } from '@/lib/translate'
import type { BeerStyle } from '~/types/beer-style'
import type { BrewedBatchRef, Recipe } from '~/types/recipe'

/** The recipe types: the edit card, the create form and the list filter all offer these. */
export const RECIPE_DETAIL_TYPES = ['All Grain', 'Partial Mash', 'Extract', 'BIAB']

/**
 * The colour shown before a recipe has one: a neutral grey, for the swatch and
 * the glass alike. An empty recipe used to get an amber glass (SRM 10, a
 * placeholder) next to a grey swatch, which read as a colour it does not have.
 */
export const RECIPE_NO_COLOUR_HEX = NO_COLOUR

/**
 * The one colour of a stored colour value (SRM) on the recipe pages: the
 * swatch dot, the coloured figure and the beer glass all take it from here,
 * so they are the same shade at the same EBC. The scale is the glass's own
 * (`getBeerHexFromColor`); this page had a second SRM table of its own, so
 * the dot and the glass beside it were different shades. Grey when there is
 * no colour.
 */
export const recipeDetailSrmColor = (srm: number | null | undefined): string => {
  if (typeof srm !== 'number' || !Number.isFinite(srm)) return RECIPE_NO_COLOUR_HEX
  // Clamped up to SRM 1: `getBeerHexFromColor` treats 0 as "no colour".
  return getBeerHexFromColor(Math.max(1, srm))
}

/** The style's name, from a style that can be an object or a string. */
export const recipeDetailStyleName = (style: BeerStyle | string | null | undefined): string => {
  if (!style) return ''
  return typeof style === 'object' ? style.name || '' : style
}

/** The recipe's `style_id`, from the column or from the resolved relationship.
 *
 * Both are read because a payload reaching this page can carry either: the
 * detail endpoint returns `style_id` *and* the nested `style`, while some
 * mocks and older cached responses only have the nested object.
 */
export const recipeDetailStyleId = (
  r: Pick<Recipe, 'style_id' | 'style'> | null | undefined
): number | null =>
  r?.style_id ?? (typeof r?.style === 'object' ? (r.style?.id ?? null) : null)

/** A gravity to three decimals, or `--`. */
export const formatRecipeGravity = (g: number | null | undefined): string => {
  if (g === null || g === undefined) return '--'
  return g.toFixed(3)
}

/** How the snapshot banner names the batch: "#3 Name", either part, or "#id". */
export const brewedSnapshotBatchLabel = (
  batch: BrewedBatchRef | null | undefined
): string | null => {
  if (!batch) return null
  const name = batch.batch_name?.trim()
  const number = batch.batch_number ? `#${batch.batch_number}` : null
  return [number, name].filter(Boolean).join(' ') || `#${batch.id}`
}

/** The edit form: every box is text, converted on the way out. */
export interface RecipeEditForm {
  name: string
  type: string
  batchSize: string
  batchSizeUnit: string
  boilTime: string
  efficiency: string
  /** The recipe's own OG and FG (SG); empty unsets them. Never the estimates. */
  og: string
  fg: string
  notes: string
}

/** The form before a recipe has loaded. */
export const emptyRecipeEditForm = (): RecipeEditForm => ({
  name: '',
  type: 'All Grain',
  batchSize: '',
  batchSizeUnit: 'liters',
  boilTime: '',
  efficiency: '',
  og: '',
  fg: '',
  notes: '',
})

/** The form filled from a recipe. */
export const recipeEditFormFrom = (r: Recipe): RecipeEditForm => ({
  name: r.name || '',
  type: r.type || 'All Grain',
  batchSize: isFilled(r.batch_size) ? String(r.batch_size) : '',
  batchSizeUnit: 'liters',
  boilTime: isFilled(r.boil_time) ? String(r.boil_time) : '',
  efficiency: isFilled(r.efficiency) ? String(r.efficiency) : '',
  og: typeof r.og === 'number' ? String(r.og) : '',
  fg: typeof r.fg === 'number' ? String(r.fg) : '',
  notes: r.notes || '',
})

/** What the style picker binds: the recipe's style id as text, '' for none. */
export const recipeEditStyleId = (r: Recipe): string =>
  recipeDetailStyleId(r) === null ? '' : String(recipeDetailStyleId(r))

const boxNumber = (value: string): number | null => (isFilled(value) ? Number(value) : null)

/** Why the edit form can't be saved as it is; '' when it can. */
export const recipeEditProblem = (form: RecipeEditForm, saved: Recipe): string => {
  if (!form.name.trim()) return tx('Give the recipe a name.')
  // An old import without a size can still have its name corrected.
  if (Number(saved.batch_size) > 0 && !(Number(form.batchSize) > 0)) return tx('Enter the batch size: the amounts are for that many litres.')
  return ''
}

/**
 * Body of the recipe PATCH the edit form sends.
 *
 * Every key here is declared on `RecipePatch`, which now refuses an
 * undeclared one with a 422 instead of dropping it (#413). `style` used to be
 * in this list and was dropped on every save; it is `style_id` now. An empty
 * box is sent as null, which clears the figure: left out, the save said it had
 * worked and the old figure was back (#285). With no OG or FG the server's
 * estimate is shown in its place. 0 is a figure (#279). The batch size can't be
 * cleared (`recipeEditProblem`): the amounts mean nothing without it.
 */
export const recipeEditPatch = (form: RecipeEditForm, styleId: string) => ({
  name: form.name,
  type: form.type,
  style_id: styleId ? Number(styleId) : null,
  batch_size: boxNumber(form.batchSize),
  boil_time: boxNumber(form.boilTime),
  efficiency: boxNumber(form.efficiency),
  og: gravityBoxValue(form.og),
  fg: gravityBoxValue(form.fg),
  notes: form.notes,
})

/** An ingredient line as the stock links read it. */
export interface RecipeStockLinkRow {
  id?: number | string | null
  stock_item_id?: number | string | null
}

/**
 * The lines that are linked to a stock item, as [ingredient id, stock item id].
 * A line without an id or without a link is left out.
 */
export const recipeStockLinkPairs = (
  rows: RecipeStockLinkRow[] | null | undefined
): Array<[number, number]> => {
  const pairs: Array<[number, number]> = []
  for (const row of rows || []) {
    const ingredientId = Number(row.id)
    const linkId = Number(row.stock_item_id)
    if (!ingredientId || !linkId) continue
    pairs.push([ingredientId, linkId])
  }
  return pairs
}
