/**
 * A number for the screen, written as the chosen language writes it: 1.5 is
 * "1,5" in Slovak and Czech. English keeps what each caller had: a fixed
 * locale, or the browser's own.
 */
import { currentLanguage, uiLocale } from './translate'

export interface NumberLook {
  /** No more decimals than this. */
  atMost?: number
  /** Always this many decimals, and no thousands separator: a measurement. */
  exactly?: number
  /** The locale while the app is in English; the browser's when left out. */
  english?: string
}

export function shownNumber(value: number, { atMost, exactly, english }: NumberLook = {}): string {
  if (exactly !== undefined) {
    return new Intl.NumberFormat(uiLocale(english ?? 'en-GB'), {
      minimumFractionDigits: exactly,
      maximumFractionDigits: exactly,
      useGrouping: false,
    }).format(value)
  }
  return new Intl.NumberFormat(
    uiLocale(english),
    atMost === undefined ? {} : { maximumFractionDigits: atMost }
  ).format(value)
}

/**
 * A number or a figure that is already rounded, with the language's decimal
 * mark: 18.4 is "18,4" in Slovak and Czech, and in English what it was. Nothing
 * for nothing. For reading only: what is saved keeps its point.
 */
export function decimalMark(figure: number | string | null | undefined): string {
  if (figure === null || figure === undefined) return ''
  return currentLanguage() === 'en' ? String(figure) : String(figure).replace(/(\d)\.(?=\d)/g, '$1,')
}

/**
 * Money for the screen: "€20.70" in English, "20,70 €" in Slovak and Czech.
 * One place for it: the order pages wrote euros the German way in English too,
 * the dashboard the browser's way, and the rest the English way. `whole` leaves
 * out the cents, for a chart.
 */
export function shownMoney(amount: number, currency = 'EUR', whole = false): string {
  try {
    return new Intl.NumberFormat(uiLocale('en-US'), {
      style: 'currency',
      currency,
      ...(whole ? { maximumFractionDigits: 0 } : {}),
    }).format(amount)
  } catch {
    // A price list can hold a currency that is no code, such as "KČ".
    return `${amount.toFixed(2)} ${currency}`
  }
}
