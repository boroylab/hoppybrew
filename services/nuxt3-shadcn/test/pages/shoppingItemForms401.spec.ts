/**
 * The page of a shopping-list item has a form per step beside its details, and
 * saving one emptied the others (#401).
 */
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'
import { ref } from 'vue'

import type { WantedItem } from '@/composables/useInventoryLedger'
import ItemPage from '@/pages/inventory/shopping-list/[id].vue'
import { answerQuestions } from '@/lib/askFirst'
import { askingIsOff, somethingUnsaved } from '@/lib/unsavedForms'
import { specGlobals } from '../utils/specGlobals'

const slot = { template: '<div><slot /></div>' }
const field = {
  props: ['modelValue'],
  emits: ['update:modelValue'],
  template: '<input :value="modelValue" @input="$emit(\'update:modelValue\', $event.target.value)" />',
}
const STUBS = {
  Icon: true, NuxtLink: true, ReceiveCostNote: true, OrderPriceDialog: true,
  Alert: slot, AlertTitle: slot, AlertDescription: slot, Card: slot, CardHeader: slot, CardTitle: slot, CardContent: slot, Badge: slot,
  Label: { template: '<label><slot /></label>' },
  Button: { props: ['disabled'], emits: ['click'], template: '<button :disabled="disabled" @click="$emit(\'click\')"><slot /></button>' },
  Input: field, Textarea: field, Checkbox: true,
  Select: true, SelectTrigger: true, SelectContent: true, SelectItem: true, SelectValue: true,
}

let server: WantedItem
let calls: [string, Record<string, unknown>][]
let page: VueWrapper
const toast = { success: vi.fn(), error: vi.fn() }

const answer = (name: string, change: (body: Record<string, unknown>) => Partial<WantedItem>) =>
  vi.fn(async (_id: number, body: Record<string, unknown>) => {
    calls.push([name, { ...body }])
    server = { ...server, ...change(body) }
    return name === 'receive' ? { item: { ...server }, rest: null } : { ...server }
  })

async function open(over: Partial<WantedItem> = {}) {
  server = {
    id: 7, custom_name: 'Test malt', quantity: 3, unit: 'kg', priority: 'normal', status: 'wanted',
    ordered_from_supplier_id: 1, created_at: '', updated_at: '', ...over,
  }
  vi.stubGlobal('useInventoryLedger', () => ({
    fetchWantedItem: vi.fn(async () => ({ ...server })),
    updateWantedItem: answer('save', (body) => body as Partial<WantedItem>),
    markAsOrdered: answer('order', (body) => ({
      status: 'ordered', ordered_at: '2026-12-01T12:00:00Z', order_reference: body.order_reference as string,
      order_cost_gross: String(body.order_cost_gross ?? ''), notes: `${server.notes ?? ''}\n[Ordered] ${body.notes}`.trim(),
    })),
    markAsShipped: answer('ship', () => ({ status: 'shipped' })),
    receiveOrder: answer('receive', () => ({ status: 'received' })),
    deleteWantedItem: vi.fn(async () => undefined),
  }))
  page = mount(ItemPage, { global: { stubs: STUBS } })
  await flushPromises()
}

const box = (label: string) => {
  const at = page.findAll('label').find((l) => l.text().replaceAll('*', '').trim() === label)!
  return at.element.parentElement!.querySelector('input')!
}
const type = async (label: string, text: string) => {
  box(label).value = text
  box(label).dispatchEvent(new Event('input'))
  await flushPromises()
}
const press = async (text: string) => {
  await page.findAll('button').find((b) => b.text().trim() === text)!.trigger('click')
  await flushPromises()
}

beforeEach(() => {
  specGlobals.clearNuxtState?.()
  useState<unknown>('current-user', () => null).value = { id: 1, username: 'u', role: 'brewer', full_name: 'U' }
  useState<boolean>('current-user-loaded', () => false).value = true
  calls = []
  toast.success.mockReset()
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useNuxtApp', () => ({ $toast: toast }))
  vi.stubGlobal('useRoute', () => ({ params: { id: '7' }, query: {} }))
  vi.stubGlobal('useSupplierScraper', () => ({ suppliers: ref([{ id: 1, name: 'Test shop' }]), fetchSuppliers: vi.fn(async () => []) }))
})
afterEach(() => {
  page.unmount()
  vi.unstubAllGlobals()
})

describe('the forms of a shopping-list item', () => {
  it('orders the 5 that were typed over the 3', async () => {
    await open()
    await type('Quantity', '5')
    await type('Order Cost with VAT (€)', '42')
    await press('Mark as Ordered')
    expect(calls.map(([name]) => name)).toEqual(['save', 'order'])
    expect(calls[0][1]).toMatchObject({ quantity: 5 })
    expect(calls[1][1]).toMatchObject({ order_cost_gross: 42 })
    expect(server).toMatchObject({ quantity: 5, status: 'ordered', order_cost_gross: '42' })
    expect(box('Quantity').value).toBe('5')
  })

  it('keeps the order number and the cost while a note is saved', async () => {
    await open()
    await type('Order Reference', 'ORD-77')
    await type('Order Cost with VAT (€)', '42')
    await type('Reason', 'For the next brew')
    await press('Save Changes')
    expect(calls).toEqual([['save', expect.objectContaining({ reason: 'For the next brew' })]])
    expect([box('Order Reference').value, box('Order Cost with VAT (€)').value]).toEqual(['ORD-77', '42'])
  })

  it('saves nothing extra when nothing was typed in the details', async () => {
    await open()
    await press('Mark as Ordered')
    expect(calls.map(([name]) => name)).toEqual(['order'])
  })

  it('shows what the server made of a saved form', async () => {
    await open({ status: 'ordered', order_cost_gross: '9.00', order_cost: '9.00' as never })
    await type('Tracking Number', 'TRK-1')
    await type('Reason', 'x')
    await press('Save Changes')
    expect(box('Tracking Number').value).toBe('TRK-1')
    expect(box('Order Cost with VAT (€)').value).toBe('9')
  })

  it('does not receive another amount than the one on the screen', async () => {
    await open({ status: 'shipped' })
    expect(box('Received Quantity').value).toBe('3')
    await type('Lot Number', 'LOT-9')
    await type('Quantity', '5')
    await press('Receive & Add to Inventory')
    expect(calls.map(([name]) => name)).toEqual(['save'])
    expect([box('Received Quantity').value, box('Lot Number').value]).toEqual(['5', 'LOT-9'])
    await press('Receive & Add to Inventory')
    expect(calls[1]).toEqual(['receive', expect.objectContaining({ received_quantity: 5, lot_number: 'LOT-9' })])
  })

  it('keeps a price of 0 when something else is saved (#385)', async () => {
    await open({ status: 'ordered', order_cost: '0.00' as never, order_cost_gross: '0.00' })
    expect(box('Order Cost with VAT (€)').value).toBe('0')
    await type('Reason', 'A free sample')
    await press('Save Changes')
    // Nor is the 0 sent: the server keeps what it is not told.
    expect(calls[0][1]).toEqual({ reason: 'A free sample' })
  })

  it('saves only what was typed, and asks before it is left (#253)', async () => {
    await open()
    expect(somethingUnsaved.value).toBe(false)
    await type('Quantity', '5')
    expect(somethingUnsaved.value).toBe(true)
    await press('Save Changes')
    // Not the priority and the note, which somebody else may have changed on the list.
    expect(calls).toEqual([['save', { quantity: 5 }]])
    expect(somethingUnsaved.value).toBe(false)
  })
})

describe('leaving the page of a shopping-list item', () => {
  it('asks while something is typed, and not once it is saved', async () => {
    await open()
    expect(somethingUnsaved.value).toBe(false)
    await type('Reason', 'For the next brew')
    expect(somethingUnsaved.value).toBe(true)
    await press('Save Changes')
    expect(somethingUnsaved.value).toBe(false)

    await type('Order Reference', 'ORD-77')
    expect(somethingUnsaved.value).toBe(true)
    await press('Mark as Ordered')
    expect(somethingUnsaved.value).toBe(false)

    await type('Tracking Number', 'TRK-1')
    expect(somethingUnsaved.value).toBe(true)
    await press('Mark as Shipped')
    expect(somethingUnsaved.value).toBe(false)

    await type('Lot Number', 'LOT-9')
    expect(somethingUnsaved.value).toBe(true)
    await press('Receive & Add to Inventory')
    expect(somethingUnsaved.value).toBe(false)
  })

  it('does not ask after the item was removed', async () => {
    let asked: boolean | null = null
    vi.stubGlobal('useRouter', () => ({ push: vi.fn(async () => { asked = !askingIsOff() && somethingUnsaved.value }) }))
    onTestFinished(answerQuestions(() => true))
    await open()
    await type('Reason', 'Not needed')
    await page.find('button[title="Remove from shopping list"]').trigger('click')
    await flushPromises()
    expect(asked).toBe(false)
  })
})
