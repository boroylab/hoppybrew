/**
 * The price of a line that has been received is put right on the order page and
 * on the item's own page, and the dialog says what becomes of the stock's cost.
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'
import OrderPage from '@/pages/inventory/orders/[ref].vue'

const slot = { template: '<div><slot /></div>' }
const button = { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' }
const stubs = {
  Icon: true, NuxtLink: slot, Button: button, Badge: slot, Label: slot, Checkbox: true, Textarea: true, SelectValue: true,
  Input: {
    props: ['modelValue'], emits: ['update:modelValue'],
    template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value === \'\' ? \'\' : Number($event.target.value))" />',
  },
  Dialog: { props: ['open'], template: '<div v-if="open" role="dialog"><slot /></div>' },
  ...Object.fromEntries([
    'Card', 'CardHeader', 'CardTitle', 'CardContent', 'CardDescription', 'Alert', 'AlertTitle', 'AlertDescription',
    'Select', 'SelectTrigger', 'SelectContent', 'SelectItem', 'DialogContent', 'DialogHeader', 'DialogTitle', 'DialogDescription',
    'DialogFooter', 'Table', 'TableHeader', 'TableBody', 'TableRow', 'TableHead', 'TableCell',
  ].map((name) => [name, slot])),
}

const MALT: WantedItem = {
  id: 7, custom_name: 'Test malt', category: 'fermentable', quantity: 25, unit: 'kg', priority: 'normal', status: 'received',
  order_reference: 'ORD-7', order_cost: 24, order_cost_gross: '29.52', vat_rate: '0.23', received_at: '2026-12-05T10:00:00Z',
  on_stock_ledger: true, stock_cost: 29.52, stock_cost_follows: true, created_at: '', updated_at: '',
}

let page: VueWrapper
const toast = { success: vi.fn(), error: vi.fn() }
const update = vi.fn(async (id: number, sent: object) => ({ ...MALT, ...sent }))

async function open(which: typeof ItemPage | typeof OrderPage, rows: WantedItem[]) {
  vi.stubGlobal('useRoute', () => ({ params: { ref: 'ORD-7', id: '7' }, query: {} }))
  vi.stubGlobal('useInventoryLedger', () => ({
    fetchOrderItems: vi.fn(async () => rows), fetchOrderAttachments: vi.fn(async () => []),
    fetchWantedItem: vi.fn(async () => rows[0]), updateWantedItem: update,
  }))
  page = mount(which, { global: { stubs } })
  await flushPromises()
}
const press = async (name: string) => {
  await page.findAll('button').find((b) => b.text() === name)!.trigger('click')
  await flushPromises()
}

beforeEach(() => {
  update.mockClear()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useUploadLimits', () => ({ checkUploadSize: vi.fn() }))
  vi.stubGlobal('useSupplierScraper', () => ({ suppliers: ref([]), fetchSuppliers: vi.fn(async () => []) }))
})
afterEach(() => {
  page.unmount()
  vi.unstubAllGlobals()
})

describe.each([['the order', OrderPage], ['the item', ItemPage]])('Correct price on the page of %s', (_name, which) => {
  it('opens with the price there is, and saves the one typed', async () => {
    await open(which, [MALT])
    await press('Correct price')
    const box = page.get('#order-line-price')
    expect((box.element as HTMLInputElement).value).toBe('29.52')
    expect(page.get('[data-testid="order-price-stock"]').text()).toBe('The cost of what came into stock changes with it.')

    await box.setValue('')
    expect(page.findAll('button').find((b) => b.text() === 'Save price')!.attributes('disabled')).toBeDefined()
    await box.setValue('24.60')
    await page.get('form').trigger('submit')
    await flushPromises()
    expect(update).toHaveBeenCalledWith(7, { order_cost_gross: 24.6 })
    expect(toast.success).toHaveBeenLastCalledWith('Price corrected')
    expect(page.find('[role="dialog"]').exists()).toBe(false)
  })

  it('is not there before the line is received', async () => {
    await open(which, [{ ...MALT, status: 'shipped' }])
    expect(page.findAll('button').map((b) => b.text())).not.toContain('Correct price')
  })
})

describe('what becomes of the stock', () => {
  it.each([
    [{ stock_cost: 24.6, stock_cost_follows: false }, "What came into stock keeps its own cost, €24.60. You can correct that purchase in the item's history."],
    [{ on_stock_ledger: false, stock_cost: null }, 'Nothing of this line is in stock: only the order and Spending change.'],
  ])('is said when it stays: %o', async (over, text) => {
    await open(OrderPage, [{ ...MALT, ...over }])
    await press('Correct price')
    expect(page.get('[data-testid="order-price-stock"]').text()).toBe(text)
  })

  it('asks for the money back of a refund as a plain amount', async () => {
    await open(OrderPage, [{ ...MALT, category: 'refund', order_cost_gross: '-12.00', on_stock_ledger: false }])
    await press('Correct price')
    expect(page.text()).toContain('Money back, with VAT (€)')
    expect((page.get('#order-line-price').element as HTMLInputElement).value).toBe('12')
  })
})
