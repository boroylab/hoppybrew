/**
 * A catalogue price as it is read first (#416): what 100 g or a kilogram
 * costs when the shops sell different packs of it, else what the pack costs.
 * In the currency the brewer reads prices in.
 */
import { useCurrency } from '@/composables/useCurrency'
import type { CataloguePrice } from '@/composables/useSupplierProducts'
import { perText } from '@/lib/cataloguePrice'

export function useCataloguePrice() {
  const { formatPrice, formatPriceWithOriginal } = useCurrency()

  const compared = (price: CataloguePrice): { amount: string; per: string } =>
    price.per && price.per_eur !== null
      ? { amount: formatPrice(price.per_eur, 'EUR'), per: perText(price.per) }
      : { amount: formatPrice(price.price, price.currency), per: '' }

  /** What the shop asks for the pack itself. */
  const asked = (price: CataloguePrice) => formatPriceWithOriginal(price.price, price.currency)

  return { compared, asked }
}
