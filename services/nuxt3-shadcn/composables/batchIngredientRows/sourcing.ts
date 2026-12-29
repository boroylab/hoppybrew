/**
 * The supplier products linked to the planning rows: the batch's saved links,
 * and the pairing dialog linking or unlinking one. The link decides what is on
 * hand, so the stock is read again after a change. Moved out of
 * `useBatchIngredientRows.ts` (#66).
 */
import type { BatchStockKind } from '@/composables/inventoryLedger/types'
import { tx } from '@/lib/translate'
import { failureReason, type IngredientRowsContext } from './types'
import type { stockLookup } from './stock'

export function supplierLinks(
  { batch, inventoryLedger, amounts, fermentablesData, hopsData, miscsData }: IngredientRowsContext,
  applyStock: ReturnType<typeof stockLookup>['applyStock'],
  fetchStockSnapshot: () => Promise<void>
) {
  function applyStockToRows() {
    applyStock('fermentable', fermentablesData.value)
    applyStock('hop', hopsData.value)
    applyStock('misc', miscsData.value)
  }

  function applySourcingFromBatch() {
    const sourcing = batch.value?.ingredient_sourcing || {}
    const fermBucket: Record<string, number> = sourcing.fermentable || {}
    const hopBucket:  Record<string, number> = sourcing.hop || {}
    const miscBucket: Record<string, number> = sourcing.misc || {}
    fermentablesData.value.forEach(f => {
      if (fermBucket[f.name]) f.supplierProductId = fermBucket[f.name]
    })
    hopsData.value.forEach(h => {
      if (hopBucket[h.name]) h.supplierProductId = hopBucket[h.name]
    })
    miscsData.value.forEach(m => {
      if (miscBucket[m.name]) m.supplierProductId = miscBucket[m.name]
    })
    applyStockToRows()
  }

  /** Read the stock again and show it: after a link, or a brew that took some. */
  async function refreshStock() {
    await fetchStockSnapshot()
    applyStockToRows()
  }

  async function setLink(type: string, name: string, productId: number | undefined) {
    const rows =
      type === 'fermentable' ? fermentablesData.value
      : type === 'hop' ? hopsData.value
      : type === 'misc' ? miscsData.value
      : []
    const row = rows.find((r) => r.name === name)
    if (!row) return
    row.supplierProductId = productId
    await refreshStock()
  }

  // The pairing dialog saved a link (or a new one) on the batch.
  const linkSupplierProduct = (type: string, name: string, productId: number) =>
    setLink(type, name, productId)

  // The pairing dialog removed the link.
  const unlinkSupplierProduct = (type: string, name: string) => setLink(type, name, undefined)

  /** The brewer says which stock an ingredient is, or that it is not that one (#250). */
  async function chooseStock(kind: BatchStockKind, name: string, stockItemId: number | null) {
    const id = batch.value?.id
    if (id == null) return
    try {
      await inventoryLedger.chooseBatchStock(id, kind, name, stockItemId)
    } catch (error) {
      amounts.toast.error(tx('The stock for {0} was not saved{1}', [name, failureReason(error)]))
      return
    }
    await refreshStock()
  }

  return { applySourcingFromBatch, refreshStock, linkSupplierProduct, unlinkSupplierProduct, chooseStock }
}
