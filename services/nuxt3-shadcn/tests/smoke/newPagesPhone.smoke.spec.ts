/**
 * The pages added on 11-13 Dec (#688, #696, #703) on a phone (#180).
 *
 * At 390px, on the route sweep's stubs plus a few rows of made-up data:
 *
 *   - the order list shows what each order cost (the total was `hidden` below
 *     `sm`), and the white status labels reach WCAG AA (4.5:1);
 *   - a product with a long name keeps its match-status badge on the screen;
 *   - the Spending page's per-supplier rows keep the country and the order
 *     count in view when the supplier's name is long (`truncate` cut both),
 *     and the count does not break between the number and "order".
 */
import { expect, test, type BrowserContext, type Locator, type Page, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const row = (id: number, ref: string, status: string, cost: string, supplier: string) => ({
  id,
  product_id: null,
  stock_item_id: null,
  custom_name: `Test item ${id}`,
  category: 'hop',
  quantity: 2,
  unit: 'pcs',
  priority: 'normal',
  status,
  order_reference: ref,
  order_cost: cost,
  vat_rate: '0.2',
  currency: 'EUR',
  ordered_from_supplier_id: id,
  supplier_name: supplier,
  ordered_at: '2026-12-01T12:00:00Z',
  shipped_at: status === 'ordered' ? null : '2026-12-02T12:00:00Z',
  received_at: status === 'received' ? '2026-12-04T12:00:00Z' : null,
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
})
const ROWS = [
  row(1, 'T-ORD-0001', 'ordered', '19.80', 'Test Brauerei Versand'),
  row(2, 'T-ORD-0002', 'shipped', '12.40', 'Test Lúpulo e Malte Lda'),
  row(3, 'T-ORD-0003', 'received', '46.90', 'Test Sörfőző Webáruház Kft.'),
]

const PRODUCT = {
  id: 6,
  name: 'Pale Ale maláta 1 kg (őrölt, vákuumcsomagolt)',
  product_url: 'https://shop.example/6',
  category: 'malt',
  price: '890.00',
  currency: 'HUF',
  package_size: '1 kg',
  in_stock: true,
  match_status: 'pending',
  manually_reviewed: false,
  supplier_id: null,
  first_seen_at: '2026-12-01T12:00:00Z',
  last_seen_at: '2026-12-01T12:00:00Z',
  created_at: '2026-12-01T12:00:00Z',
  updated_at: '2026-12-01T12:00:00Z',
}

const HUF = (price: number, g: number) => ({
  price, currency: 'HUF', eur: price / 400, pack: { g }, per: { amount: 1000, unit: 'g' }, per_eur: (price / 400 / g) * 1000,
})
const SHOPS = ['Test Lúpulo e Malte Lda', 'Test Sörfőző Webáruház Kft.']
const CATALOGUE_PRODUCT = {
  id: 6, listing_id: 6, product_id: 1, title: 'Pale Ale maláta (őrölt, vákuumcsomagolt)', category: 'Malts', subcategory: 'malts',
  makers: ['Test Mälzerei des Nordens', 'Test Maltings'], picture: null, shops: 2, priced_shops: 2, shop: null, in_stock: true,
  gone: false, apart: false, level: 'similar', replacements: [],
  lowest: { listing_id: 6, supplier_id: 1, shop: SHOPS[0], in_stock: true, ...HUF(17800, 25000) },
  offers: SHOPS.flatMap((shop, i) => [1000, 5000, 25000].map((g) => ({
    listing_id: 6 + i, supplier_id: 1 + i, shop, name: PRODUCT.name, url: 'https://shop.example/6', in_stock: i === 0,
    lowest: i === 0 && g === 25000, maker: 'Test Mälzerei des Nordens', form: null, label: null, loose: false,
    best_before: '2027-06-30', past: false, harvest: null, old: false, gone: false, ...HUF((890 + 100 * i) * (g / 1000), g),
  }))),
  listings: SHOPS.map((shop, i) => ({
    listing_id: 6 + i, supplier_id: 1 + i, shop, name: PRODUCT.name, url: 'https://shop.example/6', priced: true,
    in_stock: true, gone: false,
  })),
}

const money = (gross: number) => ({ gross, ex_vat: +(gross / 1.27).toFixed(2), vat: +(gross - gross / 1.27).toFixed(2) })
const SPENDING_GROUPS = [{ key: 'ingredients', label: 'Ingredients', ...money(68.2), orders: 2, lines: 6 }]
const SPENDING = {
  currency: 'EUR',
  all_time: { ...money(68.2), orders: 2, lines: 6 },
  pending: { ...money(0), orders: 0, lines: 0 },
  uncosted_lines: 0,
  first_ordered_at: '2026-10-03T00:00:00+00:00',
  last_ordered_at: '2026-11-28T00:00:00+00:00',
  // Ten years: more columns than a phone is wide.
  by_year: ['2017', '2026'].map((year) => ({
    key: year, label: year, ...money(68.2), orders: 2, lines: 6,
    by_supplier: [], by_country: [], by_group: SPENDING_GROUPS,
  })),
  by_supplier: [
    { key: '4', supplier_id: 4, label: 'Test Sörfőző Webáruház Kft.', country: 'HU', ...money(46.9), orders: 1, lines: 4 },
    { key: '1', supplier_id: 1, label: 'Test Brauerei Versand', country: 'DE', ...money(21.3), orders: 1, lines: 2 },
  ],
  by_country: [],
  by_group: SPENDING_GROUPS,
  by_category: [],
  brewed: { by_year: [{ year: 2026, litres: 40, batches: 2 }], before_first_order: { litres: 0, batches: 0 } },
  bought_again: [{
    key: 'name:1:kit', name: 'Test Weizen Komplettpaket für 20 Liter mit Hefe', category: 'misc', product_id: null,
    supplier: 'Test Brauerei Versand', per: { quantity: 1, unit: 'pcs' },
    orders: ['2017-10-03', '2026-10-03'].map((day) => ({
      ordered_at: `${day}T12:00:00+00:00`, order_reference: day, supplier_id: 1, gross: 21.3, ex_vat: 17.75,
    })),
  }],
}

const withData = async (context: BrowserContext, baseURL: string) => {
  await seedSession(context)
  await stubNetwork(context, baseURL)
  await context.route(/\/api\/inventory\/wanted(\?.*)?$/, (route) => {
    const received = new URL(route.request().url()).searchParams.get('status') === 'received'
    return fulfill(route, ROWS.filter((r) => (r.status === 'received') === received))
  })
  await context.route(/\/api\/supplier-products\/6(\?.*)?$/, (route) => fulfill(route, PRODUCT))
  await context.route(/\/api\/supplier-products\/6\/catalogue$/, (route) => fulfill(route, CATALOGUE_PRODUCT))
  await context.route(/\/api\/inventory\/spending(\?.*)?$/, (route) => fulfill(route, SPENDING))
}

const settle = async (page: Page) => {
  await page.waitForLoadState('networkidle', { timeout: 5_000 }).catch(() => undefined)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise<void>((resolve) => requestAnimationFrame(() => requestAnimationFrame(() => resolve())))
  })
}

/** WCAG contrast of the element's text on what is behind it (translucent layers composited). */
const contrastOf = (locator: Locator) =>
  locator.evaluate((element) => {
    type Rgba = { r: number; g: number; b: number; a: number }
    const parse = (value: string): Rgba => {
      const [r, g, b, a = 1] = (value.match(/[\d.]+/g) ?? []).map(Number)
      return { r, g, b, a }
    }
    const over = (top: Rgba, below: Rgba): Rgba => ({
      r: top.r * top.a + below.r * (1 - top.a),
      g: top.g * top.a + below.g * (1 - top.a),
      b: top.b * top.a + below.b * (1 - top.a),
      a: 1,
    })
    const background = (el: Element | null): Rgba => {
      if (!el) return { r: 255, g: 255, b: 255, a: 1 }
      const own = parse(getComputedStyle(el).backgroundColor)
      const below = background(el.parentElement)
      return own.a > 0 ? over(own, below) : below
    }
    const luminance = ({ r, g, b }: Rgba) => {
      const f = (v: number) => {
        const c = v / 255
        return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
      }
      return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b)
    }
    const bg = background(element)
    const fg = over(parse(getComputedStyle(element).color), bg)
    const [hi, lo] = [luminance(fg), luminance(bg)].sort((x, y) => y - x)
    return (hi + 0.05) / (lo + 0.05)
  })

/** Whether an ancestor that hides its overflow cuts part of the element off. */
const isClipped = (locator: Locator) =>
  locator.evaluate((element) => {
    const box = element.getBoundingClientRect()
    for (let a = element.parentElement; a; a = a.parentElement) {
      const cs = getComputedStyle(a)
      if (cs.overflowX === 'visible' && cs.overflowY === 'visible') continue
      const clip = a.getBoundingClientRect()
      if (box.left < clip.left - 1 || box.right > clip.right + 1) return true
    }
    return box.right > window.innerWidth + 1
  })

test.describe('new pages on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true, isMobile: true })

  test('the order list shows each total, and its status labels read at 4.5:1', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/inventory/orders', { waitUntil: 'domcontentloaded' })
    await expect(page.getByText('T-ORD-0001').first()).toBeVisible()
    await settle(page)

    for (const ref of ['T-ORD-0001', 'T-ORD-0002', 'T-ORD-0003']) {
      const card = page.getByTestId('order-card').filter({ hasText: ref }).first()
      await expect(card.getByText(/€/).first(), `${ref} shows what it cost`).toBeVisible()
    }
    const failing: string[] = []
    for (const label of ['Ordered', 'Shipped', 'Received']) {
      const badge = page.getByTestId('order-card').getByText(label, { exact: true }).first()
      await expect(badge).toBeVisible()
      const ratio = await contrastOf(badge)
      if (ratio < 4.5) failing.push(`${label} ${ratio.toFixed(2)}:1`)
    }
    expect(failing).toEqual([])
  })

  test('a product with long names and three sizes fits the screen', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/products/6', { waitUntil: 'domcontentloaded' })
    await expect(page.getByRole('heading', { name: /Pale Ale/ })).toBeVisible()
    await settle(page)

    const lowest = page.getByText('Lowest price', { exact: true }).filter({ visible: true })
    await expect(lowest).toHaveCount(1)
    expect(await isClipped(lowest), 'the lowest price runs off the card').toBe(false)
    expect(await isClipped(page.getByRole('heading', { name: /Pale Ale/ })), 'the name runs off the card').toBe(false)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), 'the page scrolls sideways').toBeLessThanOrEqual(0)
  })

  test('Spending with ten years fits, with the newest year in view', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/inventory/spending', { waitUntil: 'domcontentloaded' })
    const newest = page.locator('[data-test="year-2026"]')
    await expect(newest).toBeVisible()
    await settle(page)
    const box = await newest.boundingBox()
    expect((box?.x ?? 9999) + (box?.width ?? 0)).toBeLessThanOrEqual(page.viewportSize()?.width ?? 0)
    // The oldest is there too, to the left.
    expect((await page.locator('[data-test="year-2017"]').boundingBox())?.x ?? 0).toBeLessThan(0)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)

    const row = page.locator('[data-test="prices"] button[aria-expanded]')
    await row.click()
    await expect(page.getByRole('link', { name: 'Order 2017-10-03' })).toBeVisible()
    expect(await page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })

  test('Spending keeps a long supplier name\'s country and order count in view', async ({ context, page, baseURL }) => {
    await withData(context, baseURL as string)
    await page.goto('/inventory/spending', { waitUntil: 'domcontentloaded' })
    const supplierRow = page.locator('[data-test="supplier-4"]')
    await expect(supplierRow).toBeVisible()
    await settle(page)

    for (const text of ['HU', '1 order']) {
      const el = supplierRow.getByText(text, { exact: true })
      await expect(el).toBeVisible()
      expect(await isClipped(el), `"${text}" is cut off`).toBe(false)
    }
    // "1 order" stays on one line (a 12px line is 16px high), not "1" / "order".
    const count = await supplierRow.getByText('1 order', { exact: true }).boundingBox()
    expect(count?.height ?? 0).toBeLessThan(24)
  })
})
