/**
 * A shopping-list line behind a planning row: which batch it was put there
 * for, and the question before the page deletes or changes one that is
 * ordered already or is another batch's (#343).
 *
 * The rows find their lines by the ingredient's name, so the line on a card
 * can be another batch's. A line knows its batch only by its `reason`.
 */
import type { WantedItem } from '@/composables/inventoryLedger/types'
import { shownQuantity } from '@/composables/batchStockList'
import { rowPriceWithVat } from '@/composables/orderTotals'
import { askFirst } from '@/lib/askFirst'
import { shownMoney } from '@/lib/numbers'
import { tx } from '@/lib/translate'
import type { IngredientRowsBatch } from './types'

const PLANNING = 'Batch planning - '

/** The `reason` of a line put on the list from this batch's planning page.
 * With the batch's number: many batches have one name. */
export function planningReason(batch: IngredientRowsBatch | null | undefined): string {
  const number = batch?.batch_number ? ` (#${batch.batch_number})` : ''
  return `${PLANNING}${batch?.batch_name || 'Unnamed batch'}${number}`
}

/** The other batch a line was put on the list for; null for this one, or when it does not say. */
export function otherBatchOf(
  line: Pick<WantedItem, 'reason'>,
  batch: IngredientRowsBatch | null | undefined
): string | null {
  const reason = line.reason ?? ''
  if (!reason.startsWith(PLANNING)) return null
  // Lines from before the number was written have only the name.
  const own = [planningReason(batch), planningReason({ batch_name: batch?.batch_name })]
  return own.includes(reason) ? null : reason.slice(PLANNING.length)
}

/** "You ordered 100 g for €8.40. It is in order STOCK-1. It is for Alfa, not for this batch." */
function facts(line: WantedItem, other: string | null): string[] {
  const amount = `${shownQuantity(Number(line.quantity) || 0)} ${line.unit ?? ''}`.trim()
  const price = rowPriceWithVat(line)
  const said: string[] = []
  if (line.status !== 'wanted') {
    said.push(price
      ? tx('You ordered {0} for {1}.', [amount, shownMoney(price)])
      : tx('You ordered {0}.', [amount]))
    if (line.order_reference) said.push(tx('It is in order {0}.', [line.order_reference]))
  }
  if (other) said.push(tx('It is for {0}, not for this batch.', [other]))
  return said
}

/** Whether to take `line` off: asked when it is ordered, or another batch's. */
export async function sureToRemove(line: WantedItem, name: string, batch: IngredientRowsBatch | null | undefined) {
  const other = otherBatchOf(line, batch)
  if (line.status !== 'wanted') {
    return askFirst({
      title: tx('Delete {0} from what you ordered?', [name]),
      description: [
        ...facts(line, other),
        tx('Its price goes too, and you cannot receive it when it arrives. This cannot be undone.'),
      ].join(' '),
      confirmLabel: tx('Delete the ordered line'),
    })
  }
  if (!other) return true
  return askFirst({
    title: tx('Remove {0} from the shopping list?', [name]),
    description: [...facts(line, other), tx('This cannot be undone.')].join(' '),
    confirmLabel: tx('Remove from the list'),
  })
}

/** Whether to write `quantity` on `line`: asked when it is ordered, or another batch's. */
export async function sureToChange(
  line: WantedItem, name: string, quantity: string, batch: IngredientRowsBatch | null | undefined
) {
  const other = otherBatchOf(line, batch)
  if (line.status === 'wanted' && !other) return true
  return askFirst({
    title: tx('Change the amount of {0} to {1}?', [name, quantity]),
    description: [...facts(line, other), tx('Only the amount changes, not the price.')].join(' '),
    confirmLabel: tx('Change the amount'),
    destructive: false,
  })
}
