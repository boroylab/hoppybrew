/**
 * A second press while the first is being saved does nothing (#281): a double
 * click on Record Purchase for 10 kg put 20 kg in stock, and Create Batch made
 * two batches with one number and said nothing when it failed.
 */
import { flushPromises, mount } from '@vue/test-utils'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'

import { useInventoryAddItem } from '@/composables/useInventoryAddItem'
import { useInventoryItemActions } from '@/composables/useInventoryItemActions'
import { useOneAtATime } from '@/composables/useOneAtATime'
import { useShoppingListActions } from '@/composables/useShoppingListActions'
import InventoryPurchaseDialog from '@/components/inventory/manage/InventoryPurchaseDialog.vue'
import NewBatchPage from '@/pages/batches/newBatch.vue'

const { createBatchFromForm, push } = vi.hoisted(() => ({
  createBatchFromForm: vi.fn(),
  push: vi.fn(async () => undefined),
}))
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: {}, query: {} }),
  useRouter: () => ({ push, replace: vi.fn(), back: vi.fn() }),
}))
vi.mock('@/composables/useRecipes', () => ({
  useRecipes: () => ({ listRecipes: async () => [{ id: 1, name: 'Test ale', batch_size: 20, brewer: 'Sam' }] }),
}))
vi.mock('@/composables/useBatches', () => ({
  useBatches: () => ({ createBatchFromForm, batches: { value: [] }, fetchAll: async () => undefined }),
}))

/** A request that is answered when told to, however often it is asked. */
function slow() {
  let answer!: (value?: unknown) => void
  let refuse!: (error: Error) => void
  const request = vi.fn(() => new Promise((resolve, reject) => { answer = resolve; refuse = reject }))
  return { request, answer: (value?: unknown) => answer(value), refuse: (message: string) => refuse(new Error(message)) }
}

const nothing = async () => undefined
const ITEM = { id: 4, name: 'Test malt', category: 'fermentable', default_unit: 'kg', current_stock: 5 }

describe('useOneAtATime', () => {
  it('drops a second press, and lets the next one through after a failure too', async () => {
    const { request, answer, refuse } = slow()
    const { busy, once } = useOneAtATime()
    const save = once(async () => { await request() })

    const first = save()
    expect(busy.value).toBe(true)
    await save()
    expect(request).toHaveBeenCalledTimes(1)
    refuse('no')
    await expect(first).rejects.toThrow('no')
    expect(busy.value).toBe(false)

    const second = save()
    answer()
    await second
    expect(request).toHaveBeenCalledTimes(2)
  })
})

describe('pressing twice saves once', () => {
  const stock = (ledger: Record<string, unknown>) =>
    useInventoryItemActions({
      inventoryLedger: ledger as never, suppliers: ref([]), toast: undefined, loadItems: nothing, loadDashboard: nothing,
    })
  const list = (ledger: Record<string, unknown>) => {
    const actions = useShoppingListActions({
      inventoryLedger: ledger as never, toast: undefined, loadItems: nothing, selectedWantedItems: ref([ITEM] as never),
      clearSelection: () => {}, deselect: () => {},
    })
    actions.selectedItem.value = ITEM as never
    actions.orderForm.value.supplier_id = 1
    actions.bulkOrderForm.value.supplier_id = 1
    return actions
  }
  const add = (ledger: Record<string, unknown>) =>
    useInventoryAddItem({
      inventoryLedger: ledger as never, searchSupplierProducts: nothing, fetchSuppliers: nothing, toast: undefined,
      loadItems: nothing, loadDashboard: nothing, openPurchaseDialogForItem: () => {},
    })

  it.each([
    ['a purchase', 'recordPurchase', (l: Record<string, unknown>) => stock(l).handleRecordPurchase],
    ['a use', 'recordUsage', (l: Record<string, unknown>) => stock(l).handleRecordUsage],
    ['a correction', 'recordAdjustment', (l: Record<string, unknown>) => stock(l).handleAdjust],
    ['a stock item', 'createStockItem', (l: Record<string, unknown>) => add(l).handleCreateItem],
    ['a shopping list item', 'addToShoppingList', (l: Record<string, unknown>) => list(l).handleAddItem],
    ['ordering', 'markAsOrdered', (l: Record<string, unknown>) => list(l).handleMarkOrdered],
    ['ordering several', 'markAsOrdered', (l: Record<string, unknown>) => list(l).handleBulkOrder],
    ['shipping', 'markAsShipped', (l: Record<string, unknown>) => list(l).handleMarkShipped],
    ['receiving', 'receiveOrder', (l: Record<string, unknown>) => list(l).handleReceiveOrder],
  ])('%s', async (_name, call, handler) => {
    const { request, answer } = slow()
    const press = handler({ [call]: request })
    const first = press()
    const second = press()
    answer({})
    await Promise.all([first, second])
    expect(request).toHaveBeenCalledTimes(1)
  })

  it('and the button waits', () => {
    const save = (busy: boolean) =>
      mount(InventoryPurchaseDialog, {
        props: {
          open: true, busy, item: ITEM as never, suppliers: [],
          form: { stock_item_id: 4, quantity: 10, unit: 'kg', unit_cost: 2 } as never,
        },
        global: {
          stubs: {
            Dialog: { template: '<div><slot /></div>' }, DialogContent: { template: '<div><slot /></div>' },
            DialogHeader: true, DialogFooter: { template: '<div><slot /></div>' },
          },
        },
      }).findAll('button').at(-1)!
    expect(save(false).attributes('disabled')).toBeUndefined()
    expect(save(true).attributes('disabled')).toBeDefined()
  })
})

describe('Create Batch', () => {
  beforeEach(() => vi.clearAllMocks())

  const page = async () => {
    const wrapper = mount(NewBatchPage, { global: { stubs: { InventoryAvailabilityCheck: true } } })
    await flushPromises()
    await wrapper.get('form select[aria-hidden="true"]').setValue('1')
    await flushPromises()
    return wrapper
  }

  it('makes one batch', async () => {
    const { request, answer } = slow()
    createBatchFromForm.mockImplementation(request)
    const wrapper = await page()
    await wrapper.get('form').trigger('submit')
    await wrapper.get('form').trigger('submit')
    expect(createBatchFromForm).toHaveBeenCalledTimes(1)
    expect(wrapper.get('button[type="submit"]').attributes('disabled')).toBeDefined()

    answer({ id: 7 })
    await flushPromises()
    expect(push).toHaveBeenCalledExactlyOnceWith('/batches/7')
  })

  it('says why there is none, and can be pressed again', async () => {
    createBatchFromForm.mockRejectedValueOnce(new Error('The server did not answer'))
    const wrapper = await page()
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="new-batch-problem"]').text()).toBe('The server did not answer')
    expect(push).not.toHaveBeenCalled()

    createBatchFromForm.mockResolvedValueOnce({ id: 8 })
    await wrapper.get('form').trigger('submit')
    await flushPromises()
    expect(push).toHaveBeenCalledWith('/batches/8')
    expect(wrapper.find('[data-testid="new-batch-problem"]').exists()).toBe(false)
  })
})
