/**
 * Plain helpers for the Product Catalog page (pages/products/index.vue):
 * category icons, tooltips, the unit price, search, and the CSV rows.
 *
 * Extracted from the page (#66) unchanged, so the table, the grid and the
 * composables share one copy and it can be tested without mounting anything.
 * Nothing here holds state or makes a request.
 */
import { onRefused, refusalWords } from '@/composables/useApi'
import { toCsv } from '@/lib/csv'
import { pricePerUnitOf } from '@/composables/supplierCost'
import { unitPriceOf } from '@/composables/useSupplierCatalog'
import type { ScrapingSupplier, SupplierProduct } from '~/composables/useSupplierScraper'
import { tx } from '@/lib/translate'

// These two screens say what the status means, not the server's sentence.
export const refusedAsStatus = onRefused((error): never => {
  throw new Error(refusalWords(error.status))
})

const PER: Record<string, { unit: string; times: number }> = {
  g: { unit: '/kg', times: 1000 },
  ml: { unit: '/l', times: 1000 },
  pcs: { unit: '/pcs', times: 1 },
}

/**
 * Price per kilogram, litre or piece, whichever the product is sold by,
 * converted to the display currency by `formatPrice`. A dash when its size is
 * not known.
 */
export const productUnitPrice = (
  product: SupplierProduct,
  formatPrice: (price?: number | null, originalCurrency?: string) => string
): { price: number | null; unit: string; display: string } => {
  const one = unitPriceOf({ ...product, id: product.id ?? 0 })
  if (!one?.value) return { price: null, unit: '', display: '-' }
  const { unit, times } = PER[one.unit]
  const price = one.value * times
  return { price, unit, display: `${formatPrice(price, product.currency || 'EUR')}${unit}` }
}

/** The size of one pack: as the shop writes it, else as it is stored. */
export const productPackageSize = (product: SupplierProduct): string | null => {
  const written = String(product.package_size ?? '').trim()
  if (written) return /[\d.,]$/.test(written) ? `${written} ${product.package_unit ?? ''}`.trim() : written
  if (!product.package_size_value) return null
  return `${product.package_size_value} ${pricePerUnitOf(product).unit ?? ''}`.trim()
}

/**
 * The category the scrapers store malts under, and so the one the Malts card
 * filters by (#528): the scrapers store every malt as "fermentable", and no
 * product as "malt".
 */
export const PRODUCT_MALT_CATEGORY = 'fermentable'

/**
 * Singular, lower-case category, so "Hops" and "hop" filter alike. A malt is
 * a fermentable: the Add Product form used to save "malt" while the scrapers
 * save "fermentable", so both read as `PRODUCT_MALT_CATEGORY` (#528).
 */
export const normalizeProductCategory = (category: string | undefined): string => {
  const c = (category || '').toLowerCase().trim()
  const map: Record<string, string> = {
    hops: 'hop',
    hop: 'hop',
    malts: PRODUCT_MALT_CATEGORY,
    malt: PRODUCT_MALT_CATEGORY,
    grain: PRODUCT_MALT_CATEGORY,
    grains: PRODUCT_MALT_CATEGORY,
    yeasts: 'yeast',
    yeast: 'yeast',
    miscs: 'misc',
    misc: 'misc',
    fermentables: PRODUCT_MALT_CATEGORY,
    fermentable: PRODUCT_MALT_CATEGORY,
  }
  return map[c] || c
}

/** The supplier's name, or "Unknown". */
export const supplierNameFor = (suppliers: ScrapingSupplier[], supplierId: number) => {
  return suppliers.find((s) => s.id === supplierId)?.name || tx('Unknown')
}

const CSV_HEADERS = ['ID', 'Name', 'Manufacturer', 'Category', 'Price', 'Currency', 'In Stock', 'Supplier', 'Match Status', 'Product URL']

/**
 * The catalogue CSV the Export buttons download, through `toCsv` (#550): a
 * price of 0 is `0` (`p.price || ''` wrote it as nothing, the same as no
 * price), a missing value is an empty field, and every field -- category,
 * supplier and URL included -- is quoted when it holds a comma, a quote or a
 * line break. Only name and manufacturer used to be, so "Malt, base" as a
 * category shifted every column after it.
 */
export function productsToCsv(
  products: SupplierProduct[],
  supplierName: (supplierId: number) => string
): string {
  const rows = products.map((p) => [
    p.id,
    p.name,
    p.manufacturer,
    p.category,
    // The server sends a price as text, "12.50".
    p.price == null ? null : Number(p.price),
    p.currency || 'EUR',
    p.in_stock ? 'Yes' : 'No',
    supplierName(p.supplier_id),
    p.match_status || 'pending',
    p.product_url,
  ])
  return toCsv([CSV_HEADERS, ...rows])
}

/** Hand the browser a CSV file to save. */
export function downloadCsv(csvContent: string, filename: string) {
  // With a byte order mark, or Excel garbles accented letters.
  const blob = new Blob(['\uFEFF' + csvContent], { type: 'text/csv;charset=utf-8;' })
  const link = document.createElement('a')
  link.href = URL.createObjectURL(blob)
  link.download = filename
  link.click()
}
