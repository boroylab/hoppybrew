import { decimalMark } from './numbers'
import { shownFigure, tx } from './translate'

/**
 * An amount and its unit in words that are saved: "6.5 ml", "1 item". Always
 * English, because the server reads them back. Without a unit the number
 * stands alone: which one it was is not guessed (#227).
 */
export function savedAmountText(amount: number | string | null | undefined, unit?: string | null): string {
  if (amount == null || amount === '') return ''
  const number = Number(amount)
  const shown = Number.isFinite(number) ? String(Number(number.toFixed(3))) : String(amount)
  const word = unit === 'item' || unit === 'items' ? (number === 1 ? 'item' : 'items') : unit
  return word ? `${shown} ${word}` : shown
}

/** The same for the screen, as the language writes it: "6,5 ml", "1 ks". */
export function amountText(amount: number | string | null | undefined, unit?: string | null): string {
  const counted = unit === 'item' || unit === 'items'
  if (!counted) return shownFigure(decimalMark(savedAmountText(amount, unit)))
  const number = decimalMark(savedAmountText(amount))
  return number && `${number} ${Number(amount) === 1 ? tx('item##count') : tx('items##count')}`
}

const SHOWN_UNIT = /^\s*[\d.,]+\s*(\D.*?)\s*$/
const oneOf = (unit: string) => unit.toLowerCase().replace(/s$/, '')

/**
 * The amount of a recipe's or a batch's addition (#302): the number as it is,
 * in the unit the server gives, or alone when there is none. The row's own text
 * is used when it says something else, such as "1 tsp" beside 4.93 ml.
 */
export function additionText({ amount, unit, display_amount }: {
  amount?: number | string | null
  unit?: string | null
  display_amount?: string | null
}): string {
  const text = display_amount?.trim()
  const own = SHOWN_UNIT.exec(text ?? '')?.[1]
  if (text && !(own && unit && oneOf(own) === oneOf(unit))) return text
  return amountText(amount, unit) || text || ''
}

/**
 * The number and unit `additionText` shows, for a table that works with the
 * number: the "1 tsp" beside 4.93 ml is 1 in "tsp" (#372).
 */
export function additionParts({ amount, unit, display_amount }: Parameters<typeof additionText>[0]): {
  amount: number | null
  unit: string
} {
  const text = display_amount?.trim() ?? ''
  const own = SHOWN_UNIT.exec(text)?.[1]
  if (own && !(unit && oneOf(own) === oneOf(unit))) {
    return { amount: Number.parseFloat(text.replace(',', '.')), unit: own }
  }
  return { amount: amount == null || amount === '' ? null : Number(amount), unit: unit ?? '' }
}

/**
 * An amount as a brewer weighs it: malt (kg) and the rest to two decimals,
 * hops to 0.1 g. A scaled batch holds the exact amounts, so that scaling it
 * back gives the recipe's own (#231). An amount too small to show is left
 * exact rather than rounded to 0, which would read as "leave it out".
 */
export function shownAmount(kind: 'fermentables' | 'hops', exact: number): number {
  if (!Number.isFinite(exact)) return 0
  const steps = kind === 'hops' ? 10 : 100
  // The epsilon: 1.005 * 100 is 100.49999999999999, and a half goes up.
  const rounded = Math.round(exact * steps * (1 + Number.EPSILON)) / steps
  return rounded === 0 && exact > 0 ? exact : rounded
}

/** The amount of a batch's malt or hop row, "5.63 kg" or "1.8 g". */
export function weighedText(kind: 'fermentables' | 'hops', amount: number | string | null | undefined): string {
  const number = amount == null || amount === '' ? NaN : Number(amount)
  return amountText(Number.isFinite(number) ? shownAmount(kind, number) : amount, kind === 'hops' ? 'g' : 'kg')
}
