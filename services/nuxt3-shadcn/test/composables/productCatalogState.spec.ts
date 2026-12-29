/**
 * What the Products page's menu does: export and import a CSV file, and load
 * the missing pictures (#66, #416).
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ref } from 'vue'
import { ApiError } from '@/composables/useApi'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

const supplierProducts = {
  catalogueListings: vi.fn(),
  listCatalogProducts: vi.fn(),
  refreshMissingImages: vi.fn(),
}
vi.mock('~/composables/useSupplierProducts', () => ({
  useSupplierProducts: () => supplierProducts,
}))

const { useProductCsvExport, useProductCsvImport } = await import('@/composables/useProductCsv')
const { useProductImageRefresh } = await import('@/composables/useProductImageRefresh')

const product = (id: number): SupplierProduct => ({
  id,
  supplier_id: 1,
  product_url: `https://example.com/${id}`,
  name: `Product ${id}`,
  currency: 'EUR',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
})

describe('useProductCsvExport', () => {
  let saved: { name: string; text: string }[]
  beforeEach(() => {
    saved = []
    let text = ''
    vi.stubGlobal('Blob', class { constructor(parts: string[]) { text = parts.join('') } })
    vi.stubGlobal('URL', { ...URL, createObjectURL: () => 'blob:csv', revokeObjectURL: () => {} })
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
      saved.push({ name: this.download, text })
    })
    supplierProducts.catalogueListings.mockReset()
    supplierProducts.listCatalogProducts.mockReset()
  })
  afterEach(() => {
    vi.unstubAllGlobals()
    vi.restoreAllMocks()
  })
  const exporter = (params = '', onError = vi.fn()) => ({
    onError,
    ...useProductCsvExport({ params: () => new URLSearchParams(params), supplierName: () => 'Shop', onError }),
  })

  it('writes every listing behind the list on screen, and only those', async () => {
    supplierProducts.catalogueListings.mockResolvedValue([1, 3])
    supplierProducts.listCatalogProducts.mockResolvedValue({ products: [product(1), product(2), product(3)], total: 3 })
    const e = exporter('q=citra&supplier_id=4')
    await e.exportToCsv()
    expect(String(supplierProducts.catalogueListings.mock.calls[0][0])).toBe('q=citra&supplier_id=4')
    expect(String(supplierProducts.listCatalogProducts.mock.calls[0][0])).toBe('limit=1000&skip=0&supplier_id=4')
    expect(saved).toHaveLength(1)
    expect(saved[0].name).toMatch(/^product_catalog_\d{4}-\d{2}-\d{2}\.csv$/)
    expect(saved[0].text).toContain('Product 1')
    expect(saved[0].text).toContain('Product 3')
    expect(saved[0].text).not.toContain('Product 2')
    expect(e.exporting.value).toBe(false)
  })

  it('asks for the next thousand until it has them all (#705)', async () => {
    const thousand = Array.from({ length: 1000 }, (_, i) => product(i + 1))
    supplierProducts.catalogueListings.mockResolvedValue([1, 1001])
    supplierProducts.listCatalogProducts
      .mockResolvedValueOnce({ products: thousand, total: 1001 })
      .mockResolvedValueOnce({ products: [product(1001)], total: 1001 })
    await exporter().exportToCsv()
    expect(supplierProducts.listCatalogProducts.mock.calls.map(([query]) => String(query)))
      .toEqual(['limit=1000&skip=0', 'limit=1000&skip=1000'])
    expect(saved[0].text).toContain('Product 1001')
  })

  it('says why when the products cannot be loaded', async () => {
    supplierProducts.catalogueListings.mockRejectedValue(new Error('Gateway Timeout'))
    const e = exporter()
    await e.exportToCsv()
    expect(e.onError).toHaveBeenCalledWith('Gateway Timeout')
    expect(saved).toEqual([])
    expect(e.exporting.value).toBe(false)
  })
})

describe('useProductCsvImport', () => {
  const file = new File(['name\n'], 'products.csv', { type: 'text/csv' })

  it('asks for a supplier, then a file, before importing', async () => {
    const importCsv = vi.fn()
    const i = useProductCsvImport({ importCsv, reloadProducts: vi.fn() })
    i.handleImportClick()
    await i.handleImportConfirm()
    expect(i.importError.value).toBe('Please select a supplier')
    i.importSupplierId.value = 3
    await i.handleImportConfirm()
    expect(i.importError.value).toBe('Please select a CSV file')
    expect(importCsv).not.toHaveBeenCalled()
  })

  it('imports, closes and reloads', async () => {
    const importCsv = vi.fn().mockResolvedValue({ imported: 1 })
    const reloadProducts = vi.fn().mockResolvedValue(undefined)
    const i = useProductCsvImport({ importCsv, reloadProducts })
    i.handleImportClick()
    i.importSupplierId.value = 3
    i.handleFileSelect({ target: { files: [file] } } as any)
    await i.handleImportConfirm()
    expect(importCsv).toHaveBeenCalledWith(3, file)
    expect(i.showImportDialog.value).toBe(false)
    expect(reloadProducts).toHaveBeenCalled()
    expect(i.importing.value).toBe(false)
  })

  it('stays open and says which rows were not read', async () => {
    const done = { imported: 40, updated: 2, errors: ['Row 3: Could not read the price "on request" of "Malt"'], total_errors: 1 }
    const reloadProducts = vi.fn().mockResolvedValue(undefined)
    const i = useProductCsvImport({ importCsv: vi.fn().mockResolvedValue(done), reloadProducts })
    i.handleImportClick()
    i.importSupplierId.value = 3
    i.importFile.value = file
    await i.handleImportConfirm()
    expect(i.showImportDialog.value).toBe(true)
    expect(i.importResult.value).toEqual(done)
    expect(reloadProducts).toHaveBeenCalled()
    i.closeImportDialog()
    expect(i.importResult.value).toBeNull()
  })

  it('keeps the dialog open with the reason when the import fails', async () => {
    const i = useProductCsvImport({
      importCsv: vi.fn().mockRejectedValue(new Error('Bad CSV')),
      reloadProducts: vi.fn(),
    })
    i.handleImportClick()
    i.importSupplierId.value = 3
    i.importFile.value = file
    await i.handleImportConfirm()
    expect(i.showImportDialog.value).toBe(true)
    expect(i.importError.value).toBe('Bad CSV')
    i.closeImportDialog()
    expect(i.importError.value).toBeNull()
    expect(i.importFile.value).toBeNull()
  })
})

describe('useProductImageRefresh', () => {
  beforeEach(() => {
    supplierProducts.refreshMissingImages.mockReset()
  })

  it('loads a batch for the selected supplier, reloads and says what is left', async () => {
    supplierProducts.refreshMissingImages.mockResolvedValue({ updated: 1, remaining: 4 })
    const refreshProducts = vi.fn().mockResolvedValue(undefined)
    const toast = { success: vi.fn(), error: vi.fn() }
    const r = useProductImageRefresh({ selectedSupplier: ref('3'), refreshProducts, toast })
    await r.handleRefreshImages()
    const params: URLSearchParams = supplierProducts.refreshMissingImages.mock.calls[0][0]
    expect(params.toString()).toBe('limit=15&supplier_id=3')
    expect(refreshProducts).toHaveBeenCalled()
    expect(toast.success).toHaveBeenCalledWith(
      'Loaded 1 image — 4 still missing, click again to continue.'
    )
    expect(r.refreshingImages.value).toBe(false)
  })

  it('says how many pictures were stored in HoppyBrew (#706)', async () => {
    supplierProducts.refreshMissingImages.mockResolvedValue({ updated: 2, stored: 2, remaining: 0 })
    const toast = { success: vi.fn(), error: vi.fn() }
    const r = useProductImageRefresh({ selectedSupplier: ref('all'), refreshProducts: vi.fn(), toast })
    await r.handleRefreshImages()
    expect(toast.success).toHaveBeenCalledWith('Loaded 2 images (2 stored in HoppyBrew).')
  })

  it('reports a refusal by status', async () => {
    supplierProducts.refreshMissingImages.mockRejectedValue(new ApiError(500, 'Oops', null))
    const toast = { success: vi.fn(), error: vi.fn() }
    const r = useProductImageRefresh({
      selectedSupplier: ref('all'),
      refreshProducts: vi.fn(),
      toast,
    })
    await r.handleRefreshImages()
    expect(toast.error).toHaveBeenCalledWith('Something went wrong on the server. Try again in a minute.')
  })
})
