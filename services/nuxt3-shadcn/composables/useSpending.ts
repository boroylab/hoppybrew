/**
 * What the hobby has cost: `GET /inventory/spending` (#688).
 *
 * The backend adds up every ordered, shipped or received shopping-list row --
 * imported invoices and orders placed from the shopping list alike -- in EUR,
 * with VAT (`gross`) and without (`ex_vat`). See `modules/spending_service.py`.
 * How it develops is worked out in `lib/spendingTrends.ts` (#202).
 */
import { requestApiJson } from '@/composables/useApi'
import { localIsoDate } from '@/composables/useDashboardSummary'

export interface SpendingFigures {
  gross: number
  ex_vat: number
  vat: number
  orders: number
  lines: number
}

export interface SpendingEntry extends SpendingFigures {
  key: string
  label: string
}

export interface SupplierSpending extends SpendingEntry {
  supplier_id: number | null
  country: string | null
}

/** The same money, split three ways: of everything, or of one year. */
export interface SpendingSplit {
  by_supplier: SupplierSpending[]
  by_country: SpendingEntry[]
  by_group: SpendingEntry[]
}

export type SpendingYear = SpendingEntry & SpendingSplit

export interface BrewedLitres {
  litres: number
  batches: number
}

/** What one order charged for a thing: one `per` of it. */
export interface BoughtPrice {
  ordered_at: string
  order_reference: string | null
  supplier_id: number | null
  gross: number
  ex_vat: number
}

/** A thing that was on two orders or more, oldest order first. */
export interface BoughtAgain {
  key: string
  name: string
  category: string
  product_id: number | null
  supplier: string | null
  /** What a price is for: 1 kg, 100 g, 1 pcs, 1 m. */
  per: { quantity: number; unit: string }
  orders: BoughtPrice[]
}

export interface SpendingSummary extends SpendingSplit {
  currency: 'EUR'
  all_time: SpendingFigures
  /** Ordered or shipped, not received yet. */
  pending: SpendingFigures
  /** Ordered rows with no cost at all: the totals miss them. */
  uncosted_lines: number
  first_ordered_at: string | null
  last_ordered_at: string | null
  by_year: SpendingYear[]
  by_category: SpendingEntry[]
  /** The litres of brewed batches, from the first order on. */
  brewed: {
    by_year: (BrewedLitres & { year: number })[]
    before_first_order: BrewedLitres
  }
  bought_again: BoughtAgain[]
}

export type SpendingBasis = 'gross' | 'ex_vat'

export const spendingAmount = (figures: Pick<SpendingFigures, SpendingBasis>, basis: SpendingBasis): number =>
  figures[basis]

/**
 * Each entry's share of the largest, 0-100, for a bar. A negative total (a
 * group of discounts and refunds) has no bar.
 */
export const barWidths = (entries: readonly SpendingFigures[], basis: SpendingBasis): number[] => {
  const largest = Math.max(0, ...entries.map((e) => spendingAmount(e, basis)))
  return entries.map((e) => {
    const amount = spendingAmount(e, basis)
    return largest > 0 && amount > 0 ? Math.round((amount / largest) * 1000) / 10 : 0
  })
}

export function useSpending() {
  const { buildUrl } = useApiConfig()

  /** The day and the zone say which brew days have been, as on the dashboard. */
  const fetchSpending = (today: string = localIsoDate()): Promise<SpendingSummary> => {
    const query = new URLSearchParams({ today, tz: Intl.DateTimeFormat().resolvedOptions().timeZone })
    return requestApiJson<SpendingSummary>(`${buildUrl('/api/inventory/spending')}?${query}`)
  }

  return { fetchSpending }
}
