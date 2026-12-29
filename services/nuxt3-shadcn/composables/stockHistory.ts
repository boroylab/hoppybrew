/**
 * The movements of the stock, as far back as the brewer asks (#441).
 *
 * `/inventory/transactions` answers with at most 500 and does not say that
 * there are more, so an older purchase could not be reached to be corrected.
 */
import { ref } from 'vue'
import type { StockTransaction, useInventoryLedger } from '@/composables/useInventoryLedger'

type FetchTransactions = ReturnType<typeof useInventoryLedger>['fetchTransactions']

/** What a list opens with, and what "Show older" adds. */
export const HISTORY_PAGE = 50
const MOST = 500 // the most the server returns at once

/** The newest `count` movements after the first `offset`, however many requests that takes. */
async function movements(
  fetchTransactions: FetchTransactions, item: number | undefined, offset: number, count: number
): Promise<StockTransaction[]> {
  const all: StockTransaction[] = []
  while (all.length < count) {
    const limit = Math.min(MOST, count - all.length)
    const start = offset + all.length
    const page = await fetchTransactions({
      ...(item !== undefined && { stock_item_id: item }), limit, ...(start > 0 && { offset: start }),
    })
    all.push(...page)
    if (page.length < limit) break
  }
  return all
}

/** Every movement of one item. */
export const allMovements = (fetchTransactions: FetchTransactions, item: number) =>
  movements(fetchTransactions, item, 0, Infinity)

export function useStockHistory(fetchTransactions: FetchTransactions) {
  const rows = ref<StockTransaction[]>([])
  /** There may be older ones: the last answer was a full one. */
  const more = ref(false)
  let shownItem: number | undefined

  /** The newest of `item` (of every item without one); the same item again keeps as many as were shown. */
  const load = async (item?: number) => {
    const count = item === shownItem ? Math.max(HISTORY_PAGE, rows.value.length) : HISTORY_PAGE
    const found = await movements(fetchTransactions, item, 0, count)
    shownItem = item
    rows.value = found
    more.value = found.length === count
  }

  const older = async () => {
    const found = await movements(fetchTransactions, shownItem, rows.value.length, HISTORY_PAGE)
    // One recorded meanwhile moves the rest down: no row twice.
    const known = new Set(rows.value.map((row) => row.id))
    rows.value = [...rows.value, ...found.filter((row) => !known.has(row.id))]
    more.value = found.length === HISTORY_PAGE
  }

  return { rows, more, load, older }
}
