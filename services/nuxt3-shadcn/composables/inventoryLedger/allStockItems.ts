/**
 * Every stock item the filters let through, however many there are.
 *
 * `/inventory/items` answers with 100 unless asked and at most 500, and does
 * not say that there are more: Manage Inventory stopped at 100 and the yeast,
 * last by category, went first (#273). So it is asked page by page.
 */
import type { StockItem } from './types'

const PAGE_SIZE = 500 // the most `/inventory/items` returns at once

interface StockItemFilters {
  category?: string
  search?: string
  low_stock_only?: boolean
  active_only?: boolean
}

export async function allStockItems(
  fetchStockItems: (
    params: StockItemFilters & { limit: number; offset: number }
  ) => Promise<StockItem[]>,
  filters: StockItemFilters = {}
): Promise<StockItem[]> {
  const all: StockItem[] = []
  for (let offset = 0; ; offset += PAGE_SIZE) {
    const page = await fetchStockItems({ ...filters, limit: PAGE_SIZE, offset })
    if (!Array.isArray(page)) break
    all.push(...page)
    if (page.length < PAGE_SIZE) break
  }
  return all
}
