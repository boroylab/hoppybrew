/**
 * An item and a purchase put right (#274): the Edit item dialog asks how many
 * of the new unit one of the old is, and a purchase is corrected in the form
 * it was recorded with, or taken out.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { answerQuestions } from '@/lib/askFirst'
import { nextTick, ref } from 'vue'
import InventoryEditItemDialog from '@/components/inventory/manage/InventoryEditItemDialog.vue'
import InventoryItemHistoryTable from '@/components/inventory/manage/InventoryItemHistoryTable.vue'
import InventoryItemsTable from '@/components/inventory/manage/InventoryItemsTable.vue'
import InventoryPurchaseDialog from '@/components/inventory/manage/InventoryPurchaseDialog.vue'
import { itemFormFor, itemUpdateFrom, unitChoices, type StockItemForm } from '@/composables/stockItemEdit'
import { correctionFormFor, stockAfter, useStockCorrections } from '@/composables/useStockCorrections'
import { useInventoryLedger, type StockItem, type StockTransaction } from '@/composables/useInventoryLedger'

const asked = vi.fn<Parameters<typeof answerQuestions>[0]>()

const me = vi.hoisted(() => ({ canWrite: true }))
vi.mock('@/composables/useCurrentUser', async (original) => ({
  ...(await original<object>()),
  useCurrentUser: () => ({ canWrite: ref(me.canWrite), load: vi.fn() }),
}))

const CAPS: StockItem = {
  id: 4, name: 'Crown caps', category: 'consumable', default_unit: 'g', is_active: true,
  created_at: '', updated_at: '', current_stock: 100, last_purchase_date: '2026-12-01T10:00:00Z',
}
const BOUGHT: StockTransaction = {
  id: 9, stock_item_id: 4, transaction_type: 'purchase', quantity: 100, unit: 'g',
  unit_cost: 0.05, total_cost: 5, currency: 'EUR', transaction_date: '2026-12-01T10:00:00Z',
}

const pass = { template: '<div><slot /></div>' }
const stubs = {
  Icon: true, NuxtLink: { props: ['to'], template: '<a :href="to"><slot /></a>' },
  Dialog: { props: ['open'], template: '<div v-if="open"><slot /></div>' },
  DialogContent: pass, DialogHeader: pass, DialogTitle: pass, DialogDescription: pass, DialogFooter: pass,
  DropdownMenu: pass, DropdownMenuTrigger: pass, DropdownMenuContent: pass, DropdownMenuSeparator: true,
  DropdownMenuItem: { template: '<button type="button"><slot /></button>' },
}
const global = { stubs }
const button = (wrapper: { findAll: (s: string) => any[] }, name: string) =>
  wrapper.findAll('button').find((b) => b.text() === name)!

describe('Edit item', () => {
  const open = (item: StockItem) => {
    const form = ref<StockItemForm>(itemFormFor(item))
    const wrapper = mount(InventoryEditItemDialog, { props: { open: true, item, form: form.value }, global })
    return { form, wrapper }
  }

  it('asks how many one is when the units have no conversion, and says what becomes of the stock', async () => {
    const { form, wrapper } = open(CAPS)
    expect(wrapper.text()).not.toContain('How many')
    form.value.default_unit = 'pcs'
    await wrapper.setProps({ form: { ...form.value } })
    expect(wrapper.text()).toContain('How many pcs is one g? *')
    expect(button(wrapper, 'Save item').attributes('disabled')).toBeDefined()

    await wrapper.setProps({ form: { ...form.value, unit_factor: 1 } })

    expect(wrapper.get('[data-testid="unit-change"]').text())
      .toBe('100 g in stock becomes 100 pcs. The history and the prices are converted too.')
    expect(button(wrapper, 'Save item').attributes('disabled')).toBeUndefined()
  })

  it('converts grams to kilograms by itself, the reorder numbers with them', async () => {
    const malt = { ...CAPS, current_stock: 5000, reorder_point: 1000, reorder_quantity: 25000 }
    const form = ref<StockItemForm>({ ...itemFormFor(malt), reorder_quantity: 20 })
    const wrapper = mount(InventoryEditItemDialog, { props: { open: true, item: malt, form: form.value }, global })
    form.value.default_unit = 'kg'
    await nextTick()
    expect(wrapper.find('#unit-factor').exists()).toBe(false)
    expect(wrapper.get('[data-testid="unit-change"]').text()).toContain('5,000 g in stock becomes 5 kg.')
    // The one the brewer typed in stays.
    expect(form.value.reorder_point).toBe(1)
    // The server converts the other from what it has by now (#432).
    expect(itemUpdateFrom(malt, form.value)).toEqual({ default_unit: 'kg', reorder_quantity: 20 })
  })

  it('asks nothing for an item nothing was ever bought of', () => {
    const fresh = { ...CAPS, current_stock: 0, last_purchase_date: undefined }
    const form = { ...itemFormFor(fresh), default_unit: 'pcs' }
    const wrapper = mount(InventoryEditItemDialog, { props: { open: true, item: fresh, form }, global })
    expect(wrapper.text()).not.toContain('How many')
    expect(itemUpdateFrom(fresh, form)).not.toHaveProperty('unit_factor')
  })

  it('sends an emptied box as nothing', () => {
    const item = { ...CAPS, notes: 'old', reorder_point: 5 }
    const form = { ...itemFormFor(item), notes: '', reorder_point: '' as unknown as number }
    expect(itemUpdateFrom(item, form)).toMatchObject({ notes: null, reorder_point: null })
  })

  it('sends what was changed, and leaves the rest as somebody else may have changed it', () => {
    const item = { ...CAPS, notes: 'old', reorder_point: 5, storage_location: 'Cellar' }
    expect(itemUpdateFrom(item, { ...itemFormFor(item), notes: 'new' })).toEqual({ notes: 'new' })
    // A reorder number means nothing without its unit.
    expect(itemUpdateFrom(item, { ...itemFormFor(item), reorder_point: 8 }))
      .toEqual({ default_unit: 'g', reorder_point: 8 })
    // Nor the other reorder number (#432).
    const both = { ...item, reorder_quantity: 25 }
    expect(itemUpdateFrom(both, { ...itemFormFor(both), reorder_quantity: 30 }))
      .toEqual({ default_unit: 'g', reorder_quantity: 30 })
  })

  it('offers a unit the list does not have', () => {
    expect(unitChoices('vial')[0]).toBe('vial')
    expect(unitChoices('kg').filter((unit) => unit === 'kg')).toHaveLength(1)
  })
})

describe('Correct purchase', () => {
  it('starts from the purchase, in what was paid, and says where the stock goes', () => {
    const paid = { ...BOUGHT, currency: 'CZK', original_unit_cost: '2.50000000', order_id: 3 }
    const form = { ...correctionFormFor(paid), quantity: 10 }
    expect(form).toMatchObject({ unit: 'g', unit_cost: 2.5, currency: 'CZK' })
    const wrapper = mount(InventoryPurchaseDialog, {
      props: { open: true, form, item: { ...CAPS, current_stock: 150 }, suppliers: [], correcting: paid }, global,
    })
    expect(wrapper.text()).toContain('Correct purchase')
    expect(wrapper.get('[data-testid="stock-after"]').text().replace(/\s+/g, ' ')).toBe('Your stock goes from 150 g to 60 g.')
    expect(wrapper.text()).toContain('The order in Spending keeps its own cost.')
    expect(button(wrapper, 'Save purchase').attributes('disabled')).toBeUndefined()
  })

  it('lets a purchase without a price stay without one', () => {
    const form = correctionFormFor({ ...BOUGHT, unit_cost: null, total_cost: null })
    const wrapper = mount(InventoryPurchaseDialog, {
      props: { open: true, form, item: CAPS, suppliers: [], correcting: { ...BOUGHT, unit_cost: null } }, global,
    })
    expect(button(wrapper, 'Save purchase').attributes('disabled')).toBeUndefined()
  })

  it('works out the stock in the unit of the item', () => {
    expect(stockAfter(CAPS, BOUGHT, 0.5, 'kg')).toBe(500)
    expect(stockAfter(CAPS, BOUGHT, 1, 'pcs')).toBeNull()
  })
})

describe('what is sent', () => {
  let sent: { url: string; method: string; body: any }[] = []
  beforeEach(() => {
    sent = []
    asked.mockReset().mockReturnValue(true)
    answerQuestions(asked)
    vi.stubGlobal('fetch', vi.fn(async (url: string, init: RequestInit = {}) => {
      sent.push({
        url: String(url).replace(/^.*\/api/, ''), method: init.method || 'GET',
        body: init.body ? JSON.parse(String(init.body)) : undefined,
      })
      return { ok: true, status: 200, json: async () => CAPS }
    }))
  })
  afterEach(() => vi.unstubAllGlobals())
  const setup = () => {
    const reload = vi.fn(async () => {})
    const toast = { success: vi.fn(), error: vi.fn() }
    return { reload, toast, ...useStockCorrections({ inventoryLedger: useInventoryLedger(), toast, reload }) }
  }

  it('corrects the purchase, and leaves its day alone when it was not changed', async () => {
    const page = setup()
    await page.openCorrectDialog(BOUGHT)
    page.correctForm.value.quantity = 10
    await page.handleCorrectPurchase()
    const put = sent.at(-1)!
    expect([put.method, put.url]).toEqual(['PUT', '/inventory/transactions/9'])
    // Only what was changed: the price somebody else put right meanwhile stays.
    expect(put.body).toEqual({ quantity: 10, unit: 'g' })
    expect(page.showCorrectDialog.value).toBe(false)
    expect(page.reload).toHaveBeenCalledOnce()

    await page.openCorrectDialog(BOUGHT)
    page.correctForm.value.transaction_date = '2026-11-30'
    await page.handleCorrectPurchase()
    expect(sent.at(-1)!.body).toEqual({ transaction_date: '2026-11-30' })
  })

  it('sends a price with its currency and unit, an emptied box as nothing, and no save without a change', async () => {
    const page = setup()
    const puts = () => sent.filter((one) => one.method === 'PUT')
    await page.openCorrectDialog({ ...BOUGHT, notes: 'Two bags' })
    await page.handleCorrectPurchase()
    expect(puts()).toEqual([])
    expect(page.showCorrectDialog.value).toBe(false)

    await page.openCorrectDialog({ ...BOUGHT, notes: 'Two bags' })
    Object.assign(page.correctForm.value, { currency: 'CZK', notes: '' })
    await page.handleCorrectPurchase()
    expect(puts().at(-1)!.body).toEqual({ currency: 'CZK', unit_cost: 0.05, unit: 'g', notes: null })
  })

  it('removes a purchase after asking with the figures', async () => {
    const page = setup()
    await page.handleRemovePurchase(BOUGHT)
    expect(asked).toHaveBeenCalledWith(expect.objectContaining({
      title: 'Remove this purchase of 100 g?',
      description: 'Your stock of Crown caps goes from 100 g to 0 g.',
    }))
    expect([sent.at(-1)!.method, sent.at(-1)!.url]).toEqual(['DELETE', '/inventory/transactions/9'])

    asked.mockReturnValue(false)
    sent = []
    await page.handleRemovePurchase(BOUGHT)
    expect(sent.map((s) => s.method)).toEqual(['GET'])
  })
})

describe('where it is found', () => {
  it('in the three dots of the item, whose name opens it', async () => {
    const wrapper = mount(InventoryItemsTable, { props: { items: [CAPS] }, global })
    await flushPromises()
    expect(wrapper.get('a').attributes('href')).toBe('/inventory/items/4')
    await button(wrapper, 'Edit item').trigger('click')
    await button(wrapper, 'View History').trigger('click')
    await button(wrapper, 'Delete item').trigger('click')
    expect([wrapper.emitted('edit'), wrapper.emitted('history'), wrapper.emitted('delete')])
      .toEqual([[[CAPS]], [[CAPS]], [[CAPS]]])
  })

  it('takes a used-up item off the list, and puts it back; not one with stock', async () => {
    const used = { ...CAPS, id: 5, current_stock: 0 }
    const gone = { ...used, id: 6, is_active: false, is_low_stock: true }
    const [full, off, back] = [CAPS, used, gone].map((item) => mount(InventoryItemsTable, { props: { items: [item] }, global }))
    await flushPromises()
    expect(button(full!, 'Take off the list')).toBeUndefined()
    await button(off!, 'Take off the list').trigger('click')
    expect(off!.emitted('list')).toEqual([[used, false]])
    expect(back!.text()).toContain('off the list')
    expect(back!.findAll('tr')[1]!.classes()).not.toContain('bg-bad/10')
    await button(back!, 'Put back on the list').trigger('click')
    expect(back!.emitted('list')).toEqual([[gone, true]])
  })

  it('in the three dots of a purchase, and of nothing else in the history', async () => {
    const use = { ...BOUGHT, id: 10, transaction_type: 'use' as const, quantity: -5 }
    const wrapper = mount(InventoryItemHistoryTable, { props: { transactions: [BOUGHT, use] }, global })
    await flushPromises()
    expect(wrapper.findAll('[data-testid="purchase-menu"]')).toHaveLength(1)
    await button(wrapper, 'Correct purchase').trigger('click')
    expect(wrapper.emitted('correct')).toEqual([[BOUGHT]])
  })

  it('but a viewer only reads the history', async () => {
    me.canWrite = false
    const items = mount(InventoryItemsTable, { props: { items: [CAPS] }, global })
    const history = mount(InventoryItemHistoryTable, { props: { transactions: [BOUGHT] }, global })
    me.canWrite = true
    expect(button(items, 'Edit item')).toBeUndefined()
    expect(button(items, 'Delete item')).toBeUndefined()
    expect(button(items, 'View History')).toBeDefined()
    expect(history.find('[data-testid="purchase-menu"]').exists()).toBe(false)
  })
})
