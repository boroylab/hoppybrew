/**
 * What an order's rows cost, with and without VAT (#688).
 *
 * `order_cost` is a row's cost in EUR **without** VAT, as it always was. Since
 * #688 a row also says its VAT rate and currency:
 *
 * - `vat_rate` -- a fraction (0.27); `null` is the flat 20 % every row had
 *   before, so an old order totals what it always did. Since 2.1.1 a row
 *   leaving the shopping list is given the install's VAT rate (Settings; 0
 *   when none is set), so only a row ordered before then has `null`;
 * - `order_cost_gross` -- EUR **with** VAT as the invoice charged it; `null`
 *   means `order_cost * (1 + vat_rate)`;
 * - `currency` and `original_cost_gross` -- what the shop charged, with VAT,
 *   when that was not EUR.
 *
 * The API sends the decimals as strings ("10.50"). No row is rounded: a total
 * is rounded once, when it is shown.
 */
import { shownMoney } from '@/lib/numbers'
import { tx } from '@/lib/translate'

export const LEGACY_VAT_RATE = 0.2

type Money = number | string | null | undefined

/** The money fields of a shopping-list row; the API's `WantedItem` has them. */
export interface OrderCostRow {
  category?: string | null
  order_cost?: Money
  vat_rate?: Money
  order_cost_gross?: Money
  currency?: string | null
  original_cost_gross?: Money
}

const num = (value: Money): number | null => {
  if (value === null || value === undefined || value === '') return null
  const parsed = typeof value === 'number' ? value : parseFloat(value)
  return Number.isFinite(parsed) ? parsed : null
}

/** The row's VAT rate as a fraction; a row from before #688 is 20 %. */
export const rowVatRate = (row: OrderCostRow): number => num(row.vat_rate) ?? LEGACY_VAT_RATE

export interface Cost {
  exVat: number
  gross: number
}

/**
 * A price with VAT and the part without it. A shop's price includes VAT, and
 * so does what a person types in a cost box: VAT is taken out of it and never
 * put on top (#226). 24.60 at 23 % is 20.00 without.
 */
export const costWithVat = (gross: number, rate: number): Cost => ({ exVat: gross / (1 + rate), gross })

/** The rows that are money back, whichever sign their amount was typed with. */
const MONEY_BACK: ReadonlySet<string> = new Set(['discount', 'refund'])

/** Is the row money back rather than money spent? */
export const isMoneyBack = (row: OrderCostRow): boolean => MONEY_BACK.has(row.category ?? '')

/** An amount of `row`: less than nothing on a discount or a refund, as on Spending. */
const signed = (row: OrderCostRow, amount: number | null): number | null =>
  amount && isMoneyBack(row) ? -Math.abs(amount) : amount

/** An order row's cost in EUR, or `null` for a row with no cost. */
export const rowCost = (row: OrderCostRow): Cost | null => {
  const rate = rowVatRate(row)
  const exVat = signed(row, num(row.order_cost))
  const gross = signed(row, num(row.order_cost_gross))
  if (exVat === null) return gross === null ? null : costWithVat(gross, rate)
  return { exVat, gross: gross ?? exVat * (1 + rate) }
}

/** What an order row costs with VAT, to the cent; null with no cost, 0 when it was free (#385). */
export const rowPriceWithVat = (row: OrderCostRow): number | null => {
  const cost = rowCost(row)
  return cost ? Math.round(cost.gross * 100) / 100 : null
}

export interface OrderCostTotals {
  /** Some row says what it cost, 0 included: a total of nothing is then €0.00, else it is not known (#385). */
  priced: boolean
  exVat: number
  gross: number
  vat: number
  /** The VAT rates of the costed rows, as fractions, smallest first. */
  rates: number[]
  /** What was charged in each currency other than EUR, with VAT; none when a row does not say (#409). */
  originals: { currency: string; gross: number }[]
}

export const orderCostTotals = (rows: readonly OrderCostRow[]): OrderCostTotals => {
  let exVat = 0
  let gross = 0
  const rates = new Set<number>()
  const originals = new Map<string, number>()
  let allSay = true
  for (const row of rows) {
    const cost = rowCost(row)
    if (!cost) continue
    exVat += cost.exVat
    gross += cost.gross
    rates.add(Math.round(rowVatRate(row) * 10000) / 10000)
    const currency = (row.currency || 'EUR').toUpperCase()
    const original = signed(row, num(row.original_cost_gross))
    if (currency !== 'EUR' && original !== null) {
      originals.set(currency, (originals.get(currency) ?? 0) + original)
    } else if (cost.gross) {
      allSay = false
    }
  }
  return {
    priced: rates.size > 0,
    exVat,
    gross,
    vat: gross - exVat,
    rates: [...rates].sort((a, b) => a - b),
    originals: !allSay ? [] : [...originals].map(([currency, total]) => ({ currency, gross: total })),
  }
}

const percent = (rate: number) => `${Math.round(rate * 1000) / 10}%`

/** "VAT 20%", "VAT 20–27%", or "VAT" when nothing is costed. */
export const vatLabel = (rates: readonly number[]): string => {
  if (rates.length === 0) return 'VAT'
  if (rates.length === 1) return tx('VAT {0}', [percent(rates[0])])
  return tx('VAT {0}–{1}', [percent(rates[0]), percent(rates[rates.length - 1])])
}

/**
 * The order page's VAT label: "VAT" alone for an order all at the old 20 %,
 * as that page always wrote it, else the rates ("VAT 27%").
 */
export const orderPageVatLabel = (rates: readonly number[]): string =>
  rates.length === 1 && rates[0] === LEGACY_VAT_RATE ? 'VAT' : vatLabel(rates)

/** An amount in a currency as the app writes money ("€54.30"). */
export const formatMoney = (amount: number | null | undefined, currency = 'EUR'): string => {
  if (amount === null || amount === undefined || Number.isNaN(amount)) return '–'
  try {
    return shownMoney(amount, currency)
  } catch {
    return `${amount.toFixed(2)} ${currency}`
  }
}

/** "HUF 12,700.00" for each non-EUR currency of an order; '' when all EUR. */
export const originalsText = (totals: OrderCostTotals): string =>
  totals.originals.map((o) => formatMoney(o.gross, o.currency)).join(' + ')

/** "HUF 10,160.00 incl. VAT" for a row charged in another currency; '' for EUR. */
export const rowOriginalText = (row: OrderCostRow): string => {
  const amount = signed(row, num(row.original_cost_gross))
  const currency = (row.currency || 'EUR').toUpperCase()
  if (amount === null || currency === 'EUR') return ''
  return tx('{0} incl. VAT', [formatMoney(amount, currency)])
}
