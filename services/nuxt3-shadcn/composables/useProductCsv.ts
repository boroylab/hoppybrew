/**
 * The Products page's export (every shop's listing behind the list on
 * screen) and its import dialog.
 *
 * Extracted from pages/products/index.vue (#66). The import goes through
 * useSupplierScraper's `importCsv`, passed in so the page's one instance of
 * that composable (and its product list) is the one refreshed.
 */
import { ref } from 'vue'
import { calendarDay } from '@/composables/calendarDay'
import { errorMessage } from '@/lib/errors'
import type { SupplierProduct } from '~/composables/useSupplierScraper'
import type { SupplierImportResult } from '@/composables/useSupplierCsvImport'
import { downloadCsv, productsToCsv } from '@/composables/productCatalog'
import { useSupplierProducts } from '@/composables/useSupplierProducts'
import { useUploadLimits } from '@/composables/useUploadLimits'
import { tx } from '@/lib/translate'

// The brewer's day, not the UTC one: in the evening west of Greenwich the
// UTC day is already tomorrow (#628).
const today = () => calendarDay(new Date())

/** Listings per request when the export gathers them. */
const PAGE_SIZE = 1000

export function useProductCsvExport(options: {
  /** What narrows the list on screen, as the catalogue takes it (#416). */
  params: () => URLSearchParams
  supplierName: (supplierId: number) => string
  /** Says why the export failed (a refused request). */
  onError?: (message: string) => void
}) {
  const { params, supplierName, onError } = options
  const { catalogueListings, listCatalogProducts } = useSupplierProducts()
  const exporting = ref(false)

  /** Every shop's listing behind the list on screen, a line each. */
  const listings = async (): Promise<SupplierProduct[]> => {
    const narrowed = params()
    const wanted = new Set(await catalogueListings(narrowed))
    const found: SupplierProduct[] = []
    for (let skip = 0; found.length < wanted.size; skip += PAGE_SIZE) {
      const query = new URLSearchParams({ limit: String(PAGE_SIZE), skip: String(skip) })
      const shop = narrowed.get('supplier_id')
      if (shop) query.set('supplier_id', shop)
      const products = (await listCatalogProducts(query)).products ?? []
      found.push(...products.filter((product) => product.id != null && wanted.has(product.id)))
      if (products.length < PAGE_SIZE) break
    }
    return found
  }

  const exportToCsv = async () => {
    if (exporting.value) return
    exporting.value = true
    try {
      downloadCsv(productsToCsv(await listings(), supplierName), `product_catalog_${today()}.csv`)
    } catch (e) {
      onError?.(errorMessage(e, tx('Failed to export the products')))
    } finally {
      exporting.value = false
    }
  }

  return { exporting, exportToCsv }
}

export function useProductCsvImport(options: {
  importCsv: (supplierId: number, file: File) => Promise<SupplierImportResult>
  reloadProducts: () => Promise<unknown>
}) {
  const { importCsv, reloadProducts } = options
  const { checkUploadSize } = useUploadLimits()

  const showImportDialog = ref(false)
  const importSupplierId = ref<number | null>(null)
  const importFile = ref<File | null>(null)
  const importing = ref(false)
  const importError = ref<string | null>(null)
  /** Shown when some rows were not read: the dialog then stays open. */
  const importResult = ref<SupplierImportResult | null>(null)

  const handleImportClick = () => {
    // Show the import dialog
    showImportDialog.value = true
    importSupplierId.value = null
    importFile.value = null
    importError.value = null
    importResult.value = null
  }

  const handleFileSelect = (event: Event) => {
    const target = event.target as HTMLInputElement
    const file = target.files?.[0]
    if (file) {
      importFile.value = file
    }
  }

  const handleImportConfirm = async () => {
    if (!importSupplierId.value) {
      importError.value = tx('Please select a supplier')
      return
    }
    if (!importFile.value) {
      importError.value = tx('Please select a CSV file')
      return
    }

    importing.value = true
    importError.value = null
    importResult.value = null

    try {
      // Past the server's cap the upload would only come back as a 413 (#554).
      const refusal = await checkUploadSize(importFile.value, 'supplier_import')
      if (refusal) {
        importError.value = refusal
        return
      }
      const result = await importCsv(importSupplierId.value, importFile.value)
      if (result.errors?.length) importResult.value = result
      else showImportDialog.value = false
      await reloadProducts()
    } catch (e) {
      importError.value = errorMessage(e, tx('Failed to import products'))
    } finally {
      importing.value = false
    }
  }

  const closeImportDialog = () => {
    showImportDialog.value = false
    importFile.value = null
    importSupplierId.value = null
    importError.value = null
    importResult.value = null
  }

  return {
    showImportDialog,
    importSupplierId,
    importFile,
    importing,
    importError,
    importResult,
    handleImportClick,
    handleFileSelect,
    handleImportConfirm,
    closeImportDialog,
  }
}
