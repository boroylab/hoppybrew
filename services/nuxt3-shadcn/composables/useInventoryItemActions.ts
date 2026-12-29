/**
 * What Manage Inventory does to one stock item: record a purchase, a use or an
 * adjustment (each through its dialog), show its transaction history, take it
 * off the list when it is used up, delete it.
 *
 * Extracted from `pages/inventory/manage.vue` (#66) with the requests, the
 * reloads after each and the toasts unchanged. The dialogs' open state and
 * forms live here; the dialogs themselves are components the page binds to
 * them.
 */
import { ref, type Ref } from 'vue'
import type {
  AdjustmentInput,
  PurchaseTransactionInput,
  StockItem,
  UsageTransactionInput,
  useInventoryLedger,
} from '~/composables/useInventoryLedger'
import type { ScrapingSupplier } from '~/composables/useSupplierScraper'
import {
  adjustFormFor,
  emptyAdjustForm,
  emptyPurchaseForm,
  emptyUsageForm,
  formatStockQuantity,
  purchaseFormFor,
  purchaseFormForNewItem,
  usageFormFor,
} from '@/composables/inventoryManage'
import { ApiError } from '@/composables/useApi'
import { useOneAtATime } from '@/composables/useOneAtATime'
import { useStockHistory } from '@/composables/stockHistory'
import { errorMessage } from '@/lib/errors'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'
import { useUnsavedForm } from '@/lib/unsavedForms'

export type InventoryToast = {
  success: (message: string) => void
  error: (message: string) => void
}

export interface InventoryItemActionsOptions {
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  suppliers: Ref<ScrapingSupplier[]>
  toast: InventoryToast | undefined
  loadItems: () => Promise<void>
  loadDashboard: () => Promise<void>
}

export function useInventoryItemActions(o: InventoryItemActionsOptions) {
  const { inventoryLedger, toast } = o
  const { busy: saving, once } = useOneAtATime()
  const selectedItem = ref<StockItem | null>(null)

  const showPurchaseDialog = ref(false)
  const showUsageDialog = ref(false)
  const showAdjustDialog = ref(false)
  const showTransactionsDialog = ref(false)
  /**
   * The history dialog's own list (#538). It used to load into the History
   * tab's list, so after it had been opened the tab showed that one item.
   */
  const { rows: itemTransactions, more: moreItemTransactions, load: loadHistory, older } =
    useStockHistory(inventoryLedger.fetchTransactions)

  const purchaseForm = ref<PurchaseTransactionInput>(emptyPurchaseForm())
  const usageForm = ref<UsageTransactionInput>(emptyUsageForm())
  const adjustForm = ref<AdjustmentInput>(emptyAdjustForm())

  // Leaving with one of these half filled in asks first (#253).
  useUnsavedForm(() => purchaseForm.value, () => showPurchaseDialog.value)
  useUnsavedForm(() => usageForm.value, () => showUsageDialog.value)
  useUnsavedForm(() => adjustForm.value, () => showAdjustDialog.value)

  /** An item just made from a catalog product: record what was bought. */
  const openPurchaseDialogForItem = (item: StockItem) => {
    selectedItem.value = item
    purchaseForm.value = purchaseFormForNewItem(item, purchaseForm.value, o.suppliers.value)
    showPurchaseDialog.value = true
  }

  // Record purchase
  const openPurchaseDialog = (item: StockItem) => {
    selectedItem.value = item
    purchaseForm.value = purchaseFormFor(item)
    showPurchaseDialog.value = true
  }

  const handleRecordPurchase = once(async () => {
    try {
      await inventoryLedger.recordPurchase(purchaseForm.value)
      showPurchaseDialog.value = false
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Purchase recorded'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to record purchase')))
    }
  })

  // Record usage
  const openUsageDialog = (item: StockItem) => {
    selectedItem.value = item
    usageForm.value = usageFormFor(item)
    showUsageDialog.value = true
  }

  /** More was used than was on hand, perhaps because somebody else used it too: that is said. */
  const usedMessage = async (id: number): Promise<string> => {
    const item = await inventoryLedger.fetchStockItem(id).catch(() => null)
    if (!item || (item.current_stock ?? 0) >= 0) return tx('Usage recorded')
    return tx('Usage recorded. That is more than there was of {0}: it is at {1} now. Set it to what is on the shelf with Adjust.', [
      item.name, formatStockQuantity(item.current_stock, item.current_stock_unit),
    ])
  }

  const handleRecordUsage = once(async () => {
    try {
      await inventoryLedger.recordUsage(usageForm.value)
      showUsageDialog.value = false
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(await usedMessage(usageForm.value.stock_item_id))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to record usage')))
    }
  })

  // Adjust stock
  const openAdjustDialog = (item: StockItem) => {
    selectedItem.value = item
    adjustForm.value = adjustFormFor(item)
    showAdjustDialog.value = true
  }

  /** The stock moved while "Adjust" was open: the dialog shows the new amount, the typed one stays. */
  const showWhatIsOnHandNow = async () => {
    const item = await inventoryLedger.fetchStockItem(adjustForm.value.stock_item_id).catch(() => null)
    if (!item) return
    selectedItem.value = item
    adjustForm.value.expected_quantity = item.current_stock ?? undefined
    await o.loadItems()
  }

  const handleAdjust = once(async () => {
    try {
      await inventoryLedger.recordAdjustment(adjustForm.value)
      showAdjustDialog.value = false
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Inventory adjusted'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to adjust inventory')))
      if (e instanceof ApiError && e.status === 409) await showWhatIsOnHandNow()
    }
  })

  // View item transactions
  const openTransactionsDialog = async (item: StockItem) => {
    selectedItem.value = item
    try {
      await loadHistory(item.id)
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to load the history')))
      return
    }
    showTransactionsDialog.value = true
  }

  const olderItemTransactions = () =>
    older().catch((e) => { toast?.error(errorMessage(e, tx('Failed to load the history'))) })

  // Delete item
  const handleDeleteItem = async (item: StockItem) => {
    const sure = await askFirst({
      title: tx('Delete {0}?', [item.name]),
      description: tx('What you bought and used of it is deleted too. This cannot be undone.'),
      confirmLabel: tx('Delete item'),
    })
    if (sure) await deleteItem(item)
  }

  const deleteItem = once(async (item: StockItem) => {
    try {
      await inventoryLedger.deleteStockItem(item.id)
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(tx('Item deleted'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to delete item')))
    }
  })

  /** Off the list (`listed` false), with its history kept, or back on it. */
  const handleListItem = once(async (item: StockItem, listed: boolean) => {
    try {
      await inventoryLedger.updateStockItem(item.id, { is_active: listed })
      await o.loadItems()
      await o.loadDashboard()
      toast?.success(listed
        ? tx('{0} is back on the list.', [item.name])
        : tx('{0} is off the list. Its history is kept.', [item.name]))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to save the item')))
    }
  })

  return {
    saving,
    selectedItem,
    showPurchaseDialog,
    showUsageDialog,
    showAdjustDialog,
    showTransactionsDialog,
    itemTransactions,
    moreItemTransactions,
    olderItemTransactions,
    purchaseForm,
    usageForm,
    adjustForm,
    openPurchaseDialogForItem,
    openPurchaseDialog,
    handleRecordPurchase,
    openUsageDialog,
    handleRecordUsage,
    openAdjustDialog,
    handleAdjust,
    openTransactionsDialog,
    handleDeleteItem,
    handleListItem,
  }
}
