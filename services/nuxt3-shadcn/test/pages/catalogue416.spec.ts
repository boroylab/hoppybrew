/**
 * The Products page and a product's page (#416): one card per product whatever
 * each shop calls it, the same list browsed and searched, and every shop's
 * price on the product. The real pages behind a stubbed `fetch`.
 */
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount, type VueWrapper } from '@vue/test-utils'

import { forgetCatalogue } from '@/composables/useCatalogue'
import { useCurrency } from '@/composables/useCurrency'
import { clearCurrentUser, useCurrentUser } from '@/composables/useCurrentUser'
import { useSupplierScraper } from '@/composables/useSupplierScraper'
import ProductPage from '@/pages/products/[id]/index.vue'
import ProductsPage from '@/pages/products/index.vue'
import { MENU_STUBS } from '../stubs/menu'
import { Icon, NuxtLink } from '../stubs/nuxt-components'

const slot = { template: '<div><slot /></div>' }
const STUBS = {
  Icon, NuxtLink, ...MENU_STUBS,
  Dialog: { props: ['open'], template: '<div v-if="open" role="dialog"><slot /></div>' },
  DialogContent: slot, DialogHeader: slot, DialogTitle: slot, DialogDescription: slot, DialogFooter: slot,
  Select: slot, SelectTrigger: slot, SelectValue: true, SelectContent: slot,
  SelectItem: { props: ['value'], template: '<span class="option" :data-value="value"><slot /></span>' },
}

const price = (listing_id: number, shop: string, eur: number, g: number, more = {}) => ({
  listing_id, supplier_id: listing_id, shop, price: eur, currency: 'EUR', eur, pack: { g },
  per: { amount: 100, unit: 'g' }, per_eur: +((eur / g) * 100).toFixed(4), in_stock: true, ...more,
})
const card = (id: number, title: string, more = {}) => ({
  id, product_id: id, title, subcategory: 'hops', makers: ['Test Farms'], picture: null, shops: 1, priced_shops: 1,
  shop: 'Shop A', lowest: price(id, 'Shop A', 6, 100), in_stock: true, gone: false, ...more,
})
const TREE = {
  version: 1, total: 74,
  categories: [
    { key: 'ingredients', label: 'Ingredients', count: 70, subcategories: [{ key: 'hops', label: 'Hops', count: 62 }, { key: 'malts', label: 'Malts', count: 8 }] },
    { key: 'kegging', label: 'Kegging', count: 4, subcategories: [] },
  ],
  tags: [{ key: 'pellets', label: 'Pellets', count: 12 }],
}
const CITRA = card(5, 'Citra', { shops: 3, priced_shops: 2, lowest: price(5, 'Shop A', 6.4, 100) })
const offer = (one: object, more = {}) => ({
  name: 'Citra', url: 'https://a.test/citra', lowest: false, maker: null, form: 'pellets', label: null, loose: false,
  best_before: null, past: false, harvest: null, old: false, gone: false, inactive: false, main: true, ...one, ...more,
})
const listing = (id: number, shop: string, name: string, more = {}) => ({
  listing_id: id, supplier_id: id, shop, name, url: `https://s${id}.test/x`, priced: true, in_stock: true, gone: false, inactive: false, ...more,
})
const PRODUCT = {
  ...CITRA, listing_id: 6, category: 'Hops', level: 'key', apart: false,
  offers: [
    offer(price(5, 'Shop A', 6.4, 100), { lowest: true }),
    offer(price(5, 'Shop A', 40, 500), { main: false }),
    offer(price(6, 'Shop B', 7.5, 100, { in_stock: false }), { harvest: 2022, old: true, url: 'https://b.test/citra' }),
  ],
  listings: [
    listing(5, 'Shop A', 'Citra 2025 pellets'), listing(6, 'Shop B', 'Chmel Citra granule'),
    listing(7, 'Shop C', 'Hopfen Citra', { priced: false }),
  ],
  replacements: [card(9, 'Mosaic', { fit: 'close' })],
}

let role: string
let answer: Record<string, unknown>
let product: Record<string, unknown>
let asked: { method: string; path: string; query: string; body: unknown }[]
let query: Record<string, string>
let push: ReturnType<typeof vi.fn>
let replace: ReturnType<typeof vi.fn>
let wrapper: VueWrapper<any> | null = null

beforeEach(() => {
  localStorage.clear()
  forgetCatalogue()
  clearCurrentUser()
  role = 'brewer'
  query = {}
  asked = []
  answer = { total: 74, answers: 74, products: [CITRA, card(8, 'Saaz')], tree: TREE }
  product = PRODUCT
  push = vi.fn()
  replace = vi.fn()
  vi.spyOn(console, 'error').mockImplementation(() => {})
  vi.stubGlobal('definePageMeta', () => {})
  vi.stubGlobal('useSupplierScraper', useSupplierScraper)
  vi.stubGlobal('useCurrency', useCurrency)
  vi.stubGlobal('useNuxtApp', () => ({ $toast: { success: vi.fn(), error: vi.fn() } }))
  vi.stubGlobal('useRouter', () => ({ push, replace }))
  vi.stubGlobal('useRoute', () => ({ path: '/products', query, params: { id: '6' } }))
  vi.stubGlobal('fetch', vi.fn(async (input: unknown, init: RequestInit = {}) => {
    const url = new URL(String(input))
    const path = url.pathname.replace(/^\/api/, '')
    asked.push({ method: init.method ?? 'GET', path, query: url.search.slice(1), body: init.body ? JSON.parse(String(init.body)) : null })
    const body: unknown = path.endsWith('/auth/me')
      ? { id: 1, username: 'test-user', email: 'user@example.test', role, is_active: true, is_verified: true, created_at: '2026-01-01T00:00:00Z' }
      : path === '/suppliers' ? { suppliers: [{ id: 5, name: 'Shop A', country_code: 'SK' }, { id: 6, name: 'Shop B', country_code: 'CZ' }] }
        : path === '/supplier-products/catalogue' ? answer
          : path === '/supplier-products/6/catalogue' ? product
            : path === '/supplier-products/6'
              ? { id: 6, supplier_id: 6, name: 'Chmel Citra granule', currency: 'EUR', price: 7.5, in_stock: false, match_status: 'pending', product_url: 'https://b.test/citra', image_url: 'https://b.test/c.jpg', description: 'Citrus and mango.', package_size: '100 g' }
              : []
    return new Response(JSON.stringify(body), { status: 200, headers: { 'Content-Type': 'application/json' } })
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  clearCurrentUser()
  vi.useRealTimers()
  vi.unstubAllGlobals()
  vi.restoreAllMocks()
})

const open = async (page: unknown) => {
  wrapper = mount(page as never, { global: { stubs: STUBS, config: { warnHandler: () => {} } } })
  await flushPromises()
  return wrapper
}
const cards = (page: VueWrapper<any>) => page.findAll('[data-testid="catalogue-card"]')
const button = (page: VueWrapper<any>, text: string) => page.findAll('button').find((one) => one.text().trim() === text)
const browsed = () => asked.filter((one) => one.path === '/supplier-products/catalogue').map((one) => one.query)

describe('the Products page', () => {
  it('shows a product once, with its lowest price and how many shops have it', async () => {
    const page = await open(ProductsPage)
    expect(cards(page)).toHaveLength(2)
    const citra = cards(page)[0]!
    expect(citra.attributes('href')).toBe('/products/5')
    expect(citra.text()).toContain('Citra')
    expect(citra.text()).toContain('Test Farms')
    expect(citra.text()).toContain('€6.40')
    expect(citra.text()).toContain('per 100 g')
    expect(citra.text()).toContain('3 shops')
    expect(cards(page)[1]!.text()).toContain('Shop A')
    expect(page.get('[data-testid="catalogue-count"]').text()).toBe('74 products')
  })

  it('says whose the lowest price is when it is not the chosen shop’s', async () => {
    query = { supplier: '6' }
    answer.products = [CITRA, card(8, 'Saaz', { lowest: price(6, 'Shop B', 5, 100) })]
    const [other, own] = cards(await open(ProductsPage))
    expect(other!.text()).toContain('This price is at Shop A')
    expect(own!.text()).not.toContain('This price is at')
    wrapper!.unmount()
    query = {}
    expect(cards(await open(ProductsPage))[0]!.text()).not.toContain('This price is at')
  })

  it('says it when there is no price, no stock or no maker', async () => {
    answer.products = [
      card(1, 'No price', { lowest: null, priced_shops: 0, makers: [] }),
      card(2, 'No stock', { in_stock: false, makers: ['A', 'B', 'C'] }),
    ]
    const [none, empty] = cards(await open(ProductsPage))
    expect(none!.text()).toContain('No shop shows a price')
    expect(none!.text()).toContain('Hops')
    expect(none!.text()).not.toContain('Not in stock')
    expect(empty!.text()).toContain('Not in stock')
    expect(empty!.text()).toContain('A, B and others')
  })

  it('narrows the same list by a category and by a part of it', async () => {
    const page = await open(ProductsPage)
    await page.get('[data-category="ingredients"] button').trigger('click')
    await flushPromises()
    expect(browsed()).toEqual(['sort=shops&limit=60', 'group=ingredients&sort=shops&limit=60'])
    expect(replace).toHaveBeenLastCalledWith({ query: { group: 'ingredients' } })
    await page.get('[data-subcategory="hops"] button').trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('subcategory=hops&sort=shops&limit=60')
    expect(page.get('[data-testid="catalogue-count"]').text()).toBe('74 products · Hops')
    // The tags are the sizes and forms inside it.
    await button(page, 'Pellets 12')!.trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('subcategory=hops&tag=pellets&sort=shops&limit=60')
  })

  it('searches in the same list, and sets apart what only mentions the words', async () => {
    answer = { total: 2, answers: 1, products: [CITRA, card(8, 'Citra beer kit', { named: true })], tree: TREE }
    const page = await open(ProductsPage)
    vi.useFakeTimers()
    await page.get('input[aria-label="Search products"]').setValue('citra')
    await vi.advanceTimersByTimeAsync(300)
    vi.useRealTimers()
    await flushPromises()
    expect(browsed().at(-1)).toBe('q=citra&sort=shops&limit=60')
    expect(page.get('[data-testid="catalogue-found"]').findAll('[data-testid="catalogue-card"]')).toHaveLength(1)
    const named = page.get('[data-testid="catalogue-named"]')
    expect(named.text()).toContain('These only mention it')
    expect(named.text()).toContain('Citra beer kit')
  })

  it('says so when no product is called that', async () => {
    query = { q: 'citra' }
    answer = { total: 1, answers: 0, products: [card(8, 'Beer kit', { named: true })], tree: TREE }
    expect((await open(ProductsPage)).text()).toContain('No product is called that. These mention it.')
  })

  it('shows more under what is there', async () => {
    const page = await open(ProductsPage)
    answer = { ...answer, products: Array.from({ length: 74 }, (_, i) => card(i + 1, `Hop ${i}`)) }
    const more = page.get('[data-testid="catalogue-more"]')
    expect(more.text()).toBe('Show 60 more')
    await more.trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('sort=shops&limit=120')
    expect(cards(page)).toHaveLength(74)
    expect(page.find('[data-testid="catalogue-more"]').exists()).toBe(false)
  })

  it('finds a way out when nothing is found', async () => {
    query = { q: 'zzz', group: 'ingredients' }
    answer = { total: 0, answers: 0, products: [], tree: { version: 1, total: 0, categories: [], tags: [] } }
    const page = await open(ProductsPage)
    expect(page.text()).toContain('Nothing found')
    // The chosen category stays, so it can be left.
    expect(page.get('[data-category="ingredients"]').text()).toContain('0')
    await button(page, 'Look in all categories')!.trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('q=zzz&sort=shops&limit=60')
    await button(page, 'Show everything')!.trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('sort=shops&limit=60')
  })

  it('offers the first product when there is none at all', async () => {
    answer = { total: 0, answers: 0, products: [], tree: { version: 1, total: 0, categories: [], tags: [] } }
    const page = await open(ProductsPage)
    await button(page, 'Add First Product')!.trigger('click')
    expect(push).toHaveBeenCalledWith('/products/new')
  })

  it('shows what no shop sells any more from the menu, and leaves it again', async () => {
    const page = await open(ProductsPage)
    await page.get('[data-testid="catalogue-gone"]').trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('gone=true&sort=shops&limit=60')
    expect(page.text()).toContain('These are the products no shop sells any more.')
    await page.get('[data-testid="catalogue-gone"]').trigger('click')
    await flushPromises()
    expect(browsed().at(-1)).toBe('sort=shops&limit=60')
  })

  it('leaves a viewer the export and nothing the server would refuse (#767)', async () => {
    const entries = (page: VueWrapper<any>) => page.findAll('button.menu-item').map((one) => one.text())
    const writes = ['Import products from a file', 'Load missing pictures']
    let page = await open(ProductsPage)
    expect(entries(page)).toEqual(expect.arrayContaining([...writes, 'Export this list to a file']))
    expect(button(page, 'Add Product')).toBeTruthy()
    page.unmount()

    role = 'viewer'
    clearCurrentUser()
    page = await open(ProductsPage)
    expect(entries(page)).toEqual(['Export this list to a file', 'Show products no longer sold'])
    expect(button(page, 'Add Product')).toBeUndefined()
  })
})

/** What went on the shopping list: the listing, and what was sent with it. */
const added = () => asked.filter((one) => one.path.startsWith('/inventory/wanted/from-product/'))
  .map((one) => [one.path.split('/').at(-1), one.query])

describe("a product's page", () => {
  it('shows every shop and size in one table, the lowest price marked', async () => {
    const page = await open(ProductPage)
    expect(page.get('h1').text()).toBe('Citra')
    const lowest = page.get('[data-testid="lowest-price"]').text()
    expect(lowest).toContain('€6.40')
    expect(lowest).toContain('at Shop A, 100 g for €6.40')
    const prices = page.get('[data-testid="product-prices"]')
    expect(prices.text()).toContain('Prices in 2 shops')
    const table = prices.get('table')
    expect(table.findAll('thead th').map((one) => one.text())).toEqual(['Shop', '100 g', '500 g'])
    const rows = table.findAll('tbody tr')
    expect(rows.map((one) => one.get('th').text())).toEqual([expect.stringContaining('Shop A'), expect.stringContaining('Shop B')])
    expect(table.findAll('[data-testid="offer-lowest"]').map((one) => one.text())).toEqual([expect.stringContaining('€6.40')])
    // The larger pack says what 100 g of it cost.
    expect(rows[0]!.findAll('td')[1]!.text()).toMatch(/€40\.00.*€8\.00\s*per 100 g/)
    expect(rows[1]!.text()).toContain('Harvest 2022')
    expect(rows[1]!.text()).toContain('Not in stock')
    expect(rows[1]!.findAll('td')[1]!.text()).toBe('–')
    expect(prices.text()).toContain('Also sold by Shop C, without a price.')
  })

  it('names who sells it when no shop shows a price', async () => {
    product = { ...PRODUCT, lowest: null, offers: [], listings: [listing(7, 'Shop C', 'Hopfen Citra', { priced: false })] }
    const page = await open(ProductPage)
    expect(page.get('[data-testid="product-prices"]').text()).toContain('Sold by Shop C.')
    expect(page.get('[data-testid="lowest-price"]').text()).toContain('No shop shows a price')
  })

  it('lists the names the shops use, and takes out one that is something else', async () => {
    const page = await open(ProductPage)
    const names = page.get('[data-testid="product-names"]')
    for (const name of ['Citra 2025 pellets', 'Chmel Citra granule', 'Hopfen Citra']) expect(names.text()).toContain(name)
    await names.findAll('[data-testid="listing-apart"]')[2]!.trigger('click')
    await flushPromises()
    expect(asked.find((one) => one.method === 'PUT')).toMatchObject({ path: '/supplier-products/7/apart', body: { apart: true } })
  })

  it('puts a product that stands on its own back with the others', async () => {
    product = { ...PRODUCT, apart: true, listings: [listing(6, 'Shop B', 'Chmel Citra granule')] }
    const page = await open(ProductPage)
    await button(page, 'Put it back with the others')!.trigger('click')
    await flushPromises()
    expect(asked.find((one) => one.method === 'PUT')).toMatchObject({ path: '/supplier-products/6/apart', body: { apart: false } })
  })

  it('offers every pack for the shopping list with its own price, the cheapest first', async () => {
    const page = await open(ProductPage)
    await button(page, 'Add to Shopping List')!.trigger('click')
    const dialog = page.get('[role="dialog"]')
    const which = dialog.findAll('.option').filter((one) => /^\d/.test(one.attributes('data-value')!)).map((one) => one.text())
    expect(which).toEqual([
      'Shop A · €6.40 · Citra 2025 pellets', 'Shop A · €40.00 · Citra 500 g', 'Shop B · €7.50 · Chmel Citra granule',
      'Shop C · No price · Hopfen Citra',
    ])
    await button(page, 'Add to List')!.trigger('click')
    await flushPromises()
    expect(added()).toEqual([['5', 'quantity=1&priority=normal']])
  })

  it('puts the pack with the lowest price on the list, not the listing it stands in', async () => {
    product = {
      ...PRODUCT,
      offers: [
        offer(price(5, 'Shop A', 12.5, 250), { main: false, lowest: true }),
        offer(price(5, 'Shop A', 6.4, 100)),
        // A size the shop does not say: it cannot be told apart on the list.
        offer({ ...price(5, 'Shop A', 3, 100), pack: {}, per: null, per_eur: null }, { main: false, label: 'Large' }),
      ],
      listings: [listing(5, 'Shop A', 'Citra 2025 pellets')],
    }
    const page = await open(ProductPage)
    await button(page, 'Add to Shopping List')!.trigger('click')
    const which = page.get('[role="dialog"]').findAll('.option').filter((one) => /^\d/.test(one.attributes('data-value')!))
    expect(which.map((one) => one.text())).toEqual(['Shop A · €12.50 · Citra 250 g', 'Shop A · €6.40 · Citra 2025 pellets'])
    await button(page, 'Add to List')!.trigger('click')
    await flushPromises()
    expect(added()).toEqual([['5', 'quantity=1&priority=normal&pack_amount=250&pack_unit=g']])
  })

  it('says the size of a pack that is measured another way (#416)', async () => {
    product = {
      ...PRODUCT,
      offers: [
        offer(price(5, 'Shop A', 6.4, 100), { lowest: true }), offer(price(5, 'Shop A', 40, 500), { main: false }),
        offer({ ...price(6, 'Shop B', 3, 100), pack: { ml: 40 }, per: null, per_eur: null }),
        offer({ ...price(7, 'Shop C', 3, 100), pack: {}, per: null, per_eur: null }),
      ],
    }
    const table = (await open(ProductPage)).get('[data-testid="product-prices"] table')
    expect(table.findAll('thead th').map((one) => one.text())).toEqual(['Shop', '100 g', '500 g', '40 ml', 'Size not stated'])
    expect(table.findAll('tbody tr')[1]!.findAll('td').map((one) => one.text().slice(0, 5))).toEqual(['–', '–', '€3.00', '–'])
  })

  it('does not count a shop that is deactivated, and says its price may be old', async () => {
    product = {
      ...PRODUCT, shops: 1, priced_shops: 1,
      offers: [offer(price(5, 'Shop A', 6.4, 100), { lowest: true }), offer(price(6, 'Shop B', 2, 100), { inactive: true })],
      listings: [
        listing(5, 'Shop A', 'Citra 2025 pellets'), listing(6, 'Shop B', 'Chmel Citra granule', { inactive: true }),
        listing(7, 'Shop C', 'Hopfen Citra', { priced: false, inactive: true }),
      ],
    }
    const prices = (await open(ProductPage)).get('[data-testid="product-prices"]')
    expect(prices.text()).toContain('Prices in 1 shop')
    expect(prices.text()).not.toContain('Also sold by')
    const rows = prices.findAll('tbody tr')
    expect(rows[0]!.text()).not.toContain('Deactivated shop')
    expect(rows[1]!.text()).toContain('Deactivated shop, the price may be old')
  })

  it('shows what can replace it and what the opened shop says', async () => {
    const page = await open(ProductPage)
    const instead = page.get('[data-testid="product-replacements"]')
    expect(instead.get('a').attributes('href')).toBe('/products/9')
    expect(instead.text()).toContain('Close to it')
    expect(page.get('#from-the-shop').text()).toBe('From Shop B')
    expect(page.text()).toContain('Citrus and mango.')
  })

  it('offers a viewer nothing the server would refuse', async () => {
    role = 'viewer'
    await useCurrentUser().load() // as the app around the page does
    const page = await open(ProductPage)
    expect(button(page, 'Add to Shopping List')).toBeUndefined()
    expect(button(page, 'Edit Product')).toBeUndefined()
    for (const id of ['product-delete', 'product-refresh', 'listing-apart', 'listing-list']) {
      expect(page.find(`[data-testid="${id}"]`).exists(), id).toBe(false)
    }
  })
})
