/**
 * What the shopping list does to its items (#66): add one, move one along
 * wanted → ordered → shipped → received through its dialog, delete one, and
 * order the selected wanted items together.
 *
 * Extracted from pages/inventory/shopping-list/index.vue with the requests,
 * the reloads after each and the toasts unchanged; the bulk order has since
 * learned to retry only what failed (#581). The dialogs' open state
 * and forms live here, so the page owns them; the dialogs are components the
 * page binds to them.
 */
import { ref, type Ref } from 'vue'
import type {
  MarkAsOrderedInput,
  MarkAsShippedInput,
  ReceiveOrderInput,
  WantedItem,
  useInventoryLedger,
} from '~/composables/useInventoryLedger'
import {
  bulkOrderBody,
  bulkOrderFormFor,
  bulkOrderOutcome,
  itemsMarkedOrdered,
  emptyNewWantedItem,
  emptyOrderForm,
  emptyReceiveForm,
  emptyShipForm,
  newWantedItemBody,
  orderFormFor,
  receiveFormFor,
  shipFormFor,
  wantedItemName,
  type BulkOrderFailure,
  type BulkOrderForm,
  type NewWantedItemForm,
  type ShoppingListProduct,
} from '@/composables/shoppingList'
import { receiveBody } from '@/composables/receiveCost'
import { stillToCome } from '@/composables/receiveRest'
import { useOneAtATime } from '@/composables/useOneAtATime'
import { errorMessage } from '@/lib/errors'
import { isNonStockLine } from '@/composables/orderDetail'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'

export type ShoppingListToast = {
  success: (message: string) => void
  error: (message: string) => void
}

export interface ShoppingListActionsOptions {
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  toast: ShoppingListToast | undefined
  loadItems: () => Promise<void>
  selectedWantedItems: Ref<WantedItem[]>
  clearSelection: () => void
  deselect: (ids: number[]) => void
  /**
   * The row's catalogue product, so Receive pre-fills a row counted in packs
   * in the product's unit (#595).
   */
  productFor?: (item: WantedItem) => ShoppingListProduct | undefined
}

export function useShoppingListActions(o: ShoppingListActionsOptions) {
  const { inventoryLedger } = o

  const { busy: saving, once } = useOneAtATime()
  const showAddDialog = ref(false)
  const showOrderDialog = ref(false)
  const showShipDialog = ref(false)
  const showReceiveDialog = ref(false)
  const showBulkOrderDialog = ref(false)
  const selectedItem = ref<WantedItem | null>(null)

  const newItem = ref<NewWantedItemForm>(emptyNewWantedItem())
  const orderForm = ref<MarkAsOrderedInput>(emptyOrderForm())
  const shipForm = ref<MarkAsShippedInput>(emptyShipForm())
  const receiveForm = ref<ReceiveOrderInput>(emptyReceiveForm())
  const bulkOrderForm = ref<BulkOrderForm>({ supplier_id: 0, order_reference: '', notes: '' })
  const bulkOrderFailures = ref<BulkOrderFailure[]>([])

  const handleAddItem = once(async () => {
    try {
      await inventoryLedger.addToShoppingList(newWantedItemBody(newItem.value))
      showAddDialog.value = false
      newItem.value = emptyNewWantedItem()
      await o.loadItems()
      o.toast?.success(tx('Item added to shopping list'))
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to add item')))
    }
  })

  const openOrderDialog = (item: WantedItem) => {
    selectedItem.value = item
    orderForm.value = orderFormFor(item)
    showOrderDialog.value = true
  }

  const handleMarkOrdered = once(async () => {
    if (!selectedItem.value || !orderForm.value.supplier_id) return
    try {
      await inventoryLedger.markAsOrdered(selectedItem.value.id, orderForm.value)
      showOrderDialog.value = false
      await o.loadItems()
      o.toast?.success(tx('Marked as ordered'))
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to mark as ordered')))
    }
  })

  const openShipDialog = (item: WantedItem) => {
    selectedItem.value = item
    shipForm.value = shipFormFor(item)
    showShipDialog.value = true
  }

  const handleMarkShipped = once(async () => {
    if (!selectedItem.value) return
    try {
      await inventoryLedger.markAsShipped(selectedItem.value.id, shipForm.value)
      showShipDialog.value = false
      await o.loadItems()
      o.toast?.success(tx('Marked as shipped'))
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to mark as shipped')))
    }
  })

  // A shipping, fee, discount or refund line is not goods (#701.2): Receive
  // marks it received with no stock item, as the order page does (#715.3),
  // rather than open the form that made an "other" stock item of it.
  const markLineReceived = once(async (item: WantedItem) => {
    try {
      await inventoryLedger.receiveWithoutStock(item.id)
      await o.loadItems()
      o.toast?.success(tx('{0} marked received', [wantedItemName(item)]))
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to receive order')))
    }
  })

  const openReceiveDialog = (item: WantedItem): Promise<void> | void => {
    if (isNonStockLine(item)) return markLineReceived(item)
    selectedItem.value = item
    receiveForm.value = receiveFormFor(item, o.productFor?.(item))
    showReceiveDialog.value = true
  }

  const handleReceiveOrder = once(async () => {
    if (!selectedItem.value) return
    try {
      const answer = await inventoryLedger.receiveOrder(selectedItem.value.id, receiveBody(selectedItem.value, receiveForm.value))
      showReceiveDialog.value = false
      await o.loadItems()
      o.toast?.success(stillToCome(answer?.rest) ?? tx('Order received and inventory updated'))
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to receive order')))
    }
  })

  const handleDelete = async (item: WantedItem) => {
    const sure = await askFirst({
      title: tx('Remove {0} from the shopping list?', [wantedItemName(item)]),
      description: tx('Your stock does not change. This cannot be undone.'),
      confirmLabel: tx('Remove from the list'),
    })
    if (sure) await deleteItem(item)
  }

  const deleteItem = once(async (item: WantedItem) => {
    try {
      await inventoryLedger.deleteWantedItem(item.id)
      await o.loadItems()
      o.toast?.success(tx('Item removed'))
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to delete item')))
    }
  })

  const openBulkOrderDialog = () => {
    bulkOrderForm.value = bulkOrderFormFor(o.selectedWantedItems.value)
    bulkOrderFailures.value = []
    showBulkOrderDialog.value = true
  }

  /**
   * Mark every selected wanted item as ordered (#581).
   *
   * Each item is its own request, so some can succeed while others fail. The
   * ones that succeeded -- or answered 409, already past "wanted" -- are
   * unticked, so Mark as Ordered again sends only the ones that failed; the
   * dialog stays open and lists those with the API's reason. The count in
   * the toast is taken before the selection changes (it read 0 before).
   */
  const handleBulkOrder = once(async () => {
    if (!bulkOrderForm.value.supplier_id) return
    const items = [...o.selectedWantedItems.value]
    const body = bulkOrderBody(bulkOrderForm.value)
    const results = await Promise.allSettled(items.map((item) => inventoryLedger.markAsOrdered(item.id, body)))
    const { doneIds, failures } = bulkOrderOutcome(items, results)

    o.deselect(doneIds)
    bulkOrderFailures.value = failures
    try {
      await o.loadItems()
    } catch (e) {
      o.toast?.error(errorMessage(e, tx('Failed to reload the shopping list')))
    }

    if (failures.length === 0) {
      showBulkOrderDialog.value = false
      o.clearSelection()
      o.toast?.success(itemsMarkedOrdered(doneIds.length))
      return
    }
    if (doneIds.length > 0) o.toast?.success(itemsMarkedOrdered(doneIds.length))
    const reasons = failures.map((f) => `${f.name}: ${f.reason}`).join('; ')
    o.toast?.error(tx('{0} of {1} not ordered. {2}', [failures.length, items.length, reasons]))
  })

  return {
    saving,
    showAddDialog,
    showOrderDialog,
    showShipDialog,
    showReceiveDialog,
    showBulkOrderDialog,
    selectedItem,
    newItem,
    orderForm,
    shipForm,
    receiveForm,
    bulkOrderForm,
    bulkOrderFailures,
    handleAddItem,
    openOrderDialog,
    handleMarkOrdered,
    openShipDialog,
    handleMarkShipped,
    openReceiveDialog,
    handleReceiveOrder,
    handleDelete,
    openBulkOrderDialog,
    handleBulkOrder,
  }
}
