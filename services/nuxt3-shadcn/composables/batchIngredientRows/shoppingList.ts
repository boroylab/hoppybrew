/**
 * The planning rows' shopping-list buttons: mark and unmark, the malt's
 * on-order box, and taking a row off the list. Moved out of
 * `useBatchIngredientRows.ts` (#66).
 */
import type { Ref } from 'vue'
import {
  currentRow,
  failureReason,
  type FermentablePlanningRow,
  type IngredientRowsContext,
  type OrderableRow,
} from './types'
import { planningReason, sureToChange, sureToRemove } from './orderedLines'
import { shareOrders } from './sharedOrders'
import { numberOf } from '@/lib/numberBox'
import { decimalMark } from '@/lib/numbers'
import { tx } from '@/lib/translate'

export function shoppingListButtons(
  { batch, inventoryLedger, amounts, fermentablesData, hopsData, miscsData }: IngredientRowsContext,
  readShoppingListAgain: () => Promise<void>
) {
  /**
   * Take a row off the shopping list: delete its wanted item, then clear the
   * row -- only once the delete has worked (#667). It used to clear the row
   * whatever happened, so a refused or failed delete left the card saying
   * "not on order" over a shopping list that still had the row. A failure
   * keeps the row on order and the toast says why. A hop or misc row also
   * forgets its product, as it always did.
   *
   * The line is read first: ordered already, or another batch's, it goes only
   * when the brewer says so (#343). It is the newest line of that name: the
   * list is read again for the older ones, which are still to come.
   */
  async function takeOffShoppingList<Row extends OrderableRow>(
    list: Ref<Row[]>,
    idx: number,
    forgetProduct: boolean
  ) {
    const row = list.value[idx]
    if (!row) return
    if (row.wantedItemId) {
      try {
        const line = await inventoryLedger.fetchWantedItem(row.wantedItemId)
        if (!(await sureToRemove(line, row.name, batch.value))) return
        await inventoryLedger.deleteWantedItem(row.wantedItemId)
      } catch (error) {
        amounts.toast.error(
          tx('{0} was not removed from the shopping list{1}', [row.name, failureReason(error)])
        )
        return
      }
    }
    const now = currentRow(list.value, row)
    if (!now) return
    // The rows of the same name had their share of the same order.
    const { incoming, wantedItemId } = now
    const shares = (r: Row) =>
      (incoming != null && r.incoming === incoming) || (wantedItemId != null && r.wantedItemId === wantedItemId)
    for (const each of list.value.filter((r) => r === now || shares(r))) {
      each.onOrder = false
      each.orderAmount = 0
      each.orderNote = undefined
      each.wantedItemId = undefined
      each.incoming = undefined
      if (forgetProduct) each.supplierProductId = undefined
    }
    if (incoming && (incoming.others > 0 || incoming.note)) await readShoppingListAgain()
  }

  /** The malt row's cart button: off the shopping list, once that worked (#667). */
  const removeFromShoppingList = (idx: number) =>
    takeOffShoppingList(fermentablesData, idx, false)

  /** The malt row as it is once a request answers; see `currentRow`. */
  const currentFermentable = (row: FermentablePlanningRow) =>
    currentRow(fermentablesData.value, row)

  /**
   * Quick mark as ordered (no dialog) -- for items already ordered externally.
   *
   * The row is marked only once the shopping list has taken it (#664): it was
   * marked whether or not the request worked, so a refusal left the card
   * claiming an order that was nowhere on the shopping list.
   */
  const quickMarkOrdered = async (idx: number) => {
    const ferm = fermentablesData.value[idx]
    if (!ferm) return
    const amount = Math.max(ferm.amount - ferm.stockAmount, ferm.amount)
    let created: { id?: number } | null | undefined
    try {
      created = await inventoryLedger.addToShoppingList({
        product_id: ferm.supplierProductId,
        custom_name: ferm.name,
        category: 'fermentable',
        quantity: amount,
        unit: 'kg',
        reason: planningReason(batch.value),
        priority: 'high',
      })
    } catch (error) {
      amounts.toast.error(
        tx('{0} was not added to the shopping list{1}', [ferm.name, failureReason(error)])
      )
      return
    }
    const now = currentFermentable(ferm)
    if (!now) return
    now.incoming = undefined
    now.wantedItemId = created?.id
    now.onOrder = true
    now.orderAmount = amount
    now.savedOrderAmount = amount
    now.orderOtherAmount = 0
  }

  /**
   * The malt card's "on order" box was left with a new amount (#628, item 4).
   *
   * The box changed the page only. Its figure is the sum of every open
   * shopping-list row for the malt; the change goes on the newest of them
   * (the one the card's other actions use), so the others keep what they
   * hold. A total that is not more than those others hold cannot be made
   * that way, and is for the Shopping List page. A line that is ordered already,
   * or another batch's, is changed only when the brewer says so (#343). A refusal, or a viewer,
   * puts the saved amount back.
   */
  async function commitFermentableOrderAmount(idx: number, event: Event) {
    const row = fermentablesData.value[idx]
    if (!row) return
    const saved = row.savedOrderAmount ?? row.orderAmount
    const putBack = () => {
      const now = fermentablesData.value.find((r) => r.batch_item_id === row.batch_item_id)
      if (now) now.orderAmount = saved
    }
    const typed = numberOf((event.target as HTMLInputElement | null)?.value ?? '')
    if (typed === null || typed < 0 || !amounts.canEdit()) {
      putBack()
      return
    }
    const total = Math.round(typed * 1000) / 1000
    if (total === saved) {
      row.orderAmount = saved
      return
    }
    const others = row.orderOtherAmount ?? 0
    if (row.wantedItemId == null || total <= others) {
      putBack()
      amounts.toast.error(
        row.wantedItemId == null
          ? tx('{0} is not on the shopping list yet, so the amount on order could not be saved.', [row.name])
          : tx('{0} kg of {1} is on other shopping-list rows. Change those on the Shopping List.', [others, row.name])
      )
      return
    }
    row.orderAmount = total
    const quantity = Math.round((total - others) * 1000) / 1000
    try {
      const line = await inventoryLedger.fetchWantedItem(row.wantedItemId)
      if (!(await sureToChange(line, row.name, `${decimalMark(quantity)} kg`, batch.value))) {
        putBack()
        return
      }
      await inventoryLedger.updateWantedItem(row.wantedItemId, {
        quantity,
        // The box is in kg; the row may have been written in grams or packs.
        ...(row.incoming && row.incoming.unit !== 'kg' && { unit: 'kg' }),
      })
    } catch (error) {
      putBack()
      amounts.toast.error(tx('The amount on order was not saved{0}', [failureReason(error)]))
      return
    }
    const now = fermentablesData.value.find((r) => r.batch_item_id === row.batch_item_id)
    if (!now) return
    now.savedOrderAmount = total
    if (now.incoming) {
      Object.assign(now.incoming, { total: now.incoming.total + total - saved, unit: 'kg' })
      shareOrders(fermentablesData.value)
    }
  }

  /** The orange badge's unmark: kept on order, and said why, if the removal fails (#664). */
  const quickUnmarkOrdered = (idx: number) => takeOffShoppingList(fermentablesData, idx, false)

  /** The hop row's cart button: off the shopping list, once that worked (#667). */
  const removeHopFromShoppingList = (idx: number) =>
    takeOffShoppingList(hopsData, idx, true)

  /** The misc row's cart button: off the shopping list, once that worked (#667). */
  const removeMiscFromShoppingList = (idx: number) =>
    takeOffShoppingList(miscsData, idx, true)

  return {
    quickMarkOrdered,
    quickUnmarkOrdered,
    commitFermentableOrderAmount,
    removeFromShoppingList,
    removeHopFromShoppingList,
    removeMiscFromShoppingList,
  }
}
