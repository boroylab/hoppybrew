/**
 * The question asked before a batch is deleted (#497), and what it says about
 * the ingredients that were taken from stock for it (#238).
 *
 * The batch page and the batch list ask it in one dialog
 * (components/batch/BatchDeleteDialog.vue), so they cannot delete differently.
 *
 * The batch is named the way the archive confirmation names it
 * (`batchIdentity`): imported batches are often all called "Batch", and
 * `Delete "Batch"?` does not say which one is about to go.
 *
 * A batch that is fermenting right now gets a louder question. It is the one
 * state where the beer is in a vessel collecting readings, so a delete is far
 * more likely to be a slip in the menu than a tidy-up.
 */
import { batchIdentity } from '@/composables/useBatchLabel'
import type { Batch } from '@/composables/useBatches'
import type { BatchStockLine } from '@/composables/inventoryLedger/types'
import { tx } from '@/lib/translate'

export interface BatchDeleteQuestion {
  title: string
  description: string
}

export function batchDeleteQuestion(batch: Partial<Batch> | null | undefined): BatchDeleteQuestion {
  const name = batchIdentity(batch)
  return {
    title: tx('Delete {0}?', [name ? `"${name}"` : tx('this batch')]),
    description:
      batch?.status === 'fermenting'
        ? tx('It is fermenting right now. Its readings, notes and tasks are deleted with it, and this cannot be undone.')
        : tx('Its readings, notes and tasks are deleted with it, and this cannot be undone.'),
  }
}

/**
 * What this batch took from stock and can put back. Not what a Brewfather
 * import took: that beer was brewed. Nor a line that was ticked off without a
 * stock item: there is nothing it could go back into.
 */
export const takenFromStock = (lines: BatchStockLine[]): BatchStockLine[] =>
  lines.filter((line) => line.status === 'taken' && !!line.taken?.stock_item_name)

/**
 * Whether the ingredients are probably still there. Only a batch that is still
 * planned has not been brewed: Start Brew Day is what moves it on.
 */
export const suggestsPuttingBack = (batch: Partial<Batch> | null | undefined): boolean =>
  batch?.status === 'planning'
