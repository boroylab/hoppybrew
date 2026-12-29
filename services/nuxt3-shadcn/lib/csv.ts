/**
 * CSV in and out, RFC 4180 style (#548).
 *
 * The beer-style import used to split each line on `,` and each file on `\n`,
 * so a name or description with a comma, a quote or a line break came back
 * mangled, and the page could not re-import its own export. There is no CSV
 * library in package.json and nothing else in the frontend parses CSV (the
 * product import is parsed by the backend), so this is the one small parser,
 * pure and tested.
 *
 * - Fields are separated by `,`, records by `\n` or `\r\n` (a lone `\r` too).
 * - A spreadsheet set to a language with decimal commas reads and writes `;`
 *   instead. It took `4.5` for the fourth of May, so in those languages the
 *   file is written its way: `;` and `4,5`. Both kinds are read.
 * - A field in double quotes may hold commas, line breaks and `""` (one `"`).
 * - A UTF-8 byte-order mark at the start is dropped (Excel writes one).
 * - Blank lines are skipped; a short row is not padded.
 * - A spreadsheet runs a cell that starts with `=` or its like as a formula, so
 *   such a text is written with a `'` before it, and read back without it.
 */

import { uiLocale } from '@/lib/translate'

/** A text a spreadsheet would run; a plain number like `-1.5` is none. */
const FORMULA = /^(?![+-]?\d+(?:[.,]\d+)?$)[=+\-@\t\r]/

const usesDecimalComma = () => (1.5).toLocaleString(uiLocale('en-GB')).includes(',')

/** What the first line separates its fields by: `,`, or `;` or a tab where that is there more often. */
const separatorOf = (text: string): string => {
  const line = (/^\uFEFF?((?:"[^"]*"|[^"\r\n])*)/.exec(text)?.[1] ?? '').replace(/"[^"]*"/g, '')
  const count = (separator: string) => line.split(separator).length
  return [';', '\t'].reduce((best, one) => (count(one) > count(best) ? one : best), ',')
}

/** A number in a file, with a decimal point or a decimal comma. */
export const csvNumber = (value: string): number =>
  parseFloat(/^[^.,]*,[^.,]*$/.test(value) ? value.replace(',', '.') : value)

/** The rows of a CSV text, each a list of its fields, unquoted. */
export function parseCsv(text: string): string[][] {
  const separator = separatorOf(text)
  const rows: string[][] = []
  let row: string[] = []
  let field = ''
  let quoted = false
  // Whether the current record has anything in it yet (a quoted empty field
  // counts), so a blank line is told apart from a record of one empty field.
  let started = false
  let i = text.charCodeAt(0) === 0xfeff ? 1 : 0

  const endField = () => {
    row.push(field[0] === "'" && FORMULA.test(field.slice(1)) ? field.slice(1) : field)
    field = ''
  }
  const endRow = () => {
    endField()
    if (started) rows.push(row)
    row = []
    started = false
  }

  for (; i < text.length; i++) {
    const c = text[i]
    if (quoted) {
      if (c === '"') {
        if (text[i + 1] === '"') {
          field += '"'
          i++
        } else {
          quoted = false
        }
      } else {
        field += c
      }
      continue
    }
    if (c === '"') {
      quoted = true
      started = true
    } else if (c === separator) {
      endField()
      started = true
    } else if (c === '\n' || c === '\r') {
      if (c === '\r' && text[i + 1] === '\n') i++
      endRow()
    } else {
      field += c
      started = true
    }
  }
  if (started) endRow()
  return rows
}

/**
 * One CSV field: nothing for null or undefined, `0` for zero, in quotes (with
 * `"` doubled) when it holds a separator, a quote or a line break, and never a
 * formula.
 */
export function csvField(value: unknown): string {
  if (value === null || value === undefined) return ''
  if (typeof value === 'number' && usesDecimalComma()) return String(value).replace('.', ',')
  const text = FORMULA.test(String(value)) ? `'${value}` : String(value)
  return /[",;\t\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text
}

/** A CSV text from rows of values, one record per line. */
export function toCsv(rows: unknown[][]): string {
  const separator = usesDecimalComma() ? ';' : ','
  return rows.map((row) => row.map(csvField).join(separator)).join('\n')
}
