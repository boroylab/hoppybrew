/**
 * Our own product category tree (#711), as the products page shows it.
 *
 * The server classifies every product into a top category ("Kegging"), a
 * subcategory ("Couplers") and tags ("TC 1.5\"", "Ball lock"), and
 * `GET /supplier-products/catalogue` answers the tree with counts under the
 * filters (`ProductTaxonomy`). These helpers turn keys into the labels the
 * tree gives.
 */
import type {
  ProductTaxonomy,
  ProductTaxonomyCategory,
  ProductTaxonomyNode,
} from '~/composables/useSupplierProducts'
import { productWord } from '@/lib/productWords'

/** `wort-chilling` -> `Wort chilling`, for a key the tree did not name. */
export function humanizeTaxonomyKey(key: string): string {
  const words = key.replace(/[-_]+/g, ' ').trim()
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : key
}

/** The labels and counts of the tree's categories, subcategories and tags, by key. */
export interface TaxonomyIndex {
  category: Map<string, ProductTaxonomyCategory>
  subcategory: Map<string, ProductTaxonomyNode & { parent: string }>
  tag: Map<string, ProductTaxonomyNode>
}

export function indexTaxonomy(taxonomy?: ProductTaxonomy | null): TaxonomyIndex {
  const index: TaxonomyIndex = { category: new Map(), subcategory: new Map(), tag: new Map() }
  for (const category of taxonomy?.categories ?? []) {
    index.category.set(category.key, category)
    for (const sub of category.subcategories) {
      index.subcategory.set(sub.key, { ...sub, parent: category.key })
    }
  }
  for (const tag of taxonomy?.tags ?? []) index.tag.set(tag.key, tag)
  return index
}

const shownLabel = (node?: ProductTaxonomyNode) => (node ? productWord(node.label) : undefined)

export const categoryLabel = (index: TaxonomyIndex, key: string) =>
  shownLabel(index.category.get(key)) ?? humanizeTaxonomyKey(key)

export const subcategoryLabel = (index: TaxonomyIndex, key: string) =>
  shownLabel(index.subcategory.get(key)) ?? humanizeTaxonomyKey(key)

export const tagLabel = (index: TaxonomyIndex, key: string) =>
  shownLabel(index.tag.get(key)) ?? humanizeTaxonomyKey(key)
