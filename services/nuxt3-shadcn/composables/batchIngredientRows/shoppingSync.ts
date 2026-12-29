/**
 * What the shopping list already holds for each planning row, matched by
 * name, read once per hydration. Moved out of `useBatchIngredientRows.ts`
 * (#66).
 */
import type { Ref } from 'vue'
import type { WantedItem } from '@/composables/inventoryLedger/types'
import { shownQuantity } from '@/composables/batchStockList'
import { amountIn } from '@/composables/receiveRest'
import { otherBatchOf } from './orderedLines'
import { shareOrders } from './sharedOrders'
import type { IncomingOrder, IngredientRowsBatch, IngredientRowsContext, PlanningRow } from './types'

/** Still to come: not received, and not called off. */
const isOpen = (item: WantedItem) => item.status !== 'received' && item.status !== 'cancelled'

/**
 * The open shopping-list rows of one ingredient as one order, in `unit`. Two
 * packs of 100 g are 200 g. A pack nobody knows the size of is not counted as
 * grams: it is named beside what is.
 */
function incomingOrder(items: WantedItem[], unit: string): IncomingOrder {
  const counted = items.map((item) => ({
    item,
    amount: amountIn(item.linked_product, Number(item.quantity) || 0, item.unit, unit),
  }))
  const total = counted.reduce((sum, { amount }) => sum + (amount ?? 0), 0)
  // The newest: the one a new amount goes on, and the one taken off the list.
  const latest = counted.filter(({ amount }) => amount != null).at(-1) ?? counted.at(-1)!
  const unknown = counted.filter(({ amount }) => amount == null)
  return {
    id: latest.item.id,
    productId: latest.item.product_id,
    unit: latest.item.unit,
    total,
    others: total - (latest.amount ?? 0),
    note: unknown.map(({ item }) => `${item.quantity} ${item.unit || 'pkg'}`).join(' + ') || undefined,
  }
}

/**
 * What of `items` was put on the list for other batches, one entry for each.
 * It counted for whoever looked: 100 g ordered for Alfa were "Incoming" on
 * Beta's page too, and nobody ordered Beta's hops (#381).
 */
function heldForOthers(items: WantedItem[], batch: IngredientRowsBatch | null | undefined) {
  const amounts = new Map<string, string[]>()
  for (const item of items) {
    const name = otherBatchOf(item, batch)
    if (name == null) continue
    const amount = `${shownQuantity(Number(item.quantity) || 0)} ${item.unit || 'pkg'}`
    amounts.set(name, [...(amounts.get(name) ?? []), amount])
  }
  return [...amounts].map(([name, each]) => ({ name, amount: each.join(' + ') }))
}

export function shoppingListSync(
  { batch, inventoryLedger, fermentablesData, hopsData, miscsData }: IngredientRowsContext,
  shoppingListSynced: Ref<boolean>
) {
  function markOnOrder(rows: PlanningRow[], category: string, open: WantedItem[]) {
    /** By name and unit: 50 g and 1 pc of the same are not added up. */
    const orders = new Map<string, IncomingOrder>()
    for (const row of rows) {
      const named = open.filter((item) => item.category === category && item.custom_name === row.name)
      const others = heldForOthers(named, batch.value)
      row.forOthers = others.length ? others : undefined
      // Its own, and the lines that do not say whose they are.
      const items = named.filter((item) => otherBatchOf(item, batch.value) == null)
      if (items.length === 0) continue
      // Rows of one name share one order (#268 for the stock).
      const key = `${row.name}\u0000${row.stockUnit}`
      const order = orders.get(key) ?? incomingOrder(items, row.stockUnit)
      orders.set(key, order)
      row.incoming = order
      row.supplierProductId = order.productId
    }
    shareOrders(rows)
  }

  // Sync shopping list items with the rows on load
  async function syncShoppingListWithFermentables() {
    if (shoppingListSynced.value) return

    try {
      const open = (await inventoryLedger.fetchWantedItems({})).filter(isOpen)
      markOnOrder(fermentablesData.value, 'fermentable', open)
      markOnOrder(hopsData.value, 'hop', open)
      markOnOrder(miscsData.value, 'misc', open)
      shoppingListSynced.value = true
    } catch (error) {
      console.error('Failed to sync shopping list:', error)
    }
  }

  return { syncShoppingListWithFermentables }
}
