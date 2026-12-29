/**
 * A viewer, a user who may only read, is not offered a button that the server
 * then refuses, and can open an order. The order page asked for the order's
 * attachments, which the server keeps from a viewer, and showed no order at
 * all when that was refused. Fixture names only.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import InventoryDashboardLists from '@/components/inventory/manage/InventoryDashboardLists.vue'
import InventoryItemsTable from '@/components/inventory/manage/InventoryItemsTable.vue'
import InventoryManageHeader from '@/components/inventory/manage/InventoryManageHeader.vue'
import ProductDetailHeader from '@/components/products/detail/ProductDetailHeader.vue'
import EquipmentProfileCard from '@/components/profiles/equipment/EquipmentProfileCard.vue'
import SupplierCardGrid from '@/components/suppliers/SupplierCardGrid.vue'
import SupplierTable from '@/components/suppliers/SupplierTable.vue'
import DefaultLayout from '@/layouts/default.vue'
import { isWritePage } from '@/lib/writePages'
import OrderPage from '@/pages/inventory/orders/[ref].vue'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon,
  NuxtLink,
  Button: {
    props: ['disabled'],
    template: '<button :disabled="disabled"><slot /></button>',
  },
  Card: slot, CardHeader: slot, CardTitle: slot, CardContent: slot, CardDescription: slot,
  Table: slot, TableHeader: slot, TableBody: slot, TableRow: slot, TableHead: slot, TableCell: slot,
  Badge: slot, DropdownMenu: slot, DropdownMenuTrigger: slot, DropdownMenuContent: true,
  Sidebar: true,
  Dialog: { props: ['open'], template: '<div v-if="open"><slot /></div>' },
}

const signIn = (role: string) => {
  useState('current-user', () => null).value = { id: 1, username: 'u', role, full_name: 'U' } as never
  useState<boolean>('current-user-loaded', () => false).value = true
}

let wrapper: VueWrapper | null = null
const show = async (what: unknown, props: Record<string, unknown> = {}, slots = {}) => {
  wrapper?.unmount()
  wrapper = mount(what as typeof OrderPage, {
    props: props as never, slots, global: { stubs: STUBS, config: { warnHandler: () => {} } },
  })
  await flushPromises()
  return wrapper
}
/** What each button says: its label, its title or its text. */
const buttons = (page: VueWrapper) =>
  page.findAll('button').map((b) => b.attributes('aria-label') || b.attributes('title') || b.text().trim())

const ITEM = {
  id: 3, name: 'Test malt', category: 'fermentable', current_stock: 5, current_stock_unit: 'kg',
  default_unit: 'kg', is_active: true, is_low_stock: true,
}
const SHOP = { id: 7, name: 'Test Malt Shop', website_url: 'https://shop.test', country_code: 'SK', currency: 'EUR', is_active: true }
const POT = { id: 1, name: 'Test pot', max_volume: 30 }
const LINE = {
  id: 1, custom_name: 'Test malt', quantity: 5, unit: 'kg', priority: 'normal', status: 'ordered',
  category: 'fermentable', order_reference: 'T-1', ordered_from_supplier_id: 7, supplier_name: 'Test Malt Shop',
  ordered_at: '2026-11-04T12:00:00Z', currency: 'EUR', on_stock_ledger: false, created_at: '', updated_at: '',
}

let ledger: Record<string, ReturnType<typeof vi.fn>>

beforeEach(() => {
  ;(globalThis as { clearNuxtState?: () => void }).clearNuxtState?.()
  ledger = {
    fetchOrderItems: vi.fn(async () => [{ ...LINE }]),
    fetchOrderAttachments: vi.fn(async () => {
      const role = (useState('current-user', () => null).value as { role: string } | null)?.role
      if (role === 'viewer') throw new Error('This account is read-only.')
      return []
    }),
  }
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useInventoryLedger', () => ledger)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn(async () => null) }))
  vi.stubGlobal('useSupplierScraper', () => ({
    suppliers: ref([SHOP]), products: ref([]), fetchSuppliers: vi.fn(async () => []), fetchProducts: vi.fn(async () => []),
  }))
  vi.stubGlobal('useApiConfig', () => ({ buildUrl: (path: string) => `https://api.example${path}` }))
  vi.stubGlobal('useRoute', () => ({ path: '/inventory/orders/T-1', params: { ref: 'T-1' }, query: { supplier: '7' } }))
  vi.stubGlobal('useRouter', () => ({ push: vi.fn(), replace: vi.fn() }))
  vi.spyOn(console, 'error').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const CASES: [string, unknown, Record<string, unknown>, string[]][] = [
  ['the inventory header', InventoryManageHeader, {}, ['Count stock', 'Add Inventory Item']],
  ['the inventory list', InventoryItemsTable, { items: [ITEM] }, ['Purchase', 'Use', 'Adjust']],
  ['the empty inventory list', InventoryItemsTable, { items: [] }, ['Add Inventory Item']],
  ['the low stock list', InventoryDashboardLists, { dashboard: { low_stock_items: [ITEM] } }, ['Purchase']],
  ['a product', ProductDetailHeader, { product: { id: 5, name: 'Test malt' }, catalogue: null, ready: true }, ['Add to Shopping List', 'Edit Product', 'More product actions']],
  ['the supplier cards', SupplierCardGrid, { suppliers: [SHOP], scraping: false }, ['Scrape', 'Actions: Test Malt Shop']],
  ['the supplier table', SupplierTable, { suppliers: [SHOP], scraping: false }, ['Scrape', 'Actions: Test Malt Shop']],
  ['an equipment profile', EquipmentProfileCard, { equipmentItem: POT }, ['Duplicate', 'Edit', 'Delete']],
]

describe('Buttons that write', () => {
  it.each(CASES)('are not on %s for a viewer, and are for a brewer', async (_, what, props, names) => {
    signIn('brewer')
    expect(buttons(await show(what, props))).toEqual(expect.arrayContaining(names))
    signIn('viewer')
    const left = buttons(await show(what, props))
    for (const name of names) expect(left).not.toContain(name)
  })
})

describe('An order for a viewer', () => {
  it('opens, with its line and no buttons, and does not ask for the attachments', async () => {
    signIn('viewer')
    const page = await show(OrderPage)
    expect(page.text()).toContain('Test malt')
    expect(ledger.fetchOrderAttachments).not.toHaveBeenCalled()
    const left = buttons(page).join(' | ')
    for (const name of ['Edit Order', 'Receive', 'Mark All as Shipped', 'Revert']) expect(left).not.toContain(name)
    expect(page.find('[type="file"]').exists()).toBe(false)
  })

  it('keeps its buttons and attachments for a brewer', async () => {
    signIn('brewer')
    const page = await show(OrderPage)
    expect(ledger.fetchOrderAttachments).toHaveBeenCalledWith('T-1')
    const left = buttons(page).join(' | ')
    for (const name of ['Edit Order', 'Receive', 'Mark All as Shipped']) expect(left).toContain(name)
    expect(page.find('[type="file"]').exists()).toBe(true)
  })
})

describe('A page that is one form', () => {
  it('is told from a page to read', () => {
    for (const path of ['/batches/newBatch', '/recipes/newRecipe/', '/ImportXML', '/imports/brewfather', '/products/new',
      '/products/5/edit', '/profiles/mash/newMash', '/profiles/fermentation/new', '/references/newReferences', '/references/4']) {
      expect(isWritePage(path), path).toBe(true)
    }
    for (const path of ['/', '/batches', '/batches/4', '/batches/record', '/recipes/4', '/products', '/products/5',
      '/profiles/mash/2', '/profiles/fermentation/2', '/references', '/references/substitutes', '/inventory/orders/new']) {
      expect(isWritePage(path), path).toBe(false)
    }
  })

  it('says so to a viewer, and is the form for a brewer', async () => {
    vi.stubGlobal('useRoute', () => ({ path: '/batches/newBatch', params: {}, query: {} }))
    signIn('viewer')
    let page = await show(DefaultLayout, {}, { default: '<p>the form</p>' })
    expect(page.text()).toContain('This page is for brewers')
    expect(page.text()).not.toContain('the form')
    signIn('brewer')
    page = await show(DefaultLayout, {}, { default: '<p>the form</p>' })
    expect(page.text()).toContain('the form')
    expect(page.text()).not.toContain('This page is for brewers')
  })

  it('leaves a page to read alone', async () => {
    signIn('viewer')
    const page = await show(DefaultLayout, {}, { default: '<p>the order</p>' })
    expect(page.text()).toContain('the order')
  })
})
