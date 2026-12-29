/**
 * The shopping list's plain rules (#66), split out of
 * pages/inventory/shopping-list/index.vue: searching and grouping the list,
 * what a line costs, the stat-card totals and the forms the dialogs open with.
 */
import { describe, expect, it } from 'vitest'

import type { WantedItem } from '@/composables/useInventoryLedger'
import {
  bulkOrderBody,
  bulkOrderFormFor,
  emptyNewWantedItem,
  filterWantedItems,
  formatShoppingListCurrency,
  groupWantedItems,
  newWantedItemBody,
  orderFormFor,
  productIdMap,
  productImageMap,
  receiveCostFor,
  receiveFormFor,
  shipFormFor,
  shoppingListStats,
  shoppingListVatLines,
  startsWantedOrder,
  wantedItemCost,
  wantedItemLineCost,
  wantedItemName,
  wantedOrderGroupInfo,
} from '@/composables/shoppingList'

const item = (over: Partial<WantedItem>): WantedItem => ({
  id: 1,
  quantity: 1,
  priority: 'normal',
  status: 'wanted',
  created_at: '',
  updated_at: '',
  ...over,
})

const PRODUCTS = [
  { id: 1, price: 6.5, price_per_unit: 0.065, image_url: '/cascade.png' },
  { id: 2, price: 2.4 },
  { id: 3, price: 9.9, price_per_unit: null as number | null },
  { id: 4, price: null as number | null, image_url: '' },
]
const byId = productIdMap(PRODUCTS)

describe('formatShoppingListCurrency', () => {
  it('writes euros and a dash for a price nobody knows, and free is a price (#385)', () => {
    expect(formatShoppingListCurrency(12.6)).toBe('€12.60')
    expect(formatShoppingListCurrency(1234.5)).toBe('€1,234.50')
    expect(formatShoppingListCurrency(0)).toBe('€0.00')
    expect(formatShoppingListCurrency(null)).toBe('–')
    expect(formatShoppingListCurrency(undefined)).toBe('–')
    expect(formatShoppingListCurrency(NaN)).toBe('–')
  })
})

describe('wantedItemName and filterWantedItems', () => {
  it('names an item by its own name, then the product, then the stock item', () => {
    expect(wantedItemName(item({ custom_name: 'Star San', product_name: 'P' }))).toBe('Star San')
    expect(wantedItemName(item({ product_name: 'Citra 100g', stock_item_name: 'Citra' }))).toBe('Citra 100g')
    expect(wantedItemName(item({ stock_item_name: 'Citra' }))).toBe('Citra')
    expect(wantedItemName(item({}))).toBe('Unknown Item')
  })

  it('searches the names and the category, in any case, and copies the list', () => {
    const list = [
      item({ id: 1, custom_name: 'Cascade' }),
      item({ id: 2, product_name: 'Pilsner Malt', category: 'fermentable' }),
      item({ id: 3, stock_item_name: 'US-05', category: 'yeast' }),
    ]
    expect(filterWantedItems(list, 'CAS').map((i) => i.id)).toEqual([1])
    expect(filterWantedItems(list, 'malt').map((i) => i.id)).toEqual([2])
    expect(filterWantedItems(list, 'yea').map((i) => i.id)).toEqual([3])
    const all = filterWantedItems(list, '')
    expect(all).toEqual(list)
    expect(all).not.toBe(list)
  })
})

describe('groupWantedItems', () => {
  const list = [
    item({ id: 1, status: 'ordered', order_reference: 'B', category: 'hop', supplier_name: 'S1' }),
    item({ id: 2, status: 'wanted', category: 'hop' }),
    item({ id: 3, status: 'received' }),
    item({ id: 4, status: 'ordered', order_reference: 'A', supplier_name: 'S2' }),
    item({ id: 5, status: 'ordered' }),
    item({ id: 6, status: 'ordered', order_reference: 'B' }),
  ]
  const ids = (g: Record<string, WantedItem[]>) => Object.fromEntries(Object.entries(g).map(([k, v]) => [k, v.map((i) => i.id)]))

  it('by status: in workflow order, orders together by reference, loose items last', () => {
    const groups = groupWantedItems(list, 'status')
    expect(Object.keys(groups)).toEqual(['Wanted', 'Ordered', 'Received'])
    expect(ids(groups).Ordered).toEqual([4, 1, 6, 5])
  })

  it('by category and supplier, with a name for the items that have none', () => {
    expect(Object.keys(groupWantedItems(list, 'category'))).toEqual(['hop', 'Uncategorized'])
    expect(Object.keys(groupWantedItems(list, 'supplier'))).toEqual(['S1', 'No Supplier', 'S2'])
  })

  it('no grouping keeps the list as it is', () => {
    const groups = groupWantedItems(list, 'none')
    expect(Object.keys(groups)).toEqual(['All Items'])
    expect(groups['All Items']).toBe(list)
  })
})

describe('order header rows', () => {
  const group = [
    item({ id: 1, status: 'ordered', order_reference: 'A', order_cost: 12.6, supplier_name: 'Hopfen', ordered_from_supplier_id: 2 }),
    item({ id: 2, status: 'ordered', order_reference: 'A', order_cost: '3.2' as any, ordered_from_supplier_id: 2 }),
    item({ id: 3, order_reference: 'B' }),
    item({ id: 4 }),
  ]

  it('adds up one order within the group', () => {
    // Rows with no rate of their own were ordered before 2.1.1: the old 20 %.
    const a = wantedOrderGroupInfo(group, 'A')
    expect(a).toMatchObject({ total: 15.8, count: 2, supplier_name: 'Hopfen', supplier_id: 2 })
    expect(a.gross).toBeCloseTo(18.96)
    // One that was put back on the list is not ordered any more (#382).
    expect(wantedOrderGroupInfo([...group, item({ order_reference: 'A', order_cost: 50 })], 'A').total).toBeCloseTo(15.8)
    expect(wantedOrderGroupInfo(group, 'B')).toEqual({ priced: false, total: 0, gross: 0, count: 1, supplier_name: undefined, supplier_id: undefined })
  })

  it('adds each row with VAT at its own rate (2.1.1)', () => {
    const rows = [
      item({ id: 5, status: 'ordered', order_reference: 'C', order_cost: 10, vat_rate: '0.2100' }),
      item({ id: 6, status: 'ordered', order_reference: 'C', order_cost: 10, vat_rate: '0.0000' }),
    ]
    const info = wantedOrderGroupInfo(rows, 'C')
    expect(info.total).toBe(20)
    expect(info.gross).toBeCloseTo(22.1)
  })

  it('puts the header over the first item of each order only', () => {
    expect(group.map((_, idx) => startsWantedOrder(group, idx))).toEqual([true, false, true, false])
  })
})

describe('line costs and totals', () => {
  it('maps the products by id, and their pictures', () => {
    expect(productImageMap(PRODUCTS)).toEqual(new Map([[1, '/cascade.png']]))
    expect([...byId.keys()]).toEqual([1, 2, 3, 4])
  })

  // By the pack, as the backend's estimate (#589); wantedLineCost.spec.ts has
  // the full set. These products store no pack size.
  it('has no line cost for an amount by weight when the pack size is not known', () => {
    expect(wantedItemLineCost(item({ product_id: 1, quantity: 200, unit: 'g' }), byId)).toBeNull()
    expect(wantedItemLineCost(item({ product_id: 3, quantity: 100, unit: 'g' }), byId)).toBeNull()
    expect(wantedItemLineCost(item({ product_id: 2, quantity: 2, unit: 'kg' }), byId)).toBeNull()
  })

  it('counts packs and unit-less items as that many packs', () => {
    expect(wantedItemLineCost(item({ product_id: 2, quantity: 3, unit: 'pkg' }), byId)).toEqual({ total: 7.2, display: '€2.40 × 3 pkg' })
    expect(wantedItemLineCost(item({ product_id: 2, quantity: 3 }), byId)?.display).toBe('€2.40 × 3')
  })

  it('has no line cost without a product or a price', () => {
    expect(wantedItemLineCost(item({}), byId)).toBeNull()
    expect(wantedItemLineCost(item({ product_id: 4 }), byId)).toBeNull()
    expect(wantedItemLineCost(item({ product_id: 99 }), byId)).toBeNull()
  })

  it('counts the order cost first, then the item’s estimate, then the catalog (#384)', () => {
    expect(wantedItemCost(item({ product_id: 2, quantity: 2, unit: 'pkg', order_cost: 5, vat_rate: '0.0000' }), byId).gross).toBe(5)
    expect(wantedItemCost(item({ product_id: 2, quantity: 2, unit: 'pkg', order_cost: 0, estimated_cost: 9 }), byId).gross).toBe(0)
    expect(wantedItemCost(item({ product_id: 2, quantity: 2, unit: 'pkg', estimated_cost: 9 }), byId).gross).toBe(9)
    expect(wantedItemCost(item({ product_id: 2, quantity: 2, unit: 'pkg' }), byId).gross).toBe(4.8)
    expect(wantedItemCost(item({ product_id: 2, quantity: 2, unit: 'kg', estimated_cost: 9 }), byId).gross).toBe(9)
    expect(wantedItemCost(item({ estimated_cost: 9 }), byId).gross).toBe(9)
  })

  // 1.3 kg as 1 kg for 3.00 and 500 g for 2.00; by the first alone it was 4.50.
  it('shows the price of a set of packs, not of one of them (#384)', () => {
    const malt = new Map([[1, { id: 1, price: 3, package_size: '1', package_unit: 'kg', package_size_value: 1000 }]])
    const packs = item({ product_id: 1, quantity: 1.5, unit: 'kg', estimated_cost: '5.00' as never })
    expect(wantedItemLineCost(packs, malt)).toBeNull()
    expect(wantedItemCost(packs, malt).gross).toBe(5)
    expect(orderFormFor(packs).order_cost_gross).toBe('5.00')
    // An estimate that is the shop's price still says how it was worked out.
    expect(wantedItemLineCost({ ...packs, estimated_cost: '4.50' as never }, malt)?.total).toBe(4.5)
  })

  it('counts a price in another currency in euros, and shows what the shop asks (#198)', () => {
    const koruna = { id: 7, price: 849, currency: 'CZK', price_eur: 33.96 }
    const line = wantedItemLineCost(item({ product_id: 7, quantity: 2, unit: 'pkg' }), new Map([[7, koruna]]))
    expect(line?.total).toBe(67.92)
    expect(line?.display.replace(/\s/g, ' ')).toBe('CZK 849.00 × 2 pkg')
    // No rate for it: no total, rather than 849 euros.
    expect(wantedItemLineCost(item({ product_id: 7 }), new Map([[7, { ...koruna, price_eur: null }]]))).toBeNull()
    expect(wantedItemCost(item({}), byId).gross).toBe(0)
  })

  // #226: 24.60 with 23 % VAT in it counted as 30.26.
  it('takes the VAT out of a shop’s price and never adds it', () => {
    const shop = new Map([[8, { id: 8, price: 24.6 }]])
    const listed = item({ product_id: 8, quantity: 1, unit: 'pkg' })
    const cost = wantedItemCost(listed, shop, 0.23)
    expect(cost.gross).toBe(24.6)
    expect(cost.exVat).toBeCloseTo(20)
    expect(wantedItemCost(item({ estimated_cost: 24.6 }), byId, 0.23).exVat).toBeCloseTo(20)
    expect(wantedItemCost(listed, shop, null)).toEqual({ exVat: 24.6, gross: 24.6 })
    // Once ordered, the order's own figures count.
    const ordered = item({ status: 'ordered', order_cost: '20.00' as never, order_cost_gross: '24.60', vat_rate: '0.2300' })
    expect(wantedItemCost(ordered, shop, 0.1)).toEqual({ exVat: 20, gross: 24.6 })
  })

  const mixed = () => [
    item({ status: 'wanted', estimated_cost: 10 }),
    item({ status: 'ordered', order_cost: 20 }),
    item({ status: 'shipped', estimated_cost: 5 }),
    item({ status: 'received', order_cost: 100 }),
    item({ status: 'cancelled', estimated_cost: 100 }),
  ]

  it('totals what is still to pay for, and counts every item', () => {
    // An install at 20 %; the ordered rows have no rate of their own, so they
    // were ordered before 2.1.1, at the old 20 % too.
    const stats = shoppingListStats(mixed(), byId, 0.2)
    expect(stats).toMatchObject({ total: 5, wanted: 1, ordered: 1, shipped: 1, wantedIncVat: 10, orderedIncVat: 29, totalIncVat: 39 })
    // The estimates are shop prices, with VAT in them (#226); the order's cost is without.
    expect(stats.wantedExVat).toBeCloseTo(10 / 1.2)
    expect(stats.orderedExVat).toBeCloseTo(20 + 5 / 1.2)
    expect(stats.vatAmount).toBeCloseTo(39 / 6)
    expect(stats.wantedVatLabel).toBe('VAT 20%')
    expect(stats.totalVatLabel).toBe('VAT 20%')
  })

  it('uses the install’s rate for what is wanted, and names no rate without one (2.1.1)', () => {
    const at21 = shoppingListStats(mixed(), byId, 0.21)
    expect(at21.wantedIncVat).toBe(10)
    expect(at21.wantedExVat).toBeCloseTo(10 / 1.21)
    expect(at21.wantedVatLabel).toBe('VAT 21%')
    expect(at21.totalVatLabel).toBe('VAT 20%–21%')

    const none = shoppingListStats([item({ status: 'wanted', estimated_cost: 10 })], byId, null)
    expect(none.wantedIncVat).toBe(10)
    expect(none.wantedVatLabel).toBeNull()
    expect(none.totalVatLabel).toBeNull()
    expect(none.vatAmount).toBe(0)
  })

  it('says how many items it has no price for', () => {
    const stats = shoppingListStats(
      [
        item({ status: 'wanted', estimated_cost: 10 }), item({ status: 'wanted', estimated_cost: null }),
        // Free is a price.
        item({ status: 'wanted', estimated_cost: 0 }), item({ status: 'ordered', order_cost: 0, estimated_cost: null }),
        item({ status: 'ordered', order_cost: null, estimated_cost: null }), item({ status: 'received', estimated_cost: null }),
      ],
      byId,
      null
    )
    expect([stats.wantedUnpriced, stats.orderedUnpriced]).toEqual([1, 1])
    const shown = (amount: number) => `€${amount.toFixed(2)}`
    expect(shoppingListVatLines(10, 10, null, shown, 2)).toEqual(['Without a price, not counted: 2'])
    expect(shoppingListVatLines(10, 12, 'VAT 20%', shown)).toEqual(['excl. VAT: €10.00', 'VAT 20%: €2.00'])
  })

  it('takes an ordered row’s own rate (2.1.1)', () => {
    const stats = shoppingListStats(
      [item({ status: 'ordered', order_cost: 10, vat_rate: '0.0700' }), item({ status: 'ordered', order_cost: 10, vat_rate: '0.0000' })],
      byId,
      0.21
    )
    expect(stats.orderedIncVat).toBeCloseTo(20.7)
    expect(stats.orderedVatLabel).toBe('VAT 7%')
  })
})

describe('the dialogs’ forms', () => {
  it('sends only what Add Item was given', () => {
    expect(newWantedItemBody(emptyNewWantedItem())).toEqual({ quantity: 1, unit: 'g', priority: 'normal' })
    expect(
      JSON.stringify(newWantedItemBody({ ...emptyNewWantedItem(), custom_name: 'Whirlfloc', category: 'misc', estimated_cost: 4.5, reason: 'Finings' }))
    ).toBe('{"custom_name":"Whirlfloc","category":"misc","quantity":1,"unit":"g","reason":"Finings","priority":"normal","estimated_cost":4.5}')
  })

  it('opens Mark as Ordered with the item’s supplier and estimate', () => {
    expect(orderFormFor(item({ ordered_from_supplier_id: 2, estimated_cost: 18.5 }))).toEqual({ supplier_id: 2, order_reference: '', order_cost_gross: 18.5, notes: '' })
    expect(orderFormFor(item({}))).toEqual({ supplier_id: 0, order_reference: '', order_cost_gross: undefined, notes: '' })
  })

  it('opens Mark as Shipped with what is known of the shipment', () => {
    expect(shipFormFor(item({ tracking_number: '1Z', expected_delivery: '2026-12-15' }))).toEqual({ tracking_number: '1Z', expected_delivery: '2026-12-15', notes: '' })
    expect(shipFormFor(item({}))).toEqual({ tracking_number: '', expected_delivery: '', notes: '' })
  })

  it('opens Receive Order with the quantity, the unit cost and the name', () => {
    expect(receiveFormFor(item({ custom_name: 'Gypsum', quantity: 100, unit: 'g', order_cost: 2.5, vat_rate: '0.0000' }))).toMatchObject({
      received_quantity: 100,
      unit: 'g',
      unit_cost: 0.025,
      stock_item_name: 'Gypsum',
      create_stock_item: true,
    })
    expect(receiveFormFor(item({ stock_item_id: 3, quantity: 2 }))).toMatchObject({ unit: 'pkg', unit_cost: 0, create_stock_item: false })
  })

  // #129: with no invoice price the stock went in at 0.
  it('takes the expected price, then the shop’s, when the order has no cost, and says it is an estimate', () => {
    const hops = { price: 6, currency: 'EUR', package_size: '100', package_unit: 'g' }
    // What was paid, with VAT (#226).
    expect(receiveCostFor(item({ quantity: 2, unit: 'pkg', order_cost: 10, vat_rate: '0.2300', estimated_cost: 9 }), hops)).toEqual({ cost: 12.3, estimated: false })
    expect(receiveCostFor(item({ quantity: 2, unit: 'pkg', estimated_cost: 9 }), hops)).toEqual({ cost: 9, estimated: true })
    expect(receiveCostFor(item({ quantity: 2, unit: 'pkg' }), hops)).toEqual({ cost: 12, estimated: true })
    expect(receiveCostFor(item({ quantity: 2, unit: 'pkg' }), { ...hops, currency: 'CZK' })).toEqual({ cost: 0, estimated: false })
    // With the server's euro price it does (#198).
    expect(receiveCostFor(item({ quantity: 2, unit: 'pkg' }), { ...hops, price: 100, currency: 'CZK', price_eur: 4 })).toEqual({ cost: 8, estimated: true })
    expect(receiveCostFor(item({ quantity: 2 }))).toEqual({ cost: 0, estimated: false })
    // It came for free (#385).
    const free = item({ quantity: 2, unit: 'pkg', order_cost: '0.00' as never, order_cost_gross: '0.00', estimated_cost: 12 })
    expect(receiveCostFor(free, hops)).toEqual({ cost: 0, estimated: false })
    expect(receiveFormFor(free, hops)).toMatchObject({ received_quantity: 200, unit_cost: 0 })
    expect(receiveFormFor(item({ quantity: 2, unit: 'pkg', estimated_cost: 9 }), hops)).toMatchObject({ received_quantity: 200, unit: 'g', unit_cost: 0.045 })
  })

  it('starts Create Order with the supplier only when every item names the same one', () => {
    expect(bulkOrderFormFor([item({ ordered_from_supplier_id: 1 }), item({ ordered_from_supplier_id: 1 }), item({})]).supplier_id).toBe(1)
    expect(bulkOrderFormFor([item({ ordered_from_supplier_id: 1 }), item({ ordered_from_supplier_id: 2 })]).supplier_id).toBe(0)
    expect(bulkOrderBody({ supplier_id: 1, order_reference: '', notes: '' })).toEqual({ supplier_id: 1, order_reference: undefined, notes: undefined })
  })
})
