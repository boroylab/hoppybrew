/**
 * Pages with figures on a phone, with a long name in them: every figure is on
 * the screen, inside its card, and what a finger presses is big enough.
 *
 *   - the dashboard grew to its longest batch name, and the right half of every
 *     card was cut off without a way to scroll to it;
 *   - the yearly record's Litres ran past the edge of the sheet;
 *   - the readings table was twice as wide as the screen (#256);
 *   - the Brew Schedule had three 22px buttons side by side, one of which
 *     deleted the task at once;
 *   - the question marks beside the figures did nothing on a tap;
 *   - on a tablet, Delete stood beside the card of an equipment profile.
 *
 * On the route sweep's stubs. Set PHONE_FIGURES_SHOTS=<dir> to keep pictures.
 */
import { expect, test, type Page, type Route } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

const LONG = 'Test Imperial Oatmeal Stout from the Lower Mill, second try'
const NOW = '2026-12-20T12:00:00Z'
const none = { sample_size: 0, mean_delta: null as number | null, last_planned: null as number | null, last_actual: null as number | null }
const TEN = Array.from({ length: 10 }, (_, i) => i)

const SUMMARY = {
  generated_at: NOW, today: '2026-12-20',
  attention: [{ kind: 'device_quiet', severity: 'warning', title: `${LONG} has stopped reporting`, detail: 'Last reading 7 h ago.', link: '/batches/1' }],
  vessels: [{
    device_id: 1, device_name: 'Hydrometer 1', device_type: 'ispindel', batch_id: 1, batch_name: LONG, batch_status: 'fermenting',
    plan_status: 'no_profile', step: null as unknown, next_step: null as unknown, gravity: 1.012, gravity_at: NOW, temperature_c: 19.2,
    temperature_at: NOW, pressure_bar: null as number | null, target_temperature_c: null as number | null, temperature_delta_c: null as number | null,
    og: 1.06, og_source: 'measured', attenuation_pct: 81, abv_pct: 6.9, battery_v: 4.1, battery_low: false, last_seen_at: NOW,
    interval_s: 900, quiet: false, series: [] as unknown[],
  }],
  upcoming: [{ task_id: 1, batch_id: 1, batch_name: LONG, title: 'Package / Keg', date: '2026-12-24', days_until: 4, is_milestone: true, milestone_type: 'keg_day' }],
  pipeline: [{ status: 'fermenting', label: 'Fermenting', litres: 20, batches: [{ id: 1, name: LONG, batch_number: 1, litres: 20, brew_date: NOW }] }],
  figures: {
    year: 2026, litres_ytd: 1114.5, batches_ytd: 60, litres_by_month: Array(12).fill(92),
    next_ready: { batch_id: 1, batch_name: LONG, date: '2026-12-27', days_until: 7 }, og: none, fg: none, volume: none,
    attenuation: { sample_size: 0, mean_pct: null as number | null }, efficiency: { sample_size: 0, mean_pct: null as number | null },
    stock: { total_items: 53, total_value: 1234.5, low_stock_count: 1, expiring_soon_count: 0, shopping_count: 0, shopping_estimated_cost: null as number | null },
  },
  system: { devices_assigned: 1, devices_reporting: 1, ntfy: { configured: false, enabled: false, last_status: null as string | null, last_sent_at: null as string | null }, app_version: '0' },
  counts: { recipes: 3, batches: 60 },
}
const batch = (id: number, status: string) => ({
  id, batch_name: LONG, batch_number: 41, batch_size: 20, status, recipe_id: 1, brewer: 'Ada', beverage_type: id === 9 ? 'cider' : 'beer',
  brew_date: '2026-12-15T12:00:00Z', fermentation_started_at: '2026-12-15T18:00:00Z', packaged_volume: 118.5,
  created_at: '2026-12-01T12:00:00Z', updated_at: NOW,
})
const READINGS = TEN.map((i) => ({
  id: i + 1, batch_id: 1, device_id: null as number | null, source: 'manual', timestamp: `2026-12-1${i}T14:05:00Z`, gravity: 1.06 - i / 250,
  temperature: 19.4, ph: 4.45, pressure_bar: 0.7, notes: 'From the tap, a little CO2, again tomorrow', excluded: false, raw: null as unknown,
  created_at: NOW,
}))
const TASKS = [
  { id: 1, title: 'Order malt and hops from both shops at once', parent_id: null as number | null, is_milestone: true, milestone_type: 'brew_day' as string | null },
  { id: 2, title: 'Call the shop about the yeast', parent_id: 1, is_milestone: false, milestone_type: null },
].map((task, i) => ({ batch_id: 3, scheduled_date: '2026-12-21', duration_days: null as number | null, completed_at: null as string | null, notes: null as string | null, sort_order: i, ...task }))

const DATA: Array<[RegExp, unknown]> = [
  [/\/api\/auth\/me(\?.*)?$/, { id: 1, username: 'ada', email: 'a@example.test', role: 'admin', is_active: true, is_verified: true }],
  [/\/api\/dashboard\/summary/, SUMMARY],
  [/\/api\/batches(\?.*)?$/, [batch(1, 'fermenting'), { ...batch(9, 'conditioning'), batch_name: `Weizendoppelbockundrauchbier ${LONG}` }]],
  [/\/api\/batches\/1(\?.*)?$/, batch(1, 'fermenting')],
  [/\/api\/batches\/3(\?.*)?$/, { ...batch(3, 'planning'), inventory_fermentables: [], inventory_hops: [], inventory_miscs: [], inventory_yeasts: [] }],
  [/\/api\/batches\/1\/fermentation\/readings/, READINGS],
  [/\/api\/batches\/3\/tasks(\?.*)?$/, TASKS],
]

/** What ends right of the screen, or right of the bordered card it is in. */
const cutOff = (page: Page, within = 'body') =>
  page.locator(within).first().evaluate((root) => {
    const width = document.documentElement.clientWidth
    return [...root.querySelectorAll<HTMLElement>('button, a, td, p, span, h1, h2, h3')]
      .filter((el) => el.checkVisibility({ opacityProperty: true, visibilityProperty: true }) && el.innerText?.trim())
      .filter((el) => {
        const box = el.getBoundingClientRect()
        const card = el.closest('[data-testid="record-sheet"]')?.getBoundingClientRect()
        // Inside a name that is cut short with dots, the rest is out of sight on purpose.
        return box.width > 1 && !el.parentElement?.closest('.truncate') && (box.right > width + 1 || (card && box.right > card.right + 1))
      })
      .map((el) => `${el.innerText.trim().slice(0, 40)} ends at ${Math.round(el.getBoundingClientRect().right)} of ${width}`)
  })

test.use({ hasTouch: true, isMobile: true })

for (const width of [360, 390]) {
  test.describe(`figures at ${width}px`, () => {
    test.use({ viewport: { width, height: 800 } })

    test.beforeEach(async ({ context, baseURL }) => {
      await seedSession(context)
      await stubNetwork(context, baseURL as string)
      for (const [url, body] of DATA) {
        await context.route(url, (route: Route) =>
          route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(body) }))
      }
    })
    test.afterEach(async ({ page }, info) => {
      const shots = process.env.PHONE_FIGURES_SHOTS
      if (shots) await page.screenshot({ path: `${shots}/${info.title.replace(/\W+/g, '-')}-${width}.png`, fullPage: true })
    })

    test('the dashboard', async ({ page }) => {
      await page.goto('/dashboard')
      await expect(page.getByTestId('lane-fermenting')).toBeVisible()
      expect(await cutOff(page)).toEqual([])
    })

    test('the yearly record', async ({ page }) => {
      await page.goto('/batches/record')
      await expect(page.getByTestId('record-total')).toBeVisible()
      expect(await cutOff(page)).toEqual([])
    })

    test('the readings table', async ({ page }) => {
      await page.goto('/batches/1')
      await page.getByRole('button', { name: /^Readings/ }).or(page.getByRole('tab', { name: /^Readings/ })).first().click()
      const table = page.getByTestId('readings-table')
      await expect(table.getByText('1.060')).toBeVisible()
      const sideways = await table.evaluate((el) => el.parentElement!.scrollWidth - el.parentElement!.clientWidth)
      expect(sideways).toBeLessThanOrEqual(0)
      expect(await cutOff(page, '[data-testid="readings-table"]')).toEqual([])
      await expect(table.getByRole('button', { name: 'Edit reading 1', exact: true })).toBeVisible()
      // The order can still be turned round.
      const first = table.locator('tbody tr').first()
      const newest = await first.innerText()
      await table.getByRole('button', { name: /^Time/ }).filter({ visible: true }).click()
      await expect(first).not.toHaveText(newest)
    })

    test('the brew schedule', async ({ page }) => {
      await page.goto('/batches/3')
      const rows = page.getByTestId('schedule-task-row')
      await expect(rows).toHaveCount(2)
      const small = await rows.locator('button').evaluateAll((buttons) =>
        buttons.map((b) => ({ name: b.getAttribute('aria-label') ?? b.textContent, box: b.getBoundingClientRect() }))
          .filter(({ box }) => box.width < 39.5 || box.height < 39.5)
          .map(({ name, box }) => `${name}: ${Math.round(box.width)}x${Math.round(box.height)}`))
      expect(small).toEqual([])

      await rows.first().getByTestId('task-menu').click()
      await page.getByTestId('task-menu-subtask').click()
      await expect(page.getByRole('textbox', { name: 'Sub-task title' })).toBeFocused()

      await rows.first().getByTestId('task-menu').click()
      await page.getByTestId('task-menu-delete').click()
      await expect(page.getByRole('alertdialog')).toContainText('Order malt and hops')
      await page.keyboard.press('Escape')
      await expect(rows).toHaveCount(2)
      await expect(rows.first().getByTestId('task-menu')).toBeFocused()
    })

    test('a question mark answers a tap', async ({ page }) => {
      await page.goto('/batches/3')
      await page.getByRole('button', { name: 'About: Mash Water' }).tap()
      await expect(page.getByRole('tooltip')).toContainText('Water for mashing')
    })

    test('a dialog from the menu gives focus back to its dots', async ({ page }) => {
      await page.goto('/batches/1')
      const dots = page.getByRole('button', { name: 'Batch actions' })
      await dots.click()
      await page.getByRole('menuitem', { name: 'Edit Batch Details' }).click()
      await expect(page.getByRole('textbox', { name: 'Batch Name' })).toBeVisible()
      await page.keyboard.press('Escape')
      await expect(page.getByRole('dialog')).toHaveCount(0)
      await expect(dots).toBeFocused()
    })
  })
}

test.describe('a tablet on its side', () => {
  test.use({ viewport: { width: 1024, height: 768 } })

  test('Delete is on the card of an equipment profile with a long name', async ({ page, context, baseURL }) => {
    await seedSession(context)
    await stubNetwork(context, baseURL as string)
    const profiles = [1, 2, 3].map((id) => ({ id, name: LONG, version: 1, notes: 'All in one, 30 litres', max_volume: 30, brewhouse_efficiency: 72 }))
    await context.route(/\/api\/equipment-profiles(\?.*)?$/, (route: Route) =>
      route.fulfill({ status: 200, contentType: 'application/json', body: JSON.stringify(profiles) }))
    await page.goto('/profiles/equipment')
    const buttons = page.getByRole('button', { name: 'Delete' })
    await expect(buttons).toHaveCount(3)
    const beside = await buttons.evaluateAll((all) =>
      all.filter((b) => b.getBoundingClientRect().right > b.closest('.border')!.getBoundingClientRect().right).length)
    expect(beside).toBe(0)
  })
})
