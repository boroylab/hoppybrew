/**
 * A row or card that lights up opens its item, wherever it is pressed (#468),
 * and its name is a link, so that the keyboard opens it too. Its buttons do
 * what they say and open nothing.
 */
import { mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import EquipmentProfileCard from '@/components/profiles/equipment/EquipmentProfileCard.vue'
import InventoryDashboardLists from '@/components/inventory/manage/InventoryDashboardLists.vue'
import InventoryItemsTable from '@/components/inventory/manage/InventoryItemsTable.vue'
import InventoryTransactionsCard from '@/components/inventory/manage/InventoryTransactionsCard.vue'
import OrderItemsCard from '@/components/inventory/order/OrderItemsCard.vue'
import * as table from '@/components/ui/table'
import { Button } from '@/components/ui/button'
import SupplierCardGrid from '@/components/suppliers/SupplierCardGrid.vue'
import SupplierTable from '@/components/suppliers/SupplierTable.vue'
import BeerStyleGrid from '@/components/beer-styles/BeerStyleGrid.vue'
import BeerStyleTable from '@/components/beer-styles/BeerStyleTable.vue'

const push = vi.fn()
beforeEach(() => {
  push.mockClear()
  vi.stubGlobal('useRouter', () => ({ push }))
})

const global = {
  components: { ...table, Button },
  stubs: { Icon: true, InventoryItemMenu: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' } },
}
const show = (component: unknown, props: Record<string, unknown>) =>
  mount(component as never, { props: props as never, global })

const ITEM = { id: 4, name: 'Aroma hop', category: 'hop', default_unit: 'g', is_active: true, current_stock: 50, current_stock_unit: 'g' }
const MOVE = { id: 9, stock_item_id: 4, stock_item_name: 'Aroma hop', transaction_type: 'purchase', transaction_date: '2026-12-01T10:00:00Z', quantity: 50, unit: 'g' }
const SHOP = { id: 3, name: 'Example shop', website_url: 'https://example.com', country_code: 'XX', currency: 'EUR', is_active: true }

describe('a row opens its item', () => {
  it.each([
    ['stock items', InventoryItemsTable, { items: [ITEM] }, '/inventory/items/4', 'button[title="Use"]'],
    ['low stock', InventoryDashboardLists, { dashboard: { low_stock_items: [ITEM] } }, '/inventory/items/4', 'button'],
    ['expiring soon', InventoryDashboardLists, { dashboard: { expiring_soon_items: [ITEM] } }, '/inventory/items/4', ''],
    ['recent purchases', InventoryDashboardLists, { dashboard: { recent_purchases: [MOVE] } }, '/inventory/items/4', ''],
    ['stock history', InventoryTransactionsCard, { transactions: [MOVE], error: null, loading: false }, '/inventory/items/4', ''],
    ['suppliers', SupplierTable, { suppliers: [SHOP], scraping: false }, '/suppliers/3', '.row-actions button:not(a button)'],
  ])('%s', async (_, component, props, address, button) => {
    const page = show(component, props)
    const row = page.get('tbody tr')
    expect(row.get('a').attributes('href')).toBe(address)
    if (button) {
      await row.get(button).trigger('click')
      expect(push).not.toHaveBeenCalled()
    }
    await row.trigger('click')
    expect(push.mock.calls).toEqual([[address]])
  })

  it('order lines', async () => {
    const page = show(OrderItemsCard, {
      items: [{ id: 12, status: 'ordered', category: 'Hops', custom_name: 'Aroma hop', quantity: 100, unit: 'g' }],
      productImageById: new Map(),
    })
    const row = page.get('tbody tr')
    expect(row.get('a').attributes('href')).toBe('/inventory/shopping-list/12')
    await row.get('button').trigger('click')
    expect(page.emitted('open-item')).toBeUndefined()
    await row.trigger('click')
    expect(page.emitted('open-item')).toEqual([[12]])
  })

  it('a supplier card: its link lies over the whole card, the buttons above it', () => {
    const page = show(SupplierCardGrid, { suppliers: [SHOP], scraping: false })
    const link = page.get('[data-testid="supplier-link-3"]')
    expect(link.attributes('href')).toBe('/suppliers/3')
    expect(link.classes()).toContain('after:inset-0')
    expect(page.get('button').element.closest('.z-10')).not.toBeNull()
  })

  it('an equipment profile opens for editing', async () => {
    const page = show(EquipmentProfileCard, { equipmentItem: { id: 2, name: 'Kettle' } })
    const open = page.get('[data-testid="equipment-open"]')
    expect(open.classes()).toContain('after:inset-0')
    await open.trigger('click')
    expect(page.emitted('edit')).toHaveLength(1)
  })
})

describe('beer styles with the keyboard (#469)', () => {
  const STYLE = { id: 7, name: 'Saison', beverage_type: 'beer', abv_min: 5, abv_max: 7 }
  const props = { styles: [STYLE], sources: [], colorUnit: 'ebc', isSelected: () => false }

  it('has a link to every style, as cards and as a table', () => {
    const table = { ...props, sortBy: 'name', sortOrder: 'asc', selectAll: false }
    for (const page of [show(BeerStyleGrid, props), show(BeerStyleTable, table)]) {
      expect(page.get('a').attributes('href')).toBe('/beer-styles/7')
      expect(page.get('a').text()).toBe('Saison')
    }
  })

  it('sorts from a button in the heading and says which way', async () => {
    const page = show(BeerStyleTable, { ...props, sortBy: 'abv', sortOrder: 'desc', selectAll: false })
    const head = page.findAll('th').find((th) => th.text() === 'ABV')!
    expect(head.attributes('aria-sort')).toBe('descending')
    await head.get('button').trigger('click')
    expect(page.emitted('sort')).toEqual([['abv']])
    // The box to tick is named itself, not only the space around it.
    expect(page.findAll('input[type="checkbox"]').map((box) => box.attributes('aria-label'))).toEqual(['Select all styles', 'Select Saison'])
  })
})
