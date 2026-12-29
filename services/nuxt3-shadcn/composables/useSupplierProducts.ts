/**
 * Supplier products: search, the catalogue, image backfill, and pairing a batch ingredient with a product.
 *
 * Moved out of the product pages, the inventory page and the ingredient
 * pairing dialog (#5) with the requests unchanged. `useSupplierScraper` owns
 * the product list and the scraping jobs; these are the calls the pages used
 * to make by hand.
 *
 * Every function rejects with an `ApiError` (see `useApi.ts`) on a non-2xx
 * answer and with fetch's own error when there is no answer.
 */
import { requestApiJson, sendApiRequest } from '@/composables/useApi'
import type { ProductImageSource } from '@/composables/productImage'
import type { SupplierProduct } from '@/composables/useSupplierScraper'
import type { CataloguePack, PricePer } from '@/lib/cataloguePrice'

/** One page of the catalogue, as `GET /supplier-products` answers (#705). */
export interface ProductCatalogPage {
  products: SupplierProduct[]
  /** How many products the filters leave, on every page. */
  total: number
  unmatched_count?: number
  pending_review_count?: number
}

/** A node of our category tree, or a tag, with its product count (#711). */
export interface ProductTaxonomyNode {
  key: string
  label: string
  count: number
}

/** A top category ("Kegging") and its subcategories ("Couplers" ...). */
export interface ProductTaxonomyCategory extends ProductTaxonomyNode {
  subcategories: ProductTaxonomyNode[]
}

/**
 * Our category tree with counts, and the tags with theirs (#711), as
 * `GET /supplier-products/catalogue` answers it under the filters: the tree is
 * counted without the category chosen (so its siblings stay offered), the
 * tags with it. Branches without products are left out.
 */
export interface ProductTaxonomy {
  version: number
  /**
   * Every product under the filters, classified or not (#787): what "All
   * products" says. The categories leave out products without one.
   */
  total?: number
  categories: ProductTaxonomyCategory[]
  tags: ProductTaxonomyNode[]
}

/**
 * A product that goes with another (#712), as
 * `GET /supplier-products/{id}/goes-with` answers it: the product, and one
 * line saying why ("Taps the keg · fits Ball lock").
 */
export interface GoesWithProduct {
  id: number
  name: string
  supplier_id: number | null
  manufacturer: string | null
  /** A decimal, sent as a string. */
  price: string | number | null
  currency: string | null
  package_size: string | null
  package_unit: string | null
  in_stock: boolean | null
  image_url: string | null
  image_local_path: string | null
  taxonomy_subcategory: string | null
  reason: string
  /** `map` (what goes with what) or `order` (bought together before). */
  source: 'map' | 'order'
}

/** What one shop asks for one pack of a catalogue product (#416). */
export interface CataloguePrice {
  listing_id: number
  supplier_id: number
  shop: string
  price: number
  currency: string
  /** In EUR; null without an exchange rate. */
  eur: number | null
  pack: CataloguePack
  /** What it is compared by, and the price in EUR of that much; null: by the pack. */
  per: PricePer | null
  per_eur: number | null
  in_stock: boolean
}

/** One product of the catalogue, whatever the shops call it (#416). */
export interface CatalogueCard {
  /** The listing its page opens: the one with the lowest price. */
  id: number
  product_id: number | null
  title: string
  subcategory: string | null
  makers: string[]
  picture: ProductImageSource | null
  shops: number
  priced_shops: number
  /** The shop, when only one has it or only one says a price. */
  shop: string | null
  lowest: CataloguePrice | null
  in_stock: boolean
  /** No shop sells it any more. */
  gone: boolean
  /** It is not what was typed, but mentions it. */
  named?: boolean
}

/** What `GET /supplier-products/catalogue` answers. */
export interface CatalogueAnswer {
  total: number
  /** How many of them are what was typed; they come first. */
  answers: number
  products: CatalogueCard[]
  tree: ProductTaxonomy
}

/** One pack on the product's page, with what its shop says about it. */
export interface CatalogueOffer extends CataloguePrice {
  name: string
  url: string | null
  lowest: boolean
  maker: string | null
  form: 'pellets' | 'cones' | 'cryo' | null
  /** What a shop calls a pack without a size: "Large". */
  label: string | null
  /** Sold by weight, by the kilogram. */
  loose: boolean
  best_before: string | null
  past: boolean
  harvest: number | null
  old: boolean
  gone: boolean
  /** The shop is deactivated: its prices are not read any more. */
  inactive: boolean
  /** The listing's own size, not another one on its page. */
  main: boolean
}

/** A shop's own name for the product. */
export interface CatalogueListing {
  listing_id: number
  supplier_id: number
  shop: string
  name: string
  url: string | null
  priced: boolean
  in_stock: boolean
  gone: boolean
  inactive: boolean
}

/** What `GET /supplier-products/{id}/catalogue` answers. */
export interface CatalogueProduct extends CatalogueCard {
  listing_id: number
  /** Our category in words: "Hops". */
  category: string | null
  level: string
  /** The brewer said this listing is not the same as the others. */
  apart: boolean
  /** Those with a price, the best first. */
  offers: CatalogueOffer[]
  listings: CatalogueListing[]
  replacements: (CatalogueCard & { fit: 'same' | 'close' | 'makeshift' })[]
}

/** What the Load Images button did (#706). */
export interface MissingImagesResult {
  updated: number
  attempted?: number
  /** Pictures now stored in HoppyBrew. */
  stored?: number
  /** Products that still need one: click again. */
  remaining?: number
}

export const useSupplierProducts = () => {
  const { buildUrl } = useApiConfig()

  /**
   * Products matching a search, for the pairing dialog (`limit`, `search`,
   * `category`) and the inventory page's product picker (`limit`, `search`,
   * `supplier_id`). The backend answers a list, or an object with `products`.
   */
  const searchSupplierProducts = async (params: URLSearchParams) =>
    await requestApiJson<SupplierProduct[] | { products?: SupplierProduct[] }>(
      buildUrl(`/supplier-products?${params}`)
    )

  /**
   * One page of the product catalogue under the filters, sorted, with the
   * filtered `total` (#705): the products page pages through these rather
   * than loading the first thousand and filtering them itself.
   */
  const listCatalogProducts = async (params: URLSearchParams) =>
    await requestApiJson<ProductCatalogPage>(buildUrl(`/api/supplier-products?${params}`))

  /** About six to eight products that go with this one, each with a reason (#712). */
  const getGoesWith = async (productId: number | string) =>
    await requestApiJson<GoesWithProduct[]>(buildUrl(`/api/supplier-products/${productId}/goes-with`))

  /** One page of products under the filters, for browsing and searching alike (#416). */
  const browseCatalogue = async (params: URLSearchParams) =>
    await requestApiJson<CatalogueAnswer>(buildUrl(`/api/supplier-products/catalogue?${params}`))

  /** The shops' listings behind those products: what the export writes. */
  const catalogueListings = async (params: URLSearchParams) =>
    await requestApiJson<number[]>(buildUrl(`/api/supplier-products/catalogue/listings?${params}`))

  /** The product a listing is, with every pack of every shop. */
  const getCatalogueProduct = async (listingId: number | string) =>
    await requestApiJson<CatalogueProduct>(buildUrl(`/api/supplier-products/${listingId}/catalogue`))

  /** Say that a listing is not the same as the others on its card, or is after all. */
  const setProductApart = async (productId: number, apart: boolean) => {
    await sendApiRequest(buildUrl(`/api/supplier-products/${productId}/apart`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ apart }),
    })
  }

  /**
   * Give products a stored picture, one batch at a time (#123, #706): the
   * server reads the product page when there is no picture URL, and stores
   * the picture like the scrape does. Resolves `MissingImagesResult`.
   */
  const refreshMissingImages = async (params: URLSearchParams) =>
    await requestApiJson<MissingImagesResult>(
      buildUrl(`/api/supplier-products/refresh-missing-images?${params}`),
      { method: 'POST' }
    )

  /**
   * Pair (or with `supplier_product_id: null`, unpair) one of a batch's
   * ingredients with a supplier product.
   *
   * Until #5 this resolved whatever the status, and the pairing dialog closed
   * and reported "linked" after a refused save. It now rejects a refusal with
   * an `ApiError`, so the dialog can stay open and say why.
   */
  const setIngredientSourcing = async (
    batchId: number | string,
    body: {
      ingredient_type: string
      ingredient_name: string
      supplier_product_id: number | null
    }
  ) => {
    await sendApiRequest(buildUrl(`/batches/${batchId}/ingredient-sourcing`), {
      method: 'PATCH',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  }

  /**
   * Add an ingredient's name as an alias of a product, optionally as its
   * preferred label. Like `setIngredientSourcing`, rejects a refusal with an
   * `ApiError`.
   */
  const addProductAlias = async (
    productId: number | string,
    body: { alias: string; set_as_preferred_label: boolean }
  ) => {
    await sendApiRequest(buildUrl(`/supplier-products/${productId}/add-alias`), {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(body),
    })
  }

  /**
   * Change some of a product's fields; resolves the saved product.
   *
   * For the product view's alias editor (#591). `useSupplierScraper`'s
   * `updateProduct` sets the page-wide `loading` and `error` -- the view went
   * blank while an alias saved, and became an alert when the save was refused
   * -- and resolves null on a refusal, so the caller could not put the
   * aliases back. This rejects with an `ApiError` and touches no shared state.
   */
  const saveSupplierProduct = async <T = unknown>(
    productId: number | string,
    updates: Record<string, unknown>
  ) =>
    await requestApiJson<T>(buildUrl(`/api/supplier-products/${productId}`), {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(updates),
    })

  /**
   * Delete a product. Rejects a refusal with an `ApiError`, so the product
   * view can stay where it is and say why (#591).
   *
   * A product with price history is a 409 unless `deletePriceHistory` says
   * to take that too (#681): pass it only after a confirmation that said so.
   */
  const deleteSupplierProduct = async (
    productId: number | string,
    { deletePriceHistory = false }: { deletePriceHistory?: boolean } = {},
  ) => {
    const url = deletePriceHistory
      ? buildUrl(`/api/supplier-products/${productId}?delete_price_history=true`)
      : buildUrl(`/api/supplier-products/${productId}`)
    await sendApiRequest(url, { method: 'DELETE' })
  }

  /**
   * One supplier's products, for the supplier Products dialog (#591).
   * Rejects a refusal with an `ApiError`, which the dialog shows itself
   * rather than the page-wide alert that hid the supplier list.
   */
  const listProductsOfSupplier = async <T = unknown>(supplierId: number | string) =>
    await requestApiJson<T[]>(buildUrl(`/api/suppliers/${supplierId}/products`))

  return {
    searchSupplierProducts,
    listCatalogProducts,
    browseCatalogue,
    catalogueListings,
    getCatalogueProduct,
    setProductApart,
    getGoesWith,
    refreshMissingImages,
    setIngredientSourcing,
    addProductAlias,
    saveSupplierProduct,
    deleteSupplierProduct,
    listProductsOfSupplier,
  }
}
