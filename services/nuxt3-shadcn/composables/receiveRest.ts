/**
 * Less arrived than was ordered (#271): how much is missing, and what the
 * person says about it. 500 g ordered and 200 g received closed the whole
 * line, and the other 300 g were open nowhere.
 */
import type { ReceiveOrderInput, WantedItem } from '~/composables/useInventoryLedger'
import { shownQuantity } from '~/composables/batchStockList'
import { tx } from '@/lib/translate'
import { convertUnits, countsPacks, packageSizeIn, type PricedProduct } from '~/composables/supplierCost'

/** Less than this of the line is a rounding difference, as the server has it. */
const TOLERANCE = 0.001

/** `quantity` of `unit` in `to`, a pack by the size of `product`; null when nobody can tell. */
export function amountIn(
  product: PricedProduct | null | undefined,
  quantity: number,
  unit: string | null | undefined,
  to: string
): number | null {
  const known = convertUnits(quantity, unit, to)
  if (known != null || !product) return known
  if (countsPacks(unit)) {
    const size = packageSizeIn(product, to)
    return size == null ? null : quantity * size
  }
  if (countsPacks(to)) {
    const size = packageSizeIn(product, String(unit))
    return size ? quantity / size : null
  }
  return null
}

/** "300 g" when that much of the line did not arrive; '' when nothing is missing or nobody can tell. */
export function missingText(
  item: Pick<WantedItem, 'quantity' | 'unit' | 'linked_product'> | null | undefined,
  form: Pick<ReceiveOrderInput, 'received_quantity' | 'unit'>
): string {
  const received = Number(form.received_quantity)
  if (!item || !(received > 0)) return ''
  const ordered = amountIn(item.linked_product, Number(item.quantity) || 0, item.unit, form.unit)
  if (!ordered || received >= ordered * (1 - TOLERANCE)) return ''
  return `${shownQuantity(ordered - received)} ${form.unit}`
}

/** The question is open: something is missing and nobody said what is with it. */
export const restUnanswered = (
  item: Parameters<typeof missingText>[0],
  form: ReceiveOrderInput
): boolean => !form.rest && missingText(item, form) !== ''

/** What to say after receiving a part; null when nothing is still to come. */
export const stillToCome = (rest?: Pick<WantedItem, 'quantity' | 'unit'> | null): string | null =>
  rest ? tx('Received. Still to come: {0}', [`${shownQuantity(rest.quantity)} ${rest.unit ?? ''}`.trim()]) : null
