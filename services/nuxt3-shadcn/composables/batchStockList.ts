/**
 * The list of what a batch takes from stock: its rows, the amount each
 * proposes and what is sent (components/batch/BatchStockDialog.vue).
 *
 * Which stock item an ingredient is, the server answers
 * (`GET /batches/{id}/stock`); here is only what the person changes: another
 * stock item, another amount, or leaving a line out.
 */
import type { BatchStockKind, BatchStockLine } from '@/composables/inventoryLedger/types'
import { convertUnits, normalizeUnit } from '@/composables/supplierCost'
import type { ConsumeLine } from '@/composables/useInventory'
import { tx } from '@/lib/translate'

/** A stock item an ingredient can be taken from. */
export interface StockChoice {
  id: number
  name: string
  category: string
  unit: string
  onHand: number
}

/** One ingredient still to take, as the list holds it. */
export interface StockPickRow {
  key: string
  line: BatchStockLine
  /** Ticked: it is taken. */
  take: boolean
  /** What the amount box holds. */
  amount: string
  unit: string
  itemId: number | null
  /** The amount and stock item boxes are shown. */
  editing: boolean
}

/** An amount without binary leftovers: 0.30000000004 is "0.3". */
export const shownQuantity = (value: number): string => String(Number(value.toFixed(3)))

/** What a line still has to take (above zero) or took too much of, in its unit (#242). */
export function takenDifference(line: BatchStockLine): number {
  const { quantity, wanted } = line.taken ?? {}
  // Set to nothing: "Put back" is the way for all of it.
  return line.status === 'taken' && quantity != null && wanted ? wanted - quantity : 0
}

/** A line taken before that the batch asks another amount of now (#379). */
export interface StockChangeRow {
  key: string
  line: BatchStockLine
  /** Ticked: the start takes the rest, or puts the extra back. */
  take: boolean
}

const keyOf = (line: BatchStockLine) => `${line.inventory_item_type}:${line.inventory_item_id}`

/** The lines with a difference, ticked. */
export const changeRows = (lines: BatchStockLine[]): StockChangeRow[] =>
  lines.filter((line) => takenDifference(line) !== 0).map((line) => ({ key: keyOf(line), line, take: true }))

/** What an amount box holds, a comma being a decimal point; null when it is no amount. */
export function typedQuantity(text: string): number | null {
  const value = Number(String(text).trim().replace(',', '.'))
  return String(text).trim() !== '' && Number.isFinite(value) && value > 0 ? value : null
}

/**
 * What a line still needs beside what was recorded for it by hand (#408): the
 * rest, or `null` when nothing is left or nobody can compare the two.
 */
function besideByHand(line: Pick<BatchStockLine, 'amount' | 'unit' | 'by_hand'>): number | null {
  if (!line.by_hand || line.amount == null) return line.amount ?? null
  const recorded = line.unit ? convertUnits(line.by_hand.quantity, line.by_hand.unit, line.unit) : null
  return recorded != null && line.amount - recorded > 0.001 ? line.amount - recorded : null
}

/** The units the server turns into one another when it takes a line. */
const SERVER_UNITS = new Set(['mg', 'g', 'kg', 'oz', 'lb', 'ml', 'l'])

/**
 * The amount and unit a line proposes to take from an item counted in
 * `stockUnit`: the batch's own when stock can be counted in it, else nothing
 * in the stock's unit, for the person to fill in. 5 grams of a fining are not
 * 5 packs of it.
 *
 * A misc that does not say its unit is grams or millilitres, whichever its
 * stock is counted in, or pieces.
 */
export function proposedAmount(
  line: Pick<BatchStockLine, 'amount' | 'unit' | 'inventory_item_type'>,
  stockUnit: string
): { amount: string; unit: string } {
  const none = { amount: '', unit: stockUnit }
  if (line.amount == null || !(line.amount > 0)) return none
  let unit = line.unit ?? null
  if (unit == null) {
    if (line.inventory_item_type !== 'misc') return none
    unit = ['g', 'ml', 'pcs'].find((u) => convertUnits(1, u, stockUnit) != null) ?? null
    if (unit == null) return none
  }
  const inStock = convertUnits(line.amount, unit, stockUnit)
  if (inStock == null) return none
  const known = normalizeUnit(unit)
  return SERVER_UNITS.has(known)
    ? { amount: shownQuantity(line.amount), unit: known }
    : { amount: shownQuantity(inStock), unit: stockUnit }
}

/** The stock items a line can be taken from: its kind, what the server suggests
 * first (#250), then the likeliest name. */
export function choicesFor(line: BatchStockLine, stock: StockChoice[]): StockChoice[] {
  const words = (text: string | null | undefined) =>
    String(text ?? '').toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((word) => word.length > 2)
  const wanted = new Set(words(line.name))
  const suggested = new Set((line.suggestions ?? []).map((item) => item.id))
  const score = (item: StockChoice) =>
    (suggested.has(item.id) ? 100 : 0) + words(item.name).filter((word) => wanted.has(word)).length
  const found = line.stock_item
  const own = stock.filter((i) => i.category === line.inventory_item_type || i.id === found?.id)
  // The server's match can be a retired item, which the stock list leaves out.
  if (found && !own.some((i) => i.id === found.id)) {
    own.push({
      id: found.id,
      name: found.name,
      category: line.inventory_item_type,
      unit: found.unit,
      onHand: found.on_hand,
    })
  }
  return own
    .map((item) => ({ item, score: score(item) }))
    .sort((a, b) => b.score - a.score)
    .map(({ item }) => item)
}

/** The rows of the lines not taken yet: ticked when there is something to take. */
export function pickRows(lines: BatchStockLine[]): StockPickRow[] {
  return lines
    .filter((line) => line.status === 'open')
    .map((line) => {
      const item = line.stock_item ?? null
      const rest = besideByHand(line)
      // Recorded by hand already: left for the person to say that it is more.
      const proposed = item ? proposedAmount({ ...line, amount: rest ?? line.amount }, item.unit) : { amount: '', unit: '' }
      return {
        key: keyOf(line),
        line,
        take: item != null && proposed.amount !== '' && rest != null,
        amount: proposed.amount,
        unit: proposed.unit,
        itemId: item?.id ?? null,
        editing: item != null && proposed.amount === '',
      }
    })
}

/** Another stock item for a row: the amount is proposed again, and ticked. */
export function chooseItem(row: StockPickRow, item: StockChoice | null) {
  row.itemId = item?.id ?? null
  const proposed = item ? proposedAmount(row.line, item.unit) : { amount: '', unit: '' }
  row.amount = proposed.amount
  row.unit = proposed.unit
  row.take = proposed.amount !== ''
}

/** Whether a row is taken as it stands: ticked, from something, an amount. */
export const isTaken = (row: StockPickRow): boolean =>
  row.take && row.itemId != null && typedQuantity(row.amount) != null

/** What is sent for the ticked rows. */
export function linesToTake(rows: StockPickRow[], stockUnitOf: (id: number) => string): ConsumeLine[] {
  return rows.filter(isTaken).map((row) => {
    const itemId = row.itemId as number
    const amount = typedQuantity(row.amount) as number
    const stockUnit = stockUnitOf(itemId)
    const server =
      SERVER_UNITS.has(normalizeUnit(row.unit)) && SERVER_UNITS.has(stockUnit.trim().toLowerCase())
    return {
      inventory_item_type: row.line.inventory_item_type as BatchStockKind,
      inventory_item_id: row.line.inventory_item_id,
      quantity_used: server ? amount : (convertUnits(amount, row.unit, stockUnit) ?? amount),
      unit: server ? row.unit : stockUnit,
      stock_item_id: itemId,
    }
  })
}

/** What a row can be taken from, in that order, and how many of the first
 * one's unit one of each one's own is. */
function sourcesOf(row: StockPickRow, stock: StockChoice[]): { item: StockChoice; each: number }[] {
  const { stock_item: found, also } = row.line
  const same = found ? [{ id: found.id, each: 1 }, ...(also ?? [])] : []
  // Another item than the ingredient's own is the only one it is taken from.
  const picked = same.find(({ id }) => id === row.itemId) ?? { id: row.itemId, each: 1 }
  return [picked, ...(same.includes(picked) ? same.filter((s) => s !== picked) : [])].flatMap((source) => {
    const item = stock.find(({ id }) => id === source.id)
    return item ? [{ item, each: source.each / picked.each }] : []
  })
}

/** What a ticked row comes from: the items that give some, and what all of them have. */
export interface StockDrawn {
  from: StockChoice[]
  onHand: number
  short: boolean
}

/**
 * The stock items behind each ticked row, as the server shares them out
 * (#342): each until it is empty, and what the first rows leave for the next.
 * With 70 g and 60 g of a hop, 100 g come from both.
 */
export function drawnFrom(rows: StockPickRow[], stock: StockChoice[]): Map<string, StockDrawn> {
  const left = new Map(stock.map((item) => [item.id, Math.max(0, item.onHand)]))
  const drawn = new Map<string, StockDrawn>()
  for (const row of rows.filter(isTaken)) {
    const sources = sourcesOf(row, stock)
    const first = sources[0]?.item
    if (!first) continue
    let wanted = convertUnits(typedQuantity(row.amount) as number, row.unit, first.unit) ?? 0
    const from = sources.filter(({ item, each }) => {
      const held = left.get(item.id) ?? 0
      if (wanted <= 1e-6 || held <= 1e-6) return false
      const part = Math.min(held, wanted / each)
      left.set(item.id, held - part)
      wanted -= part * each
      return true
    })
    drawn.set(row.key, {
      from: from.length ? from.map(({ item }) => item) : [first],
      onHand: sources.reduce((sum, { item, each }) => sum + item.onHand * each, 0),
      short: wanted > 1e-6,
    })
  }
  return drawn
}

/** The items the ticked rows together take more of than there is. */
export function shortItems(rows: StockPickRow[], stock: StockChoice[]): Set<number> {
  const drawn = drawnFrom(rows, stock)
  return new Set(
    rows
      .filter((row) => drawn.get(row.key)?.short)
      .flatMap((row) => sourcesOf(row, stock).map(({ item }) => item.id))
  )
}

/** What was taken for a line, and from what: "4.8 kg from Pale Malt". */
export function takenText(line: BatchStockLine): string {
  const taken = line.taken
  if (!taken) return ''
  const amount = `${shownQuantity(taken.quantity)} ${taken.unit ?? ''}`.trim()
  if (line.status === 'imported') return tx('{0}, taken by the Brewfather import', [amount])
  const difference = takenDifference(line)
  if (difference) {
    const wanted = `${shownQuantity(taken.wanted ?? 0)} ${taken.unit ?? ''}`.trim()
    return difference > 0
      ? tx('{0} of {1} taken', [shownQuantity(taken.quantity), wanted])
      : tx('{0} taken, the batch needs {1} now', [amount, wanted])
  }
  return taken.stock_item_name ? tx('{0} from {1}', [amount, taken.stock_item_name]) : tx('{0}, not from a stock item', [amount])
}
