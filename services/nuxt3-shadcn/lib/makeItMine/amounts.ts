/**
 * How much of a replacement goes in the beer.
 *
 * - **Malt and sugar** follow the size and the replacement's factor (a darker
 *   caramel malt needs less).
 * - **Hops** that boil for half an hour or more are there for bitterness, so
 *   their weight follows the alpha acid printed on the pack. Later additions
 *   are for aroma and keep their weight.
 * - **Yeast** is worked out from the size and the gravity, never from the
 *   original's packs: a sachet and a liquid pack are not the same thing. The
 *   grams and the packs for a litre come with the plan, from the yeast
 *   calculator (#261).
 * - **Additions** stay in the unit of the recipe: 6.5 ml of acid are not 6.5 g.
 *   What replaces one is dosed in its own way, so without a factor in the table
 *   there is no amount.
 */
import { additionGrams } from '@/lib/flavours/expected/fromRecord'
import { DRY_SACHET_G, isDryYeast, isLagerYeast, type PitchedYeast } from '@/lib/yeastPitch'
import type { Choices, MakeItMinePlan, NeedChoice, PlanGroup, PlanNeed, PlanOffer, PlanOption, PlanPart } from './types'

/** One row of the recipe, of any kind. */
export interface Row {
  id?: number
  name?: string | null
  amount?: number | null
  alpha?: number | null
  use?: string | null
  time?: number | null
  [field: string]: unknown
}

const LIST = { fermentable: 'fermentables', hop: 'hops', yeast: 'yeasts', misc: 'miscs' } as const
export type RecipeList = (typeof LIST)[keyof typeof LIST]

export const rowsOf = (plan: MakeItMinePlan, need: PlanNeed): Row[] => {
  const rows = (plan.recipe[LIST[need.kind]] ?? []) as unknown as Row[]
  return rows.filter((row) => need.lines.includes(Number(row.id)))
}

const BITTERING_MINUTES = 30
/** The alpha of a pack changes a weight by this much at most: beyond it, one of the two is wrong. */
const ALPHA_LIMITS = [0.4, 2.5] as const

export const scaleOf = (plan: MakeItMinePlan, choices: Pick<Choices, 'litres'>): number => {
  const from = Number(plan.recipe.batch_size)
  return from > 0 ? choices.litres / from : 1
}

export function isBittering({ use, time }: Row): boolean {
  // A first wort hop without a time is in for the whole boil (`recipe_ibu`).
  if (/first|fwh/i.test(use ?? '') && !Number(time ?? 0)) return true
  return /boil|first|fwh|^\s*$/i.test(use ?? '') && Number(time ?? 0) >= BITTERING_MINUTES
}

/** Is the part the ingredient the recipe asks for, not a replacement? */
export const isOriginal = (need: PlanNeed, part: PlanPart): boolean => need.options[0].parts[0].group === part.group

/** Times the weight of a hop addition, for a pack that is stronger or weaker. */
export function alphaFactor(row: Row, alpha: number | null): number {
  const asked = Number(row.alpha ?? 0)
  if (!isBittering(row) || !(asked > 0) || !alpha) return 1
  return Math.min(ALPHA_LIMITS[1], Math.max(ALPHA_LIMITS[0], asked / alpha))
}

/** The alpha acid the amounts are for: the pack's, else what is usual for a replacement. */
export const alphaFor = (need: PlanNeed, part: PlanPart, group: PlanGroup, offer?: PlanOffer | null): number | null =>
  offer?.alpha ?? (isOriginal(need, part) ? null : group.alpha)

/** An addition in its group's unit. The server says `ml` only when every row of the group is. */
const additionAmount = (row: Row, unit: string): number | null =>
  unit === 'ml' && String(row.unit ?? '').toLowerCase() === 'ml' && Number(row.amount) > 0 ? Number(row.amount) : additionGrams(row)

/** One row's amount in the version, or null when the recipe has none or nobody can say how much of a replacement it takes. */
export function rowAmount(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, row: Row, offer?: PlanOffer | null): number | null {
  const own = need.kind === 'misc' ? additionAmount(row, plan.groups[need.options[0].parts[0].group].unit) : row.amount
  if (part.factor === null || own === null || own === undefined || !(Number(own) >= 0)) return null
  const share = choices.needs[need.id]?.share ?? 1
  const strength = need.kind === 'hop' ? alphaFactor(row, alphaFor(need, part, plan.groups[part.group], offer)) : 1
  return Number(own) * scaleOf(plan, choices) * share * part.factor * strength
}

/** An addition counted in pieces nobody knows the weight of, such as one tablet: it follows the size too. */
export function countedAmount(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, row: Row): number | null {
  if (need.kind !== 'misc' || !row.unit || !(Number(row.amount) > 0) || additionGrams(row) !== null) return null
  return Number(row.amount) * scaleOf(plan, choices) * (choices.needs[need.id]?.share ?? 1)
}

/** Is it liquid yeast: what is bought, else the recipe's own. A replacement nobody sells is taken as dry. */
export function isLiquid(plan: MakeItMinePlan, need: PlanNeed, part: PlanPart, offer?: PlanOffer | null): boolean {
  if (need.kind !== 'yeast') return false
  return offer ? offer.liquid : isOriginal(need, part) && !isDryYeast(rowsOf(plan, need)[0] as PitchedYeast)
}

/** The plan with one shop's yeast counted as liquid or as dry: the shop does not say, the brewer does. */
export function withYeastForm(plan: MakeItMinePlan, productId: number, liquid: boolean): MakeItMinePlan {
  const said = (offer: PlanOffer) => (offer.product_id === productId ? { ...offer, liquid, pack: liquid ? 1 : DRY_SACHET_G } : offer)
  const groups = Object.entries(plan.groups).map(([key, group]) => [key, { ...group, offers: group.offers.map(said) }])
  return { ...plan, groups: Object.fromEntries(groups) }
}

/** The kind of yeast a part is, as the calculators tell it. */
export function pitchKind(plan: MakeItMinePlan, need: PlanNeed, part: PlanPart): 'ale' | 'lager' {
  const own = isOriginal(need, part) ? rowsOf(plan, need)[0] : undefined
  const { name, temp_high } = plan.groups[part.group]
  return isLagerYeast(own) || isLagerYeast({ name, max_temperature: temp_high }) ? 'lager' : 'ale'
}

/** Grams of dry yeast, or whole packs of liquid yeast. Null: the recipe has no gravity to count from. */
export function yeastAmount(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, liquid: boolean): number | null {
  const share = choices.needs[need.id]?.share ?? 1
  const perLitre = (liquid ? plan.liquid_yeast_packs_per_l : plan.dry_yeast_g_per_l)?.[pitchKind(plan, need, part)]
  if (!perLitre) return null
  const amount = choices.litres * perLitre
  return liquid ? Math.max(1, Math.ceil(Math.ceil(amount) * share - 1e-6)) : amount * share
}

/** This much too little is still enough: nobody opens a second kilo for 30 grams. */
export const PACK_SLACK = 0.03

/** Whole sachets for so many grams. */
export const sachets = (grams: number): number => Math.ceil((grams / DRY_SACHET_G) * (1 - PACK_SLACK))

/** All of one part that goes in the beer, in what the offer counts in. Null: the recipe does not say. */
export function partAmount(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, offer?: PlanOffer | null): number | null {
  if (need.kind === 'yeast') return yeastAmount(plan, choices, need, part, isLiquid(plan, need, part, offer))
  let sum = 0
  for (const row of rowsOf(plan, need)) {
    const amount = rowAmount(plan, choices, need, part, row, offer)
    if (amount === null) return null
    sum += amount
  }
  return sum
}

/** What the brewer takes from the shelf for a part, in what the offer counts in. */
export function shelfAmount(choices: Choices, need: PlanNeed, part: PlanPart, liquid: boolean): number {
  const taken = choices.needs[need.id]?.shelf?.[part.group] ?? 0
  return need.kind === 'yeast' && !liquid ? taken * DRY_SACHET_G : taken
}

/** Still to buy, nothing when the shelf has enough; null when the recipe names no amount. */
export function toBuy(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, part: PlanPart, offer?: PlanOffer | null): number | null {
  const shelf = shelfAmount(choices, need, part, isLiquid(plan, need, part, offer))
  const amount = partAmount(plan, choices, need, part, offer)
  if (amount === null) return shelf > 0 ? 0 : null
  // The shelf's amount is rounded: a gram less of it is no reason to buy a kilo.
  if (shelf >= amount * (1 - PACK_SLACK)) return 0
  return Math.round((amount - shelf) * 1e6) / 1e6
}

export const optionOf = (need: PlanNeed, id: string | null | undefined): PlanOption => need.options.find((option) => option.id === id) ?? need.options[0]

/** The unit a stock amount has to be in to count: yeast is counted in packs. */
export const shelfUnit = (group: PlanGroup): string => (group.kind === 'yeast' ? 'pkg' : group.unit)

/** What the shelf holds of a group and no other ingredient of this recipe takes. */
export function onShelf(plan: MakeItMinePlan, choices: Choices, group: string, except?: string): number {
  const unit = shelfUnit(plan.groups[group])
  const all = plan.groups[group].stock.filter((item) => item.unit === unit).reduce((sum, item) => sum + item.amount, 0)
  const elsewhere = Object.entries(choices.needs).reduce((sum, [id, choice]) => sum + (id === except ? 0 : choice.shelf?.[group] ?? 0), 0)
  return Math.max(0, all - elsewhere)
}

/** The choice that takes an option from the shelf, as far as it goes; null when there is nothing of it. */
export function fromShelf(plan: MakeItMinePlan, choices: Choices, need: PlanNeed, option: PlanOption): NeedChoice | null {
  const shelf: Record<string, number> = {}
  for (const part of option.parts) {
    const free = onShelf(plan, choices, part.group, need.id)
    const amount = partAmount(plan, choices, need, part)
    const wanted = amount === null ? 0 : need.kind === 'yeast' && !isLiquid(plan, need, part) ? sachets(amount) : amount
    const taken = Math.min(free, wanted)
    if (taken > 0) shelf[part.group] = Math.round(taken * 1000) / 1000
  }
  return Object.keys(shelf).length ? { ...choices.needs[need.id], option: option.id, shelf } : null
}
