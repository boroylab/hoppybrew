/**
 * The Product Catalog's plain helpers (composables/productCatalog.ts), moved
 * out of pages/products/index.vue (#66).
 */
import { describe, expect, it, vi } from 'vitest'
import {
  normalizeProductCategory,
  productPackageSize,
  productUnitPrice,
  productsToCsv,
  refusedAsStatus,
  supplierNameFor,
} from '@/composables/productCatalog'
import { ApiError } from '@/composables/useApi'
import { parseCsv } from '@/lib/csv'
import type { SupplierProduct } from '@/composables/useSupplierScraper'

const product = (overrides: Partial<SupplierProduct> = {}): SupplierProduct => ({
  id: 1,
  supplier_id: 7,
  product_url: 'https://example.com/p/1',
  name: 'Pilsner Malt',
  currency: 'EUR',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
  ...overrides,
})

/** A formatPrice that shows what it was asked, not a locale's idea of it. */
const formatPrice = vi.fn((price?: number | null, currency?: string) =>
  `${currency} ${Number(price).toFixed(2)}`
)

describe('productUnitPrice', () => {
  it('uses the backend price per unit when there is one', () => {
    const p = product({ price_per_unit: 0.0129, package_unit: 'g', currency: 'CZK' })
    expect(productUnitPrice(p, formatPrice)).toEqual({
      price: 12.9,
      unit: '/kg',
      display: 'CZK 12.90/kg',
    })
  })

  it('works out a price per kg from the package size', () => {
    expect(productUnitPrice(product({ price: 5, package_size: '500g' }), formatPrice).display)
      .toBe('EUR 10.00/kg')
    expect(productUnitPrice(product({ price: 20, package_size: '2,5 kg' }), formatPrice).display)
      .toBe('EUR 8.00/kg')
    // A bare number takes the package unit; what is sold by the litre is priced by it.
    expect(
      productUnitPrice(product({ price: 3, package_size: '1', package_unit: 'l' }), formatPrice)
        .display
    ).toBe('EUR 3.00/l')
  })

  it('names what the price is for', () => {
    const show = (p: Partial<SupplierProduct>) => productUnitPrice(product(p), formatPrice).display
    expect(show({ price: 12, package_size: '1l', package_unit: 'l', package_size_value: 1000, price_per_unit: 0.012 })).toBe('EUR 12.00/l')
    expect(show({ price: 3, package_size: '10', package_unit: 'pcs', package_size_value: 10, price_per_unit: 0.3 })).toBe('EUR 0.30/pcs')
    expect(show({ price: 5, package_size: '1', package_unit: 'lb', package_size_value: 453.6, price_per_unit: 0.011 })).toBe('EUR 11.02/kg')
    // The price went up and the stored price per gram did not.
    expect(show({ price: 50, package_size: '25kg', package_unit: 'kg', package_size_value: 25000, price_per_unit: 0.001 })).toBe('EUR 2.00/kg')
    // "100g" typed with kg chosen beside it.
    expect(show({ price: 5, package_size: '100g', package_unit: 'kg' })).toBe('EUR 50.00/kg')
  })

  it('dashes what it cannot read', () => {
    expect(productUnitPrice(product({ price: 5 }), formatPrice).display).toBe('-')
    expect(productUnitPrice(product({ price: 5, package_size: 'a sack' }), formatPrice).display)
      .toBe('-')
    expect(productUnitPrice(product({ price: 5, package_size: '0g' }), formatPrice).display)
      .toBe('-')
  })
})

describe('productPackageSize', () => {
  it('is the size as written, with its unit once', () => {
    expect(productPackageSize(product({ package_size: '25kg', package_unit: 'kg', package_size_value: 25000 }))).toBe('25kg')
    expect(productPackageSize(product({ package_size: '1', package_unit: 'kg', package_size_value: 1000 }))).toBe('1 kg')
    expect(productPackageSize(product({ package_unit: 'kg', package_size_value: 1000 }))).toBe('1000 g')
    expect(productPackageSize(product())).toBeNull()
  })
})

describe('categories', () => {
  it('folds plurals and case together', () => {
    expect(normalizeProductCategory('Hops')).toBe('hop')
    // A malt is a fermentable, the category the scrapers store (#528).
    expect(normalizeProductCategory(' MALTS ')).toBe('fermentable')
    expect(normalizeProductCategory('malt')).toBe('fermentable')
    expect(normalizeProductCategory('adjunct')).toBe('adjunct')
    expect(normalizeProductCategory(undefined)).toBe('')
  })
})

describe('names', () => {
  it('names a supplier, or says it is unknown', () => {
    const suppliers = [{ id: 7, name: 'Malt House' }] as any
    expect(supplierNameFor(suppliers, 7)).toBe('Malt House')
    expect(supplierNameFor(suppliers, 8)).toBe('Unknown')
  })
})

describe('productsToCsv', () => {
  it('writes a header and one quoted row per product', () => {
    const csv = productsToCsv(
      [
        product({ name: 'Say "malt"', manufacturer: 'A, B', price: 4.5, category: 'malt' }),
        product({ id: 2, in_stock: false, match_status: undefined as any }),
      ],
      (id) => `S${id}`
    )
    const [header, first, second] = csv.split('\n')
    expect(header).toBe(
      'ID,Name,Manufacturer,Category,Price,Currency,In Stock,Supplier,Match Status,Product URL'
    )
    expect(first).toBe(
      '1,"Say ""malt""","A, B",malt,4.5,EUR,Yes,S7,pending,https://example.com/p/1'
    )
    expect(second).toBe('2,Pilsner Malt,,,,EUR,No,S7,pending,https://example.com/p/1')
  })

  it('writes a price of 0 as 0 and quotes category, supplier and URL when they need it (#550)', () => {
    const csv = productsToCsv(
      [
        product({
          price: 0,
          category: 'Malt, base',
          product_url: 'https://example.com/p?a=1,2',
          supplier_id: 3,
        }),
        product({ id: 2, price: undefined }),
      ],
      () => 'Shop "North", SK'
    )
    const rows = parseCsv(csv)
    expect(rows).toHaveLength(3)
    expect(rows[1]).toEqual([
      '1',
      'Pilsner Malt',
      '',
      'Malt, base',
      '0',
      'EUR',
      'Yes',
      'Shop "North", SK',
      'pending',
      'https://example.com/p?a=1,2',
    ])
    // No price is still an empty field, told apart from 0.
    expect(rows[2][4]).toBe('')
    expect(csv.split('\n')[1]).toBe(
      '1,Pilsner Malt,,"Malt, base",0,EUR,Yes,"Shop ""North"", SK",pending,"https://example.com/p?a=1,2"'
    )
  })
})

describe('refusedAsStatus', () => {
  it('says what the status of a refused request means', () => {
    expect(() => refusedAsStatus(new ApiError(500, 'Server Error', null))).toThrow(
      'Something went wrong on the server. Try again in a minute.'
    )
  })

  it('lets anything else through unchanged', () => {
    const offline = new TypeError('Failed to fetch')
    expect(() => refusedAsStatus(offline)).toThrow(offline)
  })
})
