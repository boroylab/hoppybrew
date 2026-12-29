/**
 * State and actions of the product view page (pages/products/[id]/index.vue):
 * the product and its supplier, the Refresh details action, the price history,
 * the product in the catalogue (every shop's price, #416), the linked inventory, the alias editor
 * (useProductAliases), the Add to Shopping List dialog, and Edit / Delete /
 * Back.
 *
 * Everything lives on the page, so nothing is lost when a card or the dialog
 * unmounts. Extracted from pages/products/[id]/index.vue (#66).
 */
import { computed, onMounted, ref } from 'vue'
import { refusedAs } from '~/composables/useApi'
import { useCurrency } from '~/composables/useCurrency'
import { useInventoryLedger } from '~/composables/useInventoryLedger'
import type { StockItem, WantedItemPriority } from '~/composables/useInventoryLedger'
import { useSupplierProducts, type CatalogueProduct } from '~/composables/useSupplierProducts'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import { useSupplierScraper } from '~/composables/useSupplierScraper'
import { namesKeptText } from '~/composables/supplierPage'
import {
  linkedInventorySummary,
  packId,
  packsToAdd,
  productNeedsDetailRefresh,
  type PriceRecord,
} from '~/composables/productDetail'
import { useProductAliases, type ProductDetailToast } from '~/composables/useProductAliases'
import { plural } from '~/lib/plural'
import { askFirst } from '@/lib/askFirst'
import { tx } from '@/lib/translate'

const errorMessage = (e: unknown) => (e as { message?: string } | null)?.message

export function useProductDetail(productId: number) {
  const router = useRouter()
  const toast = (useNuxtApp() as unknown as { $toast?: ProductDetailToast }).$toast
  const { saveSupplierProduct, deleteSupplierProduct, getCatalogueProduct, setProductApart } = useSupplierProducts()

  const {
    suppliers,
    loading,
    error,
    fetchSuppliers,
    getProduct,
    refreshProductDetails,
    fetchProductPriceHistory,
    getProductUses,
  } = useSupplierScraper()

  const inventoryLedger = useInventoryLedger()

  // Data
  const product = ref<SupplierProduct | null>(null)
  const priceHistory = ref<PriceRecord[]>([])
  const addingToList = ref(false)
  const showAddDialog = ref(false)
  const shoppingListQuantity = ref(1)
  const shoppingListPriority = ref<WantedItemPriority>('normal')
  const shoppingListReason = ref('')

  // The product this listing is, with what every shop asks for it (#416).
  const catalogue = ref<CatalogueProduct | null>(null)
  const catalogueLoading = ref(true)
  const catalogueError = ref<string | null>(null)

  // Inventory (ledger) info for this product
  const linkedStockItems = ref<StockItem[]>([])
  const inventoryLoading = ref(false)
  const inventoryError = ref<string | null>(null)
  const inventorySummary = computed(() => linkedInventorySummary(linkedStockItems.value))

  async function fetchLinkedInventory() {
    inventoryLoading.value = true
    inventoryError.value = null
    try {
      linkedStockItems.value = await inventoryLedger.fetchStockItems({ product_id: productId, any_shop: true, limit: 50 })
    } catch (e: unknown) {
      inventoryError.value = errorMessage(e) || tx('Failed to load inventory')
      linkedStockItems.value = []
    } finally {
      inventoryLoading.value = false
    }
  }

  // Get supplier
  const supplier = computed(() => {
    if (!product.value) return null
    return suppliers.value.find((s) => s.id === product.value?.supplier_id)
  })

  // Saved without the page-wide `loading`/`error`, and a refusal rejects, so
  // the view stays put while an alias saves and a refused save puts the
  // aliases back (#591).
  const aliases = useProductAliases({
    product,
    updateProduct: (id, updates) => saveSupplierProduct<SupplierProduct>(id, updates),
    toast,
  })

  /** Add to List and Delete need the product: not before it has loaded (#591). */
  const canAct = computed(() => product.value?.id != null)
  const deleting = ref(false)

  // Refresh details (#681). Opening the page used to send it whenever a
  // detail was missing -- a write that fetches the supplier's page from
  // outside, on a plain view. Now the page only says details are missing
  // (the same rule as before: no image, description or package size, a
  // placeholder image, or a Czech description) and the brewer refreshes.
  const detailsNeedRefresh = computed(() =>
    product.value ? productNeedsDetailRefresh(product.value) : false)
  const refreshingDetails = ref(false)
  const refreshDetails = async () => {
    if (!canAct.value || refreshingDetails.value) return
    refreshingDetails.value = true
    try {
      product.value = await refreshProductDetails(productId)
      toast?.success(tx('Details refreshed from the supplier’s page'))
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to refresh the details'))
    } finally {
      refreshingDetails.value = false
    }
  }

  const getSupplierName = (supplierId?: number) => {
    if (!supplierId) return tx('Unknown')
    return suppliers.value.find((s) => s.id === supplierId)?.name || tx('Unknown')
  }

  async function fetchCatalogue() {
    catalogueLoading.value = true
    catalogueError.value = null
    try {
      catalogue.value = await getCatalogueProduct(productId).catch(refusedAs(tx('Failed to load the prices')))
    } catch (e: unknown) {
      catalogueError.value = errorMessage(e) || tx('Failed to load the prices')
    } finally {
      catalogueLoading.value = false
    }
  }

  /** "Not the same" is kept with the listing: it stands on its own from now on. */
  async function setApart(listing: { listing_id: number; name: string }, apart: boolean) {
    try {
      await setProductApart(listing.listing_id, apart)
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to save the change'))
      return
    }
    toast?.success(apart
      ? tx('{0} is now a product of its own.', [listing.name])
      : tx('{0} is back with the others.', [listing.name]))
    await Promise.all([fetchCatalogue(), fetchLinkedInventory()])
  }

  // Load data
  onMounted(async () => {
    fetchCatalogue()
    await fetchSuppliers()
    const data = await getProduct(productId)
    if (data) {
      product.value = data
      // Fetch price history
      const history = await fetchProductPriceHistory(productId)
      if (history) {
        priceHistory.value = history
      }
      fetchLinkedInventory()
    } else {
      router.push('/products')
    }
  })

  // Actions
  const handleEdit = () => {
    router.push(`/products/${productId}/edit`)
  }

  // Before the product has loaded there is nothing to name or delete: the
  // confirm asked about "undefined" and accepting sent the DELETE (#591). A
  // refused DELETE stays on the product and says why, instead of going back
  // to a catalog that still lists it.
  //
  // Price history goes with the product only when the confirm named it
  // (#681); the server refuses the delete otherwise.
  const handleDelete = async () => {
    if (!canAct.value || deleting.value) return
    const records = priceHistory.value.length
    // The history list is the server's first 50 (its default page).
    const count = records >= 50 ? tx('50 or more records') : plural(records, 'record')
    const kept = namesKeptText(await getProductUses(productId))
    const sure = await askFirst({
      title: tx('Delete {0}?', [product.value?.name]),
      description: [
        records > 0
          ? tx('Its price history ({0}) is deleted with it.', [count])
          : tx('The product is taken out of your catalogue. This cannot be undone.'),
        kept,
      ].filter(Boolean).join(' '),
      confirmLabel: tx('Delete product'),
    })
    if (!sure) return
    deleting.value = true
    try {
      await deleteSupplierProduct(productId, { deletePriceHistory: records > 0 })
      router.push('/products')
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to delete product'))
    } finally {
      deleting.value = false
    }
  }

  /** Back to the list as it was left, when that is where the brewer came from. */
  const handleBack = () => {
    const before: unknown = typeof window === 'undefined' ? null : window.history.state?.back
    if (typeof before === 'string' && /^\/products(\?|$)/.test(before)) router.back()
    else router.push('/products')
  }

  // Add to shopping list.
  const { formatPrice } = useCurrency()
  const packs = computed(() =>
    catalogue.value ? packsToAdd(catalogue.value, (offer) => formatPrice(offer.price, offer.currency)) : [])
  /** The pack that goes on the list: the one with the lowest price, unless another is chosen. */
  const packToAdd = ref(String(productId))
  const openAddToListDialog = (listingId?: number) => {
    if (!canAct.value) return
    const lowest = catalogue.value?.offers.find((offer) => offer.lowest)
    const wanted = [
      listingId === undefined && lowest ? packId(lowest) : '', String(listingId ?? lowest?.listing_id ?? productId)]
    packToAdd.value = wanted.find((id) => packs.value.some((one) => one.id === id)) ?? wanted[1]!
    shoppingListQuantity.value = 1
    shoppingListPriority.value = 'normal'
    shoppingListReason.value = ''
    showAddDialog.value = true
  }

  const handleAddToShoppingList = async () => {
    if (!product.value) return
    addingToList.value = true
    const chosen = packs.value.find((one) => one.id === packToAdd.value)
    try {
      await inventoryLedger.addProductToShoppingList(
        chosen?.listingId ?? Number(packToAdd.value),
        shoppingListQuantity.value,
        shoppingListPriority.value,
        shoppingListReason.value || undefined,
        chosen?.pack,
      )
      showAddDialog.value = false
      toast?.success(tx('Added {0} to shopping list', [catalogue.value?.title ?? product.value.name]))
    } catch (e: unknown) {
      toast?.error(errorMessage(e) || tx('Failed to add to shopping list'))
    } finally {
      addingToList.value = false
    }
  }

  return {
    loading,
    error,
    product,
    supplier,
    priceHistory,
    linkedStockItems,
    inventoryLoading,
    inventoryError,
    inventorySummary,
    catalogue,
    catalogueLoading,
    catalogueError,
    setApart,
    packs,
    packToAdd,
    getSupplierName,
    ...aliases,
    showAddDialog,
    addingToList,
    shoppingListQuantity,
    shoppingListPriority,
    shoppingListReason,
    openAddToListDialog,
    handleAddToShoppingList,
    canAct,
    deleting,
    detailsNeedRefresh,
    refreshingDetails,
    refreshDetails,
    handleEdit,
    handleDelete,
    handleBack,
  }
}
