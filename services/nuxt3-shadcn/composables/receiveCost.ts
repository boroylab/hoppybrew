/**
 * What the unit cost typed on receiving means beside the order's own price.
 *
 * The stock costs what is typed here; Orders and Spending read the order line.
 * So the page says when the two differ, and a line without a price gets the
 * one that was typed -- but not the app's own estimate, which nobody paid.
 */
import type { ReceiveOrderInput, WantedItem } from '~/composables/useInventoryLedger'
import { formatMoney, rowPriceWithVat } from '~/composables/orderTotals'
import { missingText } from '~/composables/receiveRest'
import { receiveCostFor, receiveFormFor } from '~/composables/shoppingList'
import { tx } from '@/lib/translate'

/** The unit cost is the brewer's, not the estimate the form opened with. */
export const costWasTyped = (item: WantedItem, form: ReceiveOrderInput): boolean =>
  Number(form.unit_cost) > 0 &&
  Number(form.unit_cost) !== receiveFormFor(item, item.linked_product ?? undefined).unit_cost

/** What is sent: the form, and that its price is what was paid. */
export const receiveBody = (item: WantedItem, form: ReceiveOrderInput): ReceiveOrderInput =>
  rowPriceWithVat(item) === null && costWasTyped(item, form) ? { ...form, price_paid: true } : form

/** What to say under the unit cost; '' when it is simply the order's price. */
export function receiveCostNote(item: WantedItem | null | undefined, form: ReceiveOrderInput): string {
  if (!item) return ''
  const total = Number(form.received_quantity) * Number(form.unit_cost)
  const ordered = rowPriceWithVat(item)
  if (ordered !== null) {
    return !(total >= 0) || missingText(item, form) || Math.abs(total - ordered) < 0.01
      ? ''
      : tx("This comes to {0}, and the order says {1}. Spending keeps the order's price.", [formatMoney(total), formatMoney(ordered)])
  }
  if (total > 0 && costWasTyped(item, form)) {
    return tx('The order has no price, so Spending counts {0} for this line.', [formatMoney(total)])
  }
  return receiveCostFor(item, item.linked_product).estimated
    ? tx("Estimated from the shop's price. Correct it when the invoice says otherwise.")
    : ''
}
