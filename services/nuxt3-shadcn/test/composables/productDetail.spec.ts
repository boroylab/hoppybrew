/**
 * The product view's pure helpers (#66), split out of
 * pages/products/[id]/index.vue: aliases, the detail-refresh test, the
 * inventory summary and the date format.
 */
import { describe, expect, it } from 'vitest'

import {
  editableProductAliases,
  formatProductDate,
  isBadImageUrl,
  linkedInventorySummary,
  looksCzech,
  mergeProductAliases,
  productNeedsDetailRefresh,
} from '@/composables/productDetail'

describe('aliases', () => {
  it('reads the product_data aliases, trimmed, strings only', () => {
    expect(editableProductAliases({ product_data: { aliases: [' Pils ', '', 3, 'Pilsen'] } } as any)).toEqual(['Pils', 'Pilsen'])
    expect(editableProductAliases({ product_data: { aliases: 'Pils' } } as any)).toEqual([])
    expect(editableProductAliases({} as any)).toEqual([])
    expect(editableProductAliases(null)).toEqual([])
  })

  it('adds comma-separated aliases, skipping case-insensitive repeats, sorted', () => {
    const current = ['Pils', 'Pilsen Malt']
    expect(mergeProductAliases(current, 'pils, Bohemian Pils,  Base malt ,,')).toEqual([
      'Base malt',
      'Bohemian Pils',
      'Pils',
      'Pilsen Malt',
    ])
    expect(current).toEqual(['Pils', 'Pilsen Malt'])
    expect(mergeProductAliases([], 'a, A')).toEqual(['a'])
  })
})

describe('productNeedsDetailRefresh', () => {
  const complete = { image_url: 'https://x/p.jpg', description: 'A malt.', package_size: '25 kg' } as any

  it('leaves a complete product alone', () => {
    expect(productNeedsDetailRefresh(complete)).toBe(false)
  })

  it('refreshes for a missing field, a bad image or a Czech description', () => {
    expect(productNeedsDetailRefresh({ ...complete, image_url: null })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, description: '' })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, package_size: null })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, image_url: 'https://x/woocommerce-placeholder.png' })).toBe(true)
    expect(productNeedsDetailRefresh({ ...complete, description: 'Světlý slad' })).toBe(true)
  })

  it('knows a bad image and Czech text', () => {
    expect(isBadImageUrl(undefined)).toBe(true)
    expect(isBadImageUrl('   ')).toBe(true)
    expect(isBadImageUrl('data:image/png;base64,xx')).toBe(true)
    expect(isBadImageUrl('https://x/logo.SVG')).toBe(true)
    expect(isBadImageUrl('https://x/placeholder.jpg')).toBe(true)
    expect(isBadImageUrl('https://x/pils.jpg')).toBe(false)
    expect(looksCzech('Plzeňský slad')).toBe(true)
    expect(looksCzech('Pilsner malt')).toBe(false)
    expect(looksCzech(null)).toBe(false)
  })
})

describe('linkedInventorySummary', () => {
  it('is null without items', () => {
    expect(linkedInventorySummary([])).toBeNull()
  })

  it('adds the stock in the first unit and finds the nearest expiry', () => {
    expect(
      linkedInventorySummary([
        { current_stock: 25000, current_stock_unit: 'g', nearest_expiry: '2027-06-30' },
        { current_stock: '12500' as any, nearest_expiry: '2027-03-15' },
        { current_stock: null, nearest_expiry: null },
      ])
    ).toEqual({ totals: [{ quantity: 37500, unit: 'g' }], nearestExpiry: '2027-03-15' })
    expect(linkedInventorySummary([{ default_unit: 'kg' }])).toEqual({ totals: [{ quantity: 0, unit: 'kg' }], nearestExpiry: undefined })
  })

  it('converts what it can and never adds packs to grams', () => {
    expect(linkedInventorySummary([
      { current_stock: 100, current_stock_unit: 'g' },
      { current_stock: 2, current_stock_unit: 'packs' },
      { current_stock: 1, current_stock_unit: 'kg' },
    ])!.totals).toEqual([{ quantity: 1100, unit: 'g' }, { quantity: 2, unit: 'packs' }])
  })
})

describe('formatProductDate', () => {
  it('writes the date and time in the app’s one format, or N/A (2.1.1)', () => {
    expect(formatProductDate(undefined)).toBe('N/A')
    const at = '2026-12-01T09:30:00Z'
    // The browser's locale (lib/dates); the specs read it as en-GB. It was
    // pinned to US English before.
    expect(formatProductDate(at)).toBe('1 Dec 2026, 09:30')
  })
})
