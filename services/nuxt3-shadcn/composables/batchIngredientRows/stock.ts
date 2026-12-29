/**
 * What is on hand for the planning rows, as the server answers it
 * (`GET /batches/{id}/stock`).
 *
 * The server finds each ingredient's stock item: by the batch's own link, the
 * recipe's, then the name. The cards used to look it up themselves in a list
 * of all stock, by another rule than the one a brew is taken from stock by.
 */
import { watch, type Ref } from 'vue'
import type { BatchStockKind, BatchStockLine } from '@/composables/inventoryLedger/types'
import { formatStockQuantity } from '@/composables/inventoryManage'
import { convertUnits } from '@/composables/supplierCost'
import { shownAmount } from '@/lib/amountText'
import { takenDifference, takenText } from '@/composables/batchStockList'
import type { PlanningRow } from './types'

/** A sum of amounts without binary leftovers: 100 - 60.3 is 39.7. */
const plain = (value: number) => Math.round(value * 1e6) / 1e6

/** The same unit needs no table: it can also be one nobody has written down. */
const inUnit = (quantity: number, from: string, to: string) =>
  from === to ? quantity : convertUnits(quantity, from, to)

/** What was recorded for a row by hand, in its own unit (#408). */
function byHandOf(line: BatchStockLine | undefined, row: PlanningRow): number {
  const { quantity, unit } = line?.by_hand ?? {}
  return quantity && unit ? inUnit(quantity, unit, row.stockUnit) ?? 0 : 0
}

/** What was taken for a row, in its own unit; its amount when nobody says. */
function takenOf(line: BatchStockLine | undefined, row: PlanningRow, amount: number): number {
  const taken = line?.taken
  if (!taken) return amount
  return inUnit(taken.quantity, taken.unit ?? row.stockUnit, row.stockUnit) ?? amount
}

/** "5 of 10 kg taken" when the row asks for another amount than was taken (#379). */
function takenNote(line: BatchStockLine | undefined, row: PlanningRow, own: number, needed: number) {
  if (!line?.taken) return undefined
  const now = { ...line, taken: { quantity: own, unit: row.stockUnit, wanted: needed } }
  return Math.abs(takenDifference(now)) > 0.001 ? takenText(now) : undefined
}

export function stockLookup(stockLines: Ref<BatchStockLine[]>) {
  /**
   * Write the on-hand figure of a card's rows. What this batch has already
   * taken counts as on hand for its own row: the malt in the mash is not
   * "missing".
   *
   * Rows of one stock item share it, in the order of the card (#268): with
   * 100 g on the shelf, two additions of 60 g have 100 g and 40 g, so the
   * second is 20 g short. Each was compared with the whole bag.
   */
  function applyStock(kind: BatchStockKind, rows: PlanningRow[]) {
    /** What the rows so far leave of a stock item, in the unit of the last one. */
    const left = new Map<number, { quantity: number; unit: string }>()
    for (const row of rows) {
      const line = stockLines.value.find(
        (l) => l.inventory_item_type === kind && l.inventory_item_id === row.batch_item_id
      )
      row.taken = (line != null && line.status !== 'open') || undefined
      // The row shows a rounded amount: 5.63 kg where the batch needs 5.625.
      const shown = (value: number) => shownAmount(kind === 'hop' ? 'hops' : 'fermentables', value)
      const amount = Number(row.amount) || 0
      const needed = shown(row.originalAmount) === amount ? row.originalAmount : amount
      const own = (row.taken ? takenOf(line, row, needed) : 0) + byHandOf(line, row)
      row.takenNote = takenNote(line, row, own, needed)

      const item = line?.stock_item?.id
      const rest = item == null ? undefined : left.get(item)
      // Millilitres of a malt are not kilograms of it: neither missing nor there.
      const elsewhere = line?.on_hand_unit ? line.on_hand : 0
      row.stockNote = elsewhere > 0 ? formatStockQuantity(elsewhere, line!.on_hand_unit!) : undefined
      row.suggestions = line?.suggestions?.length ? line.suggestions : undefined
      row.neededBy = line?.needed_by?.length
        ? line.needed_by.map((other) => ({
            name: other.batch_number ? `${other.batch_name} (#${other.batch_number})` : other.batch_name,
            amount: formatStockQuantity(other.quantity, other.unit),
          }))
        : undefined
      row.chosenStock = line?.matched_by === 'chosen' ? line.stock_item?.name : undefined
      const held = (rest && inUnit(rest.quantity, rest.unit, row.stockUnit))
        ?? (line?.on_hand_unit ? 0 : line?.on_hand) ?? 0
      if (item != null) {
        left.set(item, { quantity: Math.max(0, held - Math.max(0, needed - own)), unit: row.stockUnit })
      }

      const onHand = plain(held + own)
      row.stockAmount = kind === 'hop' || shown(onHand) === amount ? shown(onHand) : onHand
    }
  }

  /** Share it again when an amount changes: another row may now go short. */
  function followAmounts(kind: BatchStockKind, rows: Ref<PlanningRow[]>) {
    watch(
      () => rows.value.map((row) => row.amount),
      () => applyStock(kind, rows.value)
    )
  }

  return { applyStock, followAmounts }
}
