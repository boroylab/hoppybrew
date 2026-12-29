/**
 * One order for several planning rows of the same name.
 *
 * With 100 g of a hop on order, two additions of 60 g were both "Incoming":
 * each was compared with the whole order. They share it in the order of the
 * card, as they share the stock (#268): the first has 100 g coming, the second
 * the 40 g it leaves, and is 20 g short.
 */
import { watch, type Ref } from 'vue'
import type { IncomingOrder, PlanningRow } from './types'

/** A sum of amounts without binary leftovers, and an ounce as 28.35 g. */
const plain = (value: number, unit: string) => {
  const places = unit === 'g' ? 100 : 1e6
  return Math.round(value * places) / places
}

/** Write what is on order for each row that an order was found for. */
export function shareOrders(rows: PlanningRow[]) {
  /** What the rows so far leave of an order. */
  const left = new Map<IncomingOrder, number>()
  for (const row of rows) {
    const order = row.incoming
    if (!order) continue
    const first = !left.has(order)
    const held = left.get(order) ?? order.total
    left.set(order, Math.max(0, held - Math.max(0, (Number(row.amount) || 0) - row.stockAmount)))

    row.onOrder = first || held > 0 || order.note != null
    row.orderAmount = plain(held, row.stockUnit)
    row.orderNote = order.note
    row.wantedItemId = row.onOrder ? order.id : undefined
    row.savedOrderAmount = row.orderAmount
    // Less what the rows before this one use: that is not in its box.
    row.orderOtherAmount = plain(order.others - (order.total - held), row.stockUnit)
  }
}

/** Share it again when an amount or the stock changes: another row may now go short. */
export const followShares = (rows: Ref<PlanningRow[]>) =>
  watch(
    () => rows.value.map((row) => `${row.amount}/${row.stockAmount}`).join(),
    () => shareOrders(rows.value)
  )
