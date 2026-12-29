/**
 * The order dialogs' supplier matches are ranked, and the first one -- the
 * one pre-selected -- says why (#39).
 *
 * `searchSupplierProducts` used to filter the catalogue and keep its order
 * (newest first), so the pre-selected product was whichever was scraped last.
 * The order is now: exact name, every word in the name, alias, manufacturer;
 * then in stock; then the lowest price per g/ml/piece.
 */
import { afterEach, describe, expect, it, vi } from 'vitest'
import {
  rankSupplierMatches,
  unitPriceOf,
  useSupplierCatalog,
  type SupplierProductLite,
} from '@/composables/useSupplierCatalog'

const product = (p: Partial<SupplierProductLite> & { id: number; name: string }): SupplierProductLite => ({
  supplier_id: 1,
  category: 'fermentable',
  currency: 'EUR',
  in_stock: true,
  price: null,
  package_size_value: null,
  ...p,
})

const ids = (list: { id: number }[]) => list.map((p) => p.id)

describe('ranking supplier matches', () => {
  it('puts an exact name before a name that contains the words', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Munich Light Malt 1kg', price: 1 }),
        product({ id: 2, name: 'Munich Malt 1kg', price: 3 }),
      ],
      'Munich Malt',
      'malt'
    )
    expect(ids(got)).toEqual([2, 1])
    expect(got[0].match.kind).toBe('exact-name')
    expect(got[1].match.kind).toBe('name')
  })

  it('then an alias, then the manufacturer', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Bavarian Malt', manufacturer: 'Munich Maltings', price: 1 }),
        product({ id: 2, name: 'Mníchovský slad', product_data: { aliases: ['Munich'] }, price: 2 }),
        product({ id: 3, name: 'Best Munich', price: 3 }),
      ],
      'Munich',
      'malt'
    )
    expect(ids(got)).toEqual([3, 2, 1])
    expect(got.map((m) => m.match.kind)).toEqual(['name', 'alias', 'manufacturer'])
  })

  it('then in stock before out of stock', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Cascade 100G', category: 'hop', price: 2, in_stock: false }),
        product({ id: 2, name: 'Cascade 100G', category: 'hop', price: 5, in_stock: true }),
      ],
      'Cascade',
      'hop'
    )
    expect(ids(got)).toEqual([2, 1])
  })

  it('then the lowest unit price, unknown prices last', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Simcoe Pelety', category: 'hop', price: 3.4 }),
        product({ id: 2, name: 'Simcoe pelety 2024 – 100G', category: 'hop', price: 8.4 }),
        product({ id: 3, name: 'Simcoe pelety 2024 – 200G', category: 'hop', price: 12.5 }),
      ],
      'Simcoe',
      'hop'
    )
    expect(ids(got)).toEqual([3, 2, 1])
    expect(got[0].match.unitPrice).toBeCloseTo(0.0625)
    expect(got[2].match.unitPrice).toBeNull()
  })

  it('keeps the catalogue order on a full tie, and other categories out', () => {
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Pale Ale' }),
        product({ id: 2, name: 'Pale Ale', category: 'hop' }),
        product({ id: 3, name: 'Pale Ale' }),
      ],
      'Pale Ale',
      'malt'
    )
    expect(ids(got)).toEqual([1, 3])
  })

  it('compares prices in different currencies in euros, one without a rate last', () => {
    const kilo = { package_unit: 'kg', package_size: '1', package_size_value: 1000 }
    const got = rankSupplierMatches(
      [
        product({ id: 1, name: 'Munich 1kg', price: 1, currency: 'XYZ', ...kilo }),
        product({ id: 2, name: 'Munich 1kg', price: 3, currency: 'EUR', ...kilo }),
        product({ id: 3, name: 'Munich 1kg', price: 50, currency: 'CZK', ...kilo }),
      ],
      'Munich',
      'malt',
      20,
      (price, currency) => ({ EUR: price, CZK: price / 25 })[currency] ?? null
    )
    expect(ids(got)).toEqual([3, 2, 1])
  })

  it('gives the first match a one-line reason', () => {
    const [first] = rankSupplierMatches(
      [
        product({
          id: 11,
          name: 'Mill Lane Dextrin Malt – Dextrínový slad – 1kg',
          package_size: '1',
          package_unit: 'kg',
          package_size_value: 1000,
          price: 2.6,
          price_per_unit: 0.0026,
        }),
      ],
      'Dextrin',
      'malt'
    )
    expect(first.match.reason).toBe('name contains "Dextrin", in stock, €2.60/kg')
  })

  it('reads the unit price from the catalogue size or the name', () => {
    expect(
      unitPriceOf(product({ id: 1, name: 'X', package_unit: 'kg', package_size: '1', package_size_value: 1000, price: 2 }))
    ).toEqual({ value: 0.002, unit: 'g' })
    expect(unitPriceOf(product({ id: 1, name: 'X 500G', price: 1 }))).toEqual({ value: 0.002, unit: 'g' })
    expect(unitPriceOf(product({ id: 1, name: 'X', price: 1 }))).toBeNull()
  })
})

describe('useSupplierCatalog()', () => {
  afterEach(() => vi.unstubAllGlobals())

  const serve = (answer: (url: URL) => unknown) => {
    const asked: URL[] = []
    vi.stubGlobal('fetch', vi.fn(async (path: string) => {
      const url = new URL(path, 'http://app.example')
      asked.push(url)
      const body = answer(url)
      return { ok: body !== null, json: async () => body }
    }))
    return asked
  }

  it('loads every page of the ingredients the shops still list', async () => {
    const asked = serve((url) => {
      if (url.pathname === '/api/suppliers') return { suppliers: [{ id: 1, name: 'A Shop' }] }
      const skip = Number(url.searchParams.get('skip'))
      const total = url.searchParams.get('group') === 'ingredients' ? 2100 : 1
      const first = total === 1 ? 9000 : skip
      const count = Math.min(1000, total - skip)
      return { total, products: Array.from({ length: count }, (_, i) => ({ id: first + i, supplier_id: 1, name: `Malt ${first + i}` })) }
    })
    const catalog = useSupplierCatalog((path) => path)
    await catalog.ensureSupplierCatalogLoaded()
    expect(catalog.supplierCatalogProducts.value).toHaveLength(2101)
    expect(ids(catalog.searchSupplierProducts('Malt 2099', 'malt'))).toEqual([2099])
    const pages = asked.filter((url) => url.pathname === '/api/supplier-products')
    expect(pages).toHaveLength(4)
    expect(new Set(pages.map((url) => url.searchParams.get('availability')))).toEqual(new Set(['listed']))
  })

  it('says so when a page is refused', async () => {
    serve((url) => (url.pathname === '/api/suppliers' ? { suppliers: [] } : null))
    const catalog = useSupplierCatalog((path) => path)
    await catalog.ensureSupplierCatalogLoaded()
    expect(catalog.supplierCatalogError.value).toBe('Failed to load supplier catalog')
    expect(catalog.supplierCatalogProducts.value).toEqual([])
  })
})

describe('useSupplierCatalog().searchSupplierProducts', () => {
  it('returns the ranked matches', () => {
    const catalog = useSupplierCatalog((path) => path)
    catalog.supplierCatalogProducts.value = [
      product({ id: 1, name: 'Munich Light 1kg', price: 1 }),
      product({ id: 2, name: 'Munich', price: 2 }),
    ]
    expect(ids(catalog.searchSupplierProducts('Munich', 'malt'))).toEqual([2, 1])
  })
})
