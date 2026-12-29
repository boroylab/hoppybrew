/**
 * Nothing a user can tap is cut off at phone width (#180).
 *
 * The layout's content pane is `min-w-0 overflow-x-clip` (#300): a stray wide
 * element can no longer make the whole page scroll sideways. The price is that
 * overflow is now silent. A button pushed past the right edge is not reachable
 * by scrolling either -- it is simply clipped, and nobody notices until a user
 * on a phone cannot find "Save". The /products header was one such case
 * (#528).
 *
 * This sweep loads every static route at 375x667 with touch (the yardstick of
 * #180 and of dialogPhone.smoke.spec.ts) on the same backend-free stubs as the
 * route sweep, and lists every visible interactive element -- button, a[href],
 * input, select, [role=button], [role=tab] -- whose box starts left of 0 or
 * ends right of the viewport. An element inside an ancestor that scrolls
 * sideways (`overflow-x: auto|scroll` whose content is wider than it) is fine:
 * the user can scroll it into view. That is the pattern for wide tables and
 * tab strips.
 *
 * With empty data most pages show their empty state, so this covers headers,
 * toolbars, filters, tabs and forms -- the parts that do not depend on rows.
 * Dynamic routes (`/recipes/[id]`) are not swept, as in the route sweep.
 *
 * The pages in WITH_ROWS are loaded once more with rows in them, signed in as
 * somebody who may write (#256). There a sideways scroller is no excuse: their
 * rows stack on a phone, and a button found only by scrolling a table sideways
 * is a button nobody finds.
 */
import { expect, test, type BrowserContext, type Page, type Route } from '@playwright/test'
import { discoverRoutes } from './routes'
import { seedSession, stubNetwork } from './stubApi'

const { staticRoutes } = discoverRoutes()

/** Swept signed out: a seeded token redirects /login away. */
const LOGIN_ROUTE = '/login'
const routes = staticRoutes

const VIEWPORT = { width: 375, height: 667 }
/** Sub-pixel rounding is not a cut-off button. */
const TOLERANCE = 0.5

interface Offender {
  /** Accessible name, else text, else a description of the element. */
  name: string
  tag: string
  box: { left: number; right: number; top: number; width: number }
}

/**
 * Known offenders in files other work is editing right now. Each entry is
 * skipped by the sweep until that work lands; then delete the entry. An entry
 * that no longer matches anything is reported as an annotation, not a failure,
 * so the fix landing first does not break this test.
 */
const KNOWN_FAILURES: Array<{
  route: string
  name: RegExp
  file: string
  issue: string
}> = []

/**
 * Every visible interactive element cut off at the left or right edge. With
 * `scrollersCount`, one that is only outside a sideways scroller's view too,
 * except in a row of chips that is made to be pushed (`data-chips`).
 */
const findOffenders = (page: Page, tolerance: number, scrollersCount = false): Promise<Offender[]> =>
  page.evaluate(({ tol, scrollersCount }) => {
    const width = document.documentElement.clientWidth
    const selector =
      'button, a[href], input, select, [role="button"], [role="tab"]'

    const isVisible = (element: Element): boolean => {
      const box = element.getBoundingClientRect()
      if (box.width === 0 || box.height === 0) return false
      // checkVisibility covers display:none, visibility:hidden, opacity:0 and
      // content-visibility anywhere up the tree.
      if (
        !element.checkVisibility({
          visibilityProperty: true,
          opacityProperty: true,
        })
      ) {
        return false
      }
      // Visually hidden on purpose: `sr-only` and its kin (1px and clipped).
      for (let node: Element | null = element; node; node = node.parentElement) {
        const style = getComputedStyle(node)
        if (style.clip && style.clip !== 'auto') return false
        if (style.clipPath && style.clipPath.startsWith('inset(50%')) return false
      }
      // A closed off-canvas panel is inert or aria-hidden, not cut off.
      if (element.closest('[inert], [aria-hidden="true"]')) return false
      return true
    }

    /** True when an ancestor lets the user scroll this element into view. */
    const inSidewaysScroller = (element: Element): boolean => {
      for (
        let node = element.parentElement;
        node && node !== document.documentElement;
        node = node.parentElement
      ) {
        const overflowX = getComputedStyle(node).overflowX
        if (
          (overflowX === 'auto' || overflowX === 'scroll') &&
          node.scrollWidth > node.clientWidth
        ) {
          return true
        }
      }
      return false
    }

    const describe = (element: Element): string => {
      const labelledBy = element.getAttribute('aria-labelledby')
      const byId = labelledBy
        ?.split(/\s+/)
        .map((id) => document.getElementById(id)?.textContent?.trim())
        .filter(Boolean)
        .join(' ')
      const input = element as HTMLInputElement
      const text = (element as HTMLElement).innerText?.replace(/\s+/g, ' ').trim()
      return (
        element.getAttribute('aria-label') ||
        byId ||
        (element.id &&
          document.querySelector(`label[for="${CSS.escape(element.id)}"]`)
            ?.textContent?.trim()) ||
        text ||
        element.getAttribute('title') ||
        input.placeholder ||
        input.name ||
        `<${element.tagName.toLowerCase()} class="${element.getAttribute('class') ?? ''}">`
      ).slice(0, 80)
    }

    return [...document.querySelectorAll(selector)]
      .filter((element) => {
        const box = element.getBoundingClientRect()
        return box.right > width + tol || box.left < -tol
      })
      .filter((element) => isVisible(element) && !(scrollersCount ? element.closest('[data-chips]') : inSidewaysScroller(element)))
      .map((element) => {
        const box = element.getBoundingClientRect()
        return {
          name: describe(element),
          tag: element.tagName.toLowerCase(),
          box: {
            left: Math.round(box.left),
            right: Math.round(box.right),
            top: Math.round(box.top),
            width: Math.round(box.width),
          },
        }
      })
  }, { tol: tolerance, scrollersCount })

const fulfill = (route: Route, body: unknown) =>
  route.fulfill({ status: 200, headers: { 'content-type': 'application/json' }, body: JSON.stringify(body) })

const WRITER = {
  id: 1, username: 'ada', email: 'a@example.test', full_name: 'Ada', role: 'admin',
  is_active: true, is_verified: true, created_at: '2026-01-01T00:00:00Z',
}
const LONG = 'Test Imperial Oatmeal Stout with a rather long name'
const RECIPES = [1, 2].map((id) => ({
  id, name: id === 1 ? LONG : 'Test Pils', type: 'All Grain', beverage_type: 'beer', batch_size: 20,
  style: { name: 'Test Foreign Extra Stout' }, est_color: 30, ibu: 45, abv: 8.4, est_abv: 8.4,
  est_og: 1.085, est_fg: 1.021, og: 1.085, fg: 1.021, hops: [], fermentables: [], yeasts: [], miscs: [],
}))
const wanted = (id: number, name: string, status: string, more: object = {}) => ({
  id, product_id: null, stock_item_id: null, custom_name: name, category: 'fermentable', quantity: 25,
  unit: 'kg', priority: 'high', status, currency: 'EUR', estimated_cost: '40.00',
  created_at: '2026-12-01T12:00:00Z', updated_at: '2026-12-01T12:00:00Z', ...more,
})
const ORDER = {
  order_reference: 'T-ORD-0256', ordered_from_supplier_id: 1, supplier_name: 'Test Malt Shop',
  order_cost: '1234.56', vat_rate: '0.2', ordered_at: '2026-12-01T12:00:00Z',
}
const WANTED = [
  wanted(1, 'Test Pilsner Malt, crushed, vacuum packed', 'wanted'),
  wanted(2, 'Test Munich Malt', 'wanted'),
  wanted(3, 'Test Caramel Malt', 'ordered', ORDER),
  wanted(4, 'Test Roasted Barley', 'shipped', ORDER),
]
const BATCH = {
  id: 1, batch_name: 'Test stout', batch_number: 1, batch_size: 20, status: 'planning', recipe_id: 1,
  beverage_type: 'beer', brew_date: '2026-12-07T11:45:00Z',
  created_at: '2026-12-06T17:45:00Z', updated_at: '2026-12-07T17:45:00Z',
  inventory_fermentables: [
    { id: 1, name: 'Test Pilsner Malt from a long-named maltings', type: 'Grain', amount: 5.25, color: 2, yield_: 80 },
    { id: 2, name: 'Test Roasted Barley', type: 'Grain', amount: 0.4, color: 500, yield_: 70 },
  ],
  inventory_hops: [
    { id: 1, name: 'Test Goldings, whole flowers', amount: 60, alpha: 5.5, use: 'Boil', time: 60 },
    { id: 2, name: 'Test Cascade', amount: 50, alpha: 6.1, use: 'Dry Hop', time: 4320 },
  ],
  inventory_yeasts: [], inventory_miscs: [],
}

const BATCHES = [LONG, 'Test Pils'].map((batch_name, i) => ({
  id: i + 1, batch_name, batch_number: 41 + i, batch_size: 20, status: 'conditioning', recipe_id: 1, brewer: 'Ada',
  beverage_type: 'beer', brew_date: '2026-12-07T11:45:00Z', og: 1.085, fg: 1.021, abv: 8.4,
  created_at: '2026-12-06T17:45:00Z', updated_at: '2026-12-07T17:45:00Z',
}))
const SUPPLIERS = ['Test Homebrew Shop with a long name', 'Test Malt Shop'].map((name, i) => ({
  id: i + 1, name, website_url: 'https://a-rather-long-shop-name.example.test', country_code: 'SK', currency: 'EUR',
  is_active: true, last_scraped_at: '2026-11-28T09:30:00Z', product_count: 1234,
}))
const CATALOGUE = {
  total: 2, answers: 2,
  products: ['Test Pilsner Malt, crushed, vacuum packed, of the North', 'Test Hops'].map((title, i) => ({
    id: i + 1, product_id: i + 1, title, subcategory: i ? 'hops' : 'malts', makers: ['Test Maltings and Sons of the North'],
    picture: null, shops: 4, priced_shops: 3, shop: null, in_stock: true, gone: false,
    lowest: {
      listing_id: i + 1, supplier_id: 1, shop: 'Test Malt Shop', price: 1234.5, currency: 'EUR', eur: 1234.5,
      pack: { g: 25000 }, per: { amount: 1000, unit: 'g' }, per_eur: 49.38, in_stock: true,
    },
  })),
  tree: {
    version: 1, total: 2, tags: [{ key: 'test', label: 'Test tag', count: 2 }],
    categories: ['Ingredients', 'Kegging', 'Cleaning and care', 'Measuring'].map((label, i) => ({
      key: `test-${i}`, label, count: 2, subcategories: [],
    })),
  },
}
const STYLES = ['Test Foreign Extra Stout of the North', 'Test Pils'].map((name, i) => ({
  id: i + 1, name, style_code: '16D', category: 'Test Dark British Beer', subcategory: 'Stout', guideline_source_id: 1,
  beverage_type: 'beer', og_min: 1.056, og_max: 1.075, fg_min: 1.01, fg_max: 1.018, abv_min: 6.3, abv_max: 8,
  ibu_min: 50, ibu_max: 70, color_min_srm: 30, color_max_srm: 40, is_custom: true,
}))
const STOCK = ['Test Pilsner Malt, crushed, vacuum packed', 'Test Cascade'].map((name, i) => ({
  id: i + 1, name, category: i ? 'hop' : 'fermentable', default_unit: 'kg', current_stock: 12.5, current_stock_unit: 'kg',
  reorder_point: 25, average_cost: 1.23, nearest_expiry: '2027-03-01', storage_location: 'Test cellar, second shelf',
  is_low_stock: true, is_active: true, created_at: '2026-12-01T12:00:00Z', updated_at: '2026-12-01T12:00:00Z',
}))
const PURCHASE = {
  id: 1, stock_item_id: 1, stock_item_name: STOCK[0]!.name, transaction_type: 'purchase', quantity: 25, unit: 'kg',
  unit_cost: 1.23, total_cost: 30.75, currency: 'EUR', supplier_name: 'Test Homebrew Shop with a long name',
  transaction_date: '2026-12-01T12:00:00Z', created_at: '2026-12-01T12:00:00Z',
}
const DASHBOARD = {
  total_items: 2, total_value: 1234.5, low_stock_count: 2, expiring_soon_count: 2, low_stock_items: STOCK,
  expiring_soon_items: STOCK, recent_purchases: [PURCHASE], category_breakdown: {},
}
const REFERENCES = [
  { id: 1, name: 'Test brewing water notes', url: 'https://notes.example.test/a/very/long/address/without/any/space/in/it.html', description: 'How to treat the water for a dark beer', category: 'Water' },
]

/** Pages with rows: what to answer, and the buttons that must be in view. */
const WITH_ROWS: Array<{
  route: string
  data: Array<[RegExp, unknown]>
  shows: string
  /** Accessible names, each of which must be there at all. */
  buttons: Array<string | RegExp>
  /** Where the buttons are, when the page has no table. */
  within?: string
  /** The list the page is asked for, where it can show several (`useViewMode`). */
  view?: string
}> = [
  {
    route: '/recipes',
    data: [[/\/api\/recipes(\/summary|\/list|\/)?(\?.*)?$/, RECIPES]],
    shows: LONG,
    buttons: ['Actions: Test Pils', `Actions: ${LONG}`],
  },
  {
    route: '/inventory/shopping-list',
    data: [[/\/api\/inventory\/wanted(\?.*)?$/, WANTED]],
    shows: 'Test Munich Malt',
    buttons: ['Mark as Ordered', 'Delete'],
  },
  {
    route: '/batches/1',
    data: [[/\/api\/batches\/1(\?.*)?$/, BATCH]],
    shows: 'Test Cascade',
    buttons: [/Test Cascade/, /Test Roasted Barley/],
  },
  {
    route: '/batches',
    data: [[/\/api\/batches(\?.*)?$/, BATCHES]],
    shows: LONG,
    buttons: [/Test Pils/],
    view: 'table',
  },
  {
    route: '/suppliers',
    data: [[/\/api\/suppliers(\?.*)?$/, { suppliers: SUPPLIERS }]],
    shows: 'Test Malt Shop',
    buttons: ['Actions: Test Malt Shop', 'Scrape'],
    view: 'table',
  },
  {
    route: '/products',
    data: [
      [/\/api\/suppliers(\?.*)?$/, { suppliers: SUPPLIERS }],
      [/\/api\/supplier-products\/catalogue(\?.*)?$/, CATALOGUE],
    ],
    shows: 'Test Hops',
    buttons: ['Add Product', 'More product actions'],
    within: 'body',
  },
  {
    route: '/beer-styles',
    data: [
      [/\/api\/beer-styles(\?.*)?$/, STYLES],
      [/\/api\/style-guideline-sources(\?.*)?$/, [{ id: 1, name: 'Test guidelines', abbreviation: 'TEST', is_active: true }]],
    ],
    shows: 'Test Pils',
    buttons: [],
    view: 'table',
  },
  {
    route: '/references',
    data: [[/\/api\/references(\?.*)?$/, REFERENCES]],
    shows: 'Test brewing water notes',
    buttons: ['Delete Test brewing water notes'],
    view: 'table',
  },
  {
    route: '/users',
    data: [[/\/api\/users(\?.*)?$/, [WRITER, { ...WRITER, id: 2, username: 'test-brewer-with-a-long-name', full_name: 'Test Brewer', email: 'a-rather-long-address@example.test' }]]],
    shows: 'Test Brewer',
    buttons: [],
  },
  {
    route: '/inventory/manage',
    data: [[/\/api\/inventory\/dashboard(\?.*)?$/, DASHBOARD]],
    shows: 'Test Cascade',
    buttons: ['Purchase'],
  },
  {
    route: '/inventory/manage?search=Test',
    data: [[/\/api\/inventory\/dashboard(\?.*)?$/, DASHBOARD], [/\/api\/inventory\/items(\?.*)?$/, STOCK]],
    shows: 'Test Cascade',
    buttons: ['Purchase'],
  },
]

const signInAsWriter = async (context: BrowserContext, baseURL: string, data: Array<[RegExp, unknown]>) => {
  await seedSession(context)
  await stubNetwork(context, baseURL)
  await context.route('**/api/auth/me', (route) => fulfill(route, WRITER))
  for (const [url, body] of data) await context.route(url, (route) => fulfill(route, body))
}

const settled = async (page: Page) => {
  // Let mounted requests settle and the stubbed data render.
  await page
    .waitForLoadState('networkidle', { timeout: 5_000 })
    .catch((): undefined => undefined)
  await page.evaluate(async () => {
    await document.fonts.ready
    await new Promise<void>((resolve) =>
      requestAnimationFrame(() => requestAnimationFrame(() => resolve()))
    )
  })
}

const format = (route: string, offender: Offender): string =>
  `${route}: ${offender.tag} "${offender.name}" spans x ${offender.box.left}..${offender.box.right} (width ${offender.box.width}) at y ${offender.box.top}; the viewport is 0..${VIEWPORT.width}`

test.describe('phone width: nothing interactive is cut off', () => {
  test.use({ viewport: VIEWPORT, hasTouch: true })

  for (const route of routes) {
    test(`${route} at ${VIEWPORT.width}px`, async ({ context, page, baseURL }) => {
      if (route !== LOGIN_ROUTE) await seedSession(context)
      await stubNetwork(context, baseURL as string)

      await page.goto(route, { waitUntil: 'domcontentloaded' })
      await expect(page.locator('#__nuxt > *').first()).toBeAttached()
      await settled(page)

      const offenders = await findOffenders(page, TOLERANCE)
      const known = KNOWN_FAILURES.filter((entry) => entry.route === route)
      const unexpected = offenders.filter(
        (offender) => !known.some((entry) => entry.name.test(offender.name))
      )
      for (const entry of known) {
        const seen = offenders.some((offender) => entry.name.test(offender.name))
        test.info().annotations.push({
          type: seen ? 'known failure' : 'known failure no longer seen',
          description: `${entry.name} in ${entry.file} (${entry.issue})${
            seen ? '' : ': delete its KNOWN_FAILURES entry'
          }`,
        })
      }

      expect(
        unexpected.map((offender) => format(route, offender)),
        `${route} has interactive elements cut off at ${VIEWPORT.width}px`
      ).toEqual([])
    })
  }

  for (const { route, data, shows, buttons, within, view } of WITH_ROWS) {
    test(`${route} with rows at ${VIEWPORT.width}px`, async ({ context, page, baseURL }) => {
      await signInAsWriter(context, baseURL as string, data)
      if (view) {
        await context.addInitScript(
          ([key, value]) => localStorage.setItem(key!, value!),
          [`hoppybrew_viewmode_${route.slice(1)}`, view]
        )
      }
      await page.goto(route, { waitUntil: 'domcontentloaded' })
      await expect(page.getByText(shows).filter({ visible: true }).first()).toBeVisible({ timeout: 15_000 })
      await settled(page)
      for (const name of buttons) {
        await expect(page.locator(within ?? 'table').getByRole('button', { name }).first()).toBeVisible()
      }
      const shots = process.env.PHONE_ROWS_SHOTS
      if (shots) await page.screenshot({ path: `${shots}/rows${route.replace(/[^\w]/g, '-')}.png`, fullPage: true })

      const wide = await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)
      expect(wide, `${route} scrolls sideways`).toBeLessThanOrEqual(0)
      const offenders = await findOffenders(page, TOLERANCE, true)
      expect(
        offenders.map((offender) => format(route, offender)),
        `${route} has buttons outside the screen at ${VIEWPORT.width}px`
      ).toEqual([])
    })
  }

  test('coverage: the sweep sees the routes', () => {
    expect(routes.length).toBeGreaterThan(20)
  })
})
