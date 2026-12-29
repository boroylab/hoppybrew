/**
 * Putting stock right (#274): edit an item, its unit with it, and correct or
 * remove a purchase that was entered wrong. For Manage Inventory and for the
 * item's own page, which draw the dialogs.
 */
import { ref } from 'vue'
import type { InventoryToast } from '@/composables/useInventoryItemActions'
import type {
  PurchaseTransactionInput,
  StockItem,
  StockTransaction,
  useInventoryLedger,
} from '@/composables/useInventoryLedger'
import { calendarDay } from '@/composables/calendarDay'
import { emptyPurchaseForm, formatStockQuantity } from '@/composables/inventoryManage'
import { itemFormFor, itemUpdateFrom, type StockItemForm } from '@/composables/stockItemEdit'
import { convertUnits } from '@/composables/supplierCost'
import { useOneAtATime } from '@/composables/useOneAtATime'
import { errorMessage } from '@/lib/errors'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'
import { useUnsavedForm } from '@/lib/unsavedForms'

export interface StockCorrectionsOptions {
  inventoryLedger: ReturnType<typeof useInventoryLedger>
  toast: InventoryToast | undefined
  /** Read again what the page shows. */
  reload: () => Promise<unknown>
}

/** The Correct dialog starts from the purchase as it is, in what was paid. */
export const correctionFormFor = (bought: StockTransaction): PurchaseTransactionInput => {
  const price = bought.original_unit_cost ?? bought.unit_cost
  return {
    ...emptyPurchaseForm(),
    stock_item_id: bought.stock_item_id,
    quantity: bought.quantity,
    unit: bought.unit,
    unit_cost: price === null || price === undefined ? ('' as unknown as number) : Number(price),
    currency: bought.currency || 'EUR',
    supplier_id: bought.supplier_id ?? undefined,
    supplier_name: bought.supplier_name ?? '',
    lot_number: bought.lot_number ?? '',
    expiry_date: bought.expiry_date ?? '',
    manufacture_date: bought.manufacture_date ?? '',
    order_reference: bought.order_reference ?? '',
    transaction_date: calendarDay(bought.transaction_date) ?? '',
    notes: bought.notes ?? '',
  }
}

/** The item's stock once the purchase says `quantity` of `unit`; null when that cannot be counted. */
export function stockAfter(item: StockItem, bought: StockTransaction, quantity: number, unit: string): number | null {
  const now = convertUnits(Number(quantity), unit, item.default_unit)
  if (now === null || !Number.isFinite(now)) return null
  return Number(((item.current_stock ?? 0) - bought.quantity + now).toFixed(6))
}

export function useStockCorrections(o: StockCorrectionsOptions) {
  const { inventoryLedger, toast } = o
  const { busy: correcting, once } = useOneAtATime()

  const showEditDialog = ref(false)
  const editedItem = ref<StockItem | null>(null)
  const editForm = ref<StockItemForm | null>(null)

  const showCorrectDialog = ref(false)
  const correctedItem = ref<StockItem | null>(null)
  const correctedPurchase = ref<StockTransaction | null>(null)
  const correctForm = ref<PurchaseTransactionInput>(emptyPurchaseForm())
  let shownForm = emptyPurchaseForm()

  useUnsavedForm(() => editForm.value, () => showEditDialog.value)
  useUnsavedForm(() => correctForm.value, () => showCorrectDialog.value)

  const openEditDialog = (item: StockItem) => {
    editedItem.value = item
    editForm.value = itemFormFor(item)
    showEditDialog.value = true
  }

  const handleSaveItem = once(async () => {
    const item = editedItem.value
    if (!item || !editForm.value) return
    try {
      await inventoryLedger.updateStockItem(item.id, itemUpdateFrom(item, editForm.value))
      showEditDialog.value = false
      await o.reload()
      toast?.success(tx('Item saved'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to save the item')))
    }
  })

  /** The item as it is now: the list may have been read before a purchase or a brew. */
  const itemOf = async (bought: StockTransaction): Promise<StockItem | null> => {
    try {
      return await inventoryLedger.fetchStockItem(bought.stock_item_id)
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to load inventory item')))
      return null
    }
  }

  const openCorrectDialog = async (bought: StockTransaction) => {
    const item = await itemOf(bought)
    if (!item) return
    correctedItem.value = item
    correctedPurchase.value = bought
    correctForm.value = correctionFormFor(bought)
    shownForm = correctionFormFor(bought)
    showCorrectDialog.value = true
  }

  const handleCorrectPurchase = once(async () => {
    const bought = correctedPurchase.value
    if (!bought) return
    try {
      await inventoryLedger.correctPurchase(bought.id, shownForm, correctForm.value)
      showCorrectDialog.value = false
      await o.reload()
      toast?.success(tx('Purchase corrected'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to correct the purchase')))
    }
  })

  const handleRemovePurchase = async (bought: StockTransaction) => {
    const item = await itemOf(bought)
    if (!item) return
    const left = stockAfter(item, bought, 0, item.default_unit)
    const sure = await askFirst({
      title: tx('Remove this purchase of {0}?', [formatStockQuantity(bought.quantity, bought.unit)]),
      description: tx('Your stock of {0} goes from {1} to {2}.', [
        item.name,
        formatStockQuantity(item.current_stock ?? 0, item.default_unit),
        formatStockQuantity(left ?? 0, item.default_unit),
      ]),
      confirmLabel: tx('Remove purchase'),
    })
    if (sure) await removePurchase(bought)
  }

  const removePurchase = once(async (bought: StockTransaction) => {
    try {
      await inventoryLedger.removePurchase(bought.id)
      await o.reload()
      toast?.success(tx('Purchase removed'))
    } catch (e) {
      toast?.error(errorMessage(e, tx('Failed to remove the purchase')))
    }
  })

  return {
    correcting,
    showEditDialog,
    editedItem,
    editForm,
    openEditDialog,
    handleSaveItem,
    showCorrectDialog,
    correctedItem,
    correctedPurchase,
    correctForm,
    openCorrectDialog,
    handleCorrectPurchase,
    handleRemovePurchase,
  }
}
