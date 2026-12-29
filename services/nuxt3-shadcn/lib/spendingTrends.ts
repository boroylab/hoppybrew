/**
 * How spending develops (#202): the years side by side, what a litre has cost
 * so far, and the price of the same thing each time it was bought. Out of the
 * summary of `composables/useSpending.ts`; no drawing here.
 */
import type {
  BoughtAgain,
  SpendingBasis,
  SpendingSummary,
  SpendingYear,
} from '@/composables/useSpending'

/** More years than this in a row without an order is a date typed wrong. */
const LONGEST_GAP = 40

export interface YearColumn {
  year: number
  orders: number
  total: number
  equipment: number
  ingredients: number
  /** Packaging, shipping, fees and the rest, less discounts and refunds. */
  rest: number
}

const inGroup = (year: SpendingYear, group: string, basis: SpendingBasis): number =>
  year.by_group.find((entry) => entry.key === group)?.[basis] ?? 0

const known = (summary: SpendingSummary): SpendingYear[] =>
  summary.by_year.filter((year) => /^\d+$/.test(year.key))

/** Every year from the first to `thisYear`, those with nothing in them too. */
function yearsOf(summary: SpendingSummary, thisYear: number): number[] {
  const seen = [
    ...known(summary).map((year) => Number(year.key)),
    ...summary.brewed.by_year.map((year) => year.year),
  ].sort((a, b) => a - b)
  if (!seen.length) return []
  const all = [...new Set([...seen, Math.max(thisYear, seen[seen.length - 1])])]
  return all.flatMap((year, i) => {
    const gap = i ? year - all[i - 1] : 1
    return gap > LONGEST_GAP ? [year] : Array.from({ length: gap }, (_, n) => year - gap + 1 + n)
  })
}

export function yearColumns(
  summary: SpendingSummary,
  basis: SpendingBasis,
  thisYear: number
): YearColumn[] {
  const byYear = new Map(known(summary).map((year) => [Number(year.key), year]))
  return yearsOf(summary, thisYear).map((year) => {
    const spent = byYear.get(year)
    if (!spent) return { year, orders: 0, total: 0, equipment: 0, ingredients: 0, rest: 0 }
    const equipment = inGroup(spent, 'equipment', basis)
    const ingredients = inGroup(spent, 'ingredients', basis)
    const total = spent[basis]
    // To the cent: 0.1 + 0.2 is not a discount.
    const rest = Math.round((total - equipment - ingredients) * 100) / 100
    return { year, orders: spent.orders, total, equipment, ingredients, rest }
  })
}

export type LitreShare = 'everything' | 'ingredients'

export interface LitrePoint {
  year: number
  /** Brewed that year. */
  litres: number
  /** What a litre had cost by the end of the year; null before the first brew. */
  cost: number | null
}

/**
 * Everything bought up to and including a year, shared over every litre brewed
 * up to then. Money of an unknown year counts from the start.
 */
export function litreCosts(
  summary: SpendingSummary,
  basis: SpendingBasis,
  share: LitreShare,
  thisYear: number
): LitrePoint[] {
  const amount = (year: SpendingYear) =>
    share === 'everything' ? year[basis] : inGroup(year, 'ingredients', basis)
  const spent = new Map(known(summary).map((year) => [Number(year.key), amount(year)]))
  const brewed = new Map(summary.brewed.by_year.map((year) => [year.year, year.litres]))
  let money = summary.by_year
    .filter((year) => !spent.has(Number(year.key)))
    .reduce((sum, year) => sum + amount(year), 0)
  let litres = 0
  return yearsOf(summary, thisYear).map((year) => {
    money += spent.get(year) ?? 0
    litres += brewed.get(year) ?? 0
    return { year, litres: brewed.get(year) ?? 0, cost: litres > 0 ? money / litres : null }
  })
}

export interface PriceDot {
  /** Where it lies: 0 is the first order of all, 1 the last. */
  x: number
  /** 0 is the lowest price drawn, 1 the highest. */
  y: number
  price: number
}

export interface PriceRow {
  thing: BoughtAgain
  dots: PriceDot[]
  from: number
  to: number
  /** Percent from the first price to the last; 0 is the same price. */
  change: number
}

/**
 * The rows on one scale, of time and of change, so a line that climbs twice as
 * high went up twice as much.
 */
export function priceRows(things: readonly BoughtAgain[], basis: SpendingBasis): PriceRow[] {
  const times = things.flatMap((thing) => thing.orders.map((order) => Date.parse(order.ordered_at)))
  const start = Math.min(...times)
  const span = Math.max(...times) - start
  const ratios = things.flatMap((thing) =>
    thing.orders.map((order) => order[basis] / thing.orders[0][basis])
  )
  const low = Math.min(...ratios)
  const height = Math.max(...ratios) - low
  return things.map((thing) => {
    const from = thing.orders[0][basis]
    const to = thing.orders[thing.orders.length - 1][basis]
    return {
      thing,
      from,
      to,
      change: Math.round((to / from - 1) * 100),
      dots: thing.orders.map((order) => ({
        x: span ? (Date.parse(order.ordered_at) - start) / span : 0.5,
        y: height ? (order[basis] / from - low) / height : 0.5,
        price: order[basis],
      })),
    }
  })
}
