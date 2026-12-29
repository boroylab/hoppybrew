/**
 * Pure helpers for the product view page (pages/products/[id]/index.vue): the
 * alias list, whether a product's details need a refresh,
 * what the shopping list can take of it, the linked-inventory summary and the
 * date format.
 *
 * Extracted from pages/products/[id]/index.vue (#66).
 */
import type { CatalogueOffer, CatalogueProduct } from '~/composables/useSupplierProducts'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { convertUnits } from '~/composables/supplierCost'
import { packSize, packText } from '~/lib/cataloguePrice'
import { formatDateTime } from '~/lib/dates'
import { tx } from '~/lib/translate'

/** The product's own aliases (`product_data.aliases`), trimmed, blanks dropped. */
export function editableProductAliases(value: SupplierProduct | null): string[] {
  const raw = (value as { product_data?: { aliases?: unknown } } | null)?.product_data?.aliases
  if (!Array.isArray(raw)) return []
  return raw
    .filter((a): a is string => typeof a === 'string')
    .map((a) => a.trim())
    .filter(Boolean)
}

/**
 * `current` with the comma-separated aliases in `input` added: trimmed, a
 * case-insensitive duplicate skipped, sorted. `current` itself is not changed.
 */
export function mergeProductAliases(current: string[], input: string): string[] {
  const candidates = input
    .split(',')
    .map((a) => a.trim())
    .filter(Boolean)

  const existing = new Set(current.map((a) => a.toLowerCase()))
  const next = [...current]

  for (const alias of candidates) {
    const normalized = alias.toLowerCase()
    if (existing.has(normalized)) continue
    existing.add(normalized)
    next.push(alias)
  }

  return next.sort((a, b) => a.localeCompare(b))
}

/** True for a description with Czech letters (one that still needs translating). */
export function looksCzech(text?: string | null): boolean {
  if (!text) return false
  return /[ěščřžýáíéůúňďť]/i.test(text)
}

/** True for no image, an inline data image, an SVG or a shop's placeholder. */
export function isBadImageUrl(url?: string | null): boolean {
  if (!url) return true
  const u = String(url).trim().toLowerCase()
  if (!u) return true
  if (u.includes('data:image') || u.startsWith('data:')) return true
  if (u.endsWith('.svg')) return true
  if (u.includes('woocommerce-placeholder') || u.includes('placeholder')) return true
  return false
}

/**
 * Whether the page should ask the server to re-read the product page once:
 * image, description or package size missing, a bad image, or a Czech
 * description.
 */
export function productNeedsDetailRefresh(data: SupplierProduct): boolean {
  const missingDetails = !data.image_url || !data.description || !data.package_size
  return missingDetails || isBadImageUrl(data.image_url) || looksCzech(data.description)
}

/** What the summary reads of a linked inventory item (a ledger StockItem). */
export interface PackToAdd {
  /** "5" for the listing's own pack, "5/250 g" for another size on its page. */
  id: string
  listingId: number
  /** The other size; null: the listing's own pack. */
  pack: { amount: number; unit: 'g' | 'ml' } | null
  label: string
}

/** A size of its own on the list: not a listing's main pack, and known by weight or volume. */
function otherPack(offer: CatalogueOffer): PackToAdd['pack'] {
  const size = offer.main ? null : packSize(offer.pack)
  return size && size.unit !== 'pcs' ? { amount: size.amount, unit: size.unit } : null
}

export const packId = (offer: CatalogueOffer) => {
  const pack = otherPack(offer)
  return pack ? `${offer.listing_id}/${pack.amount} ${pack.unit}` : String(offer.listing_id)
}

/**
 * What the shopping list can take of a product (#416): one line per pack a
 * shop sells, with that pack's own price, the best first. A pack that is sold
 * without a size cannot be told apart on the list, so it has no line.
 */
export function packsToAdd(catalogue: CatalogueProduct, asked: (offer: CatalogueOffer) => string): PackToAdd[] {
  const names = new Map(catalogue.listings.map((one) => [one.listing_id, one]))
  const wanted = (id: number) => !names.get(id)?.gone || id === catalogue.listing_id
  const own = new Map(catalogue.offers.filter((offer) => offer.main).map((offer) => [offer.listing_id, packText(offer.pack)]))
  const found = new Map<string, PackToAdd>()
  for (const offer of catalogue.offers) {
    const pack = otherPack(offer)
    const id = packId(offer)
    if (found.has(id) || !wanted(offer.listing_id) || !(offer.main || pack)) continue
    if (pack && own.get(offer.listing_id) === packText(offer.pack)) continue
    const what = pack ? `${catalogue.title} ${packText(offer.pack)}` : names.get(offer.listing_id)?.name ?? offer.name
    found.set(id, { id, listingId: offer.listing_id, pack, label: [offer.shop, asked(offer), what].join(' · ') })
  }
  for (const one of catalogue.listings) {
    const id = String(one.listing_id)
    if (found.has(id) || !wanted(one.listing_id)) continue
    found.set(id, { id, listingId: one.listing_id, pack: null, label: [one.shop, tx('No price'), one.name].join(' · ') })
  }
  return [...found.values()]
}

export interface ProductStockFigures {
  current_stock?: number | string | null
  current_stock_unit?: string | null
  default_unit?: string | null
  nearest_expiry?: string | null
}

/**
 * What is on hand and the nearest expiry across the linked items, or null when
 * there are none. Amounts are added in the first item's unit; what cannot be
 * converted (packs beside grams) stands on its own.
 */
export function linkedInventorySummary(items: ProductStockFigures[]) {
  if (!items.length) return null
  const totals: Array<{ quantity: number; unit: string }> = []
  for (const item of items) {
    const quantity = Number(item.current_stock) || 0
    const unit = item.current_stock_unit || item.default_unit || totals[0]?.unit || ''
    const same = totals.find((one) => convertUnits(1, unit, one.unit) !== null)
    if (same) same.quantity += convertUnits(quantity, unit, same.unit) ?? 0
    else totals.push({ quantity, unit })
  }
  const nearestExpiry = items
    .map((i) => i.nearest_expiry)
    .filter(Boolean)
    .sort((a, b) => new Date(a as string).getTime() - new Date(b as string).getTime())[0]
  return { totals, nearestExpiry }
}

export interface PriceRecord {
  price: number
  currency: string
  recorded_at: string
}

/** A date and time in the app's one format (lib/dates), or "N/A". */
export const formatProductDate = (dateStr: string | undefined) => {
  return formatDateTime(dateStr, { empty: 'N/A' })
}
