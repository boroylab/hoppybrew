/**
 * What a number box understands (#257). `components/ui/input/NumberInput.vue`
 * is the box.
 *
 * The browser's own `type="number"` reads a comma by the *browser's* language:
 * in an English Chrome the comma of "5,4" vanished while typing and 54 was
 * saved; in Firefox the box kept showing 5,4 and handed over nothing. A brewer
 * writes both, so here a comma and a point are the same thing, always. The
 * comma is never a thousands separator: "1,012" is a gravity.
 */

/** The text of a number that is being typed: "", "-", "5,", ".5", "-0,3". */
const TYPING = /^-?\d*[.,]?\d*$/

/**
 * What the box holds after an edit: the text itself while it is a number (or
 * the start of one), the number inside a pasted "12,5 g" or "1 234,5", and
 * null when there is none -- the box then keeps what it had.
 */
export function numberText(typed: string): string | null {
  // Every kind of space, the no-break ones a table is copied with as well, and
  // the minus sign that is not a hyphen.
  const text = typed.replace(/\s+/g, '').replace(/\u2212/g, '-')
  if (TYPING.test(text)) return text
  const pasted = /^(-?[\d.,]*\d)\D*$/.exec(text)
  if (!pasted) return null
  // More than one separator is a big number from elsewhere: "1.234,50". Its
  // last one is the decimal, unless it is the same sign repeated.
  const digits = pasted[1]!
  const marks = digits.match(/[.,]/g) ?? []
  if (marks.length < 2) return digits
  const last = marks[marks.length - 1]!
  if (marks.filter((mark) => mark === last).length > 1) return null
  const at = digits.lastIndexOf(last)
  return digits.slice(0, at).replace(/[.,]/g, '') + digits.slice(at)
}

/** The number a box's text stands for; null for an empty or unfinished one. */
export function numberOf(text: string): number | null {
  if (!/\d/.test(text)) return null
  const value = Number(text.replace(',', '.'))
  return Number.isFinite(value) ? value : null
}

/**
 * A gravity written without its point: 1050 is 1.050 (#252). Nothing else is
 * guessed at: 50 may be points, 12.5 may be Plato.
 */
export const gravityOf = (value: number): number =>
  value >= 900 && value <= 1200 ? value / 1000 : value

/** The gravities a form takes, the server's too (`strict_input.py`). */
export const isGravity = (value: number): boolean => value >= 0.9 && value <= 1.2

/** Whether a form's box holds a figure. 0 is one; only an empty box is empty. */
export const isFilled = (value: unknown): boolean =>
  value !== null && value !== undefined && String(value).trim() !== ''

/** One arrow key's step up or down, without 0.1 + 0.2 = 0.30000000000000004. */
export function stepped(value: number | null, step: number, direction: 1 | -1, min?: number, max?: number): number {
  const places = Math.max(decimals(step), decimals(value ?? 0))
  let next = Number(((value ?? 0) + direction * step).toFixed(places))
  if (min !== undefined && next < min) next = min
  if (max !== undefined && next > max) next = max
  return next
}

const decimals = (value: number): number => {
  const text = String(value)
  return text.includes('.') ? Math.min(text.length - text.indexOf('.') - 1, 10) : 0
}
