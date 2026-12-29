/**
 * The Orders list (pages/inventory/orders/index.vue): shopping-list rows
 * grouped into orders, and the order page's address.
 *
 * An order is its supplier and its reference together (#701): two shops can
 * both print "1001" on an invoice, and grouping by the reference alone merged
 * them into one order. The order page's address names the supplier as well,
 * `/inventory/orders/{ref}?supplier={id}` (`none` for rows with no
 * supplier); an address with no supplier, from before, still opens the order
 * when only one supplier has that reference.
 *
 * A cancelled row is not money spent (#688's Spending page leaves it out
 * too): an order's status and totals are those of its other rows, and an
 * order whose rows are all cancelled is a cancelled order, listed apart and
 * left out of every total. An order whose items were all put back on the
 * shopping list is there, not here (#382).
 */
import type { WantedItem } from '~/composables/useInventoryLedger'
import { countedOrderRows, orderStatusOf, type OrderStatus } from '~/composables/orderDetail'
import { orderCostTotals, originalsText, vatLabel, type OrderCostRow } from '~/composables/orderTotals'

/**
 * The characters an order reference cannot have (#699), as the API's
 * `UNSAFE_ORDER_REFERENCE`: the order's page and its attachments are at
 * addresses with the reference in the path.
 */
export const UNSAFE_ORDER_REFERENCE = /[/\\?#%]/g

/** `reference` with each of `/ \ ? # %` as '-', as the API stores it. */
export const safeOrderReference = (reference: string): string =>
  reference.replace(UNSAFE_ORDER_REFERENCE, '-')

/** The `supplier` query value of an order page's address; a deleted supplier is known by its name (#344). */
export type OrderSupplierKey = number | 'none' | `gone:${string}`

export const orderSupplierKey = (
  supplier: OrderSupplierKey | null | undefined,
  goneName?: string | null,
): OrderSupplierKey => supplier ?? (goneName ? `gone:${goneName}` : 'none')

/** The supplier's key of a shopping-list row. */
export const rowSupplierKey = (
  row: Pick<WantedItem, 'ordered_from_supplier_id' | 'gone_supplier_name'>,
): OrderSupplierKey => orderSupplierKey(row.ordered_from_supplier_id, row.gone_supplier_name)

/** The order page of the order with this reference from this supplier. */
export const orderPath = (reference: string, supplier: OrderSupplierKey | null | undefined): string =>
  `/inventory/orders/${encodeURIComponent(reference)}?supplier=${encodeURIComponent(orderSupplierKey(supplier))}`

/**
 * The supplier an order page's `supplier` query names: a supplier id, a
 * deleted one, `'none'`, or `undefined` when the address has none (a link from before
 * #701) or it is not one of these.
 */
export const parseOrderSupplierQuery = (value: unknown): OrderSupplierKey | undefined => {
  const raw = Array.isArray(value) ? value[0] : value
  if (raw === 'none') return 'none'
  if (typeof raw === 'string' && raw.startsWith('gone:')) return raw as OrderSupplierKey
  if (typeof raw !== 'string' || !/^\d+$/.test(raw)) return undefined
  return Number(raw)
}

/** Does this row belong to the order of `reference` from `supplier`? */
export const inOrder = (item: WantedItem, reference: string, supplier: OrderSupplierKey): boolean =>
  item.order_reference === reference && rowSupplierKey(item) === supplier

export interface VirtualOrder {
  /** Unique per (supplier, reference), for `:key`. */
  key: string
  ref: string
  supplier_id?: number
  supplier_name?: string
  /** The rows that count (`countedOrderRows`). */
  items: WantedItem[]
  status: Exclude<OrderStatus, 'wanted'>
  /** Some row says what it cost, 0 included (#385). */
  priced: boolean
  /** EUR without VAT, and with each row's own VAT rate (#688). */
  total_cost: number
  total_gross: number
  /** "12.700 HUF" when the shop charged in another currency; else ''. */
  original_total: string
  ordered_at?: string
  tracking_number?: string
  expected_delivery?: string
  /** The page of this order. */
  path: string
}

/** The rows with an order reference, as orders, newest first. */
export function groupOrders(rows: readonly WantedItem[]): VirtualOrder[] {
  const groups = new Map<string, WantedItem[]>()
  for (const item of rows) {
    if (!item.order_reference) continue
    const key = `${rowSupplierKey(item)}\u0000${item.order_reference}`
    if (!groups.has(key)) groups.set(key, [])
    groups.get(key)!.push(item)
  }

  return [...groups.entries()]
    .flatMap(([key, all]): VirtualOrder[] => {
      const items = countedOrderRows(all)
      const status = orderStatusOf(all)
      if (status === 'wanted') return []
      const totals = orderCostTotals(items as OrderCostRow[])
      const ref = all[0].order_reference as string
      const supplierId = all[0].ordered_from_supplier_id
      return [{
        key,
        ref,
        supplier_id: supplierId,
        supplier_name: all.find(i => i.supplier_name)?.supplier_name,
        items,
        status,
        priced: totals.priced,
        total_cost: totals.exVat,
        total_gross: totals.gross,
        original_total: originalsText(totals),
        ordered_at: items.map(i => i.ordered_at).filter(Boolean).sort()[0],
        tracking_number: items.find(i => i.tracking_number)?.tracking_number,
        expected_delivery: items.find(i => i.expected_delivery)?.expected_delivery,
        path: orderPath(ref, rowSupplierKey(all[0])),
      }]
    })
    .sort((a, b) => (b.ordered_at ?? '').localeCompare(a.ordered_at ?? ''))
}

/**
 * The Pending, Received and Total cards: each row at its own VAT rate
 * (#688; a row from before is 20 %). A cancelled order is in none of them.
 *
 * What arrived of an order is received and the rest is pending, as on Spending:
 * €60 of a €100 order that came is not still to come. Such an order counts in both.
 */
export function orderListTotals(orders: readonly VirtualOrder[]) {
  const counted = orders.filter(o => o.status !== 'cancelled')
  const all = counted.flatMap(o => o.items)
  const isReceived = (item: WantedItem) => item.status === 'received'
  const pending = orderCostTotals(all.filter(i => !isReceived(i)) as OrderCostRow[])
  const received = orderCostTotals(all.filter(isReceived) as OrderCostRow[])
  const total = orderCostTotals(all as OrderCostRow[])
  return {
    pendingCount: counted.filter(o => !o.items.every(isReceived)).length,
    receivedCount: counted.filter(o => o.items.some(isReceived)).length,
    totalCount: counted.length,
    pendingPriced: pending.priced,
    pendingExVat: pending.exVat,
    pendingIncVat: pending.gross,
    pendingVatLabel: vatLabel(pending.rates),
    receivedPriced: received.priced,
    receivedExVat: received.exVat,
    receivedIncVat: received.gross,
    receivedVatLabel: vatLabel(received.rates),
    totalPriced: total.priced,
    totalExVat: total.exVat,
    totalIncVat: total.gross,
    totalVatLabel: vatLabel(total.rates),
  }
}
