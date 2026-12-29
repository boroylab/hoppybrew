/**
 * What was typed in a dialog does not go with one tap beside it.
 *
 * The rules are held by `test/components/dialogTyped.spec.ts`; only a browser
 * can say that a real tap, a real Escape and Back reach them.
 */
import { expect, test, type Page } from '@playwright/test'
import { seedSession, stubNetwork } from './stubApi'

test.use({ viewport: { width: 390, height: 844 }, hasTouch: true })

const openForm = async (page: Page) => {
  await page.getByRole('button', { name: 'Add Supplier' }).first().click()
  await expect(page.getByRole('dialog')).toBeVisible()
  return page.getByRole('dialog').getByLabel('Name', { exact: true })
}

test('a dialog with something typed in it asks before it closes', async ({ context, page, baseURL }) => {
  await seedSession(context)
  await stubNetwork(context, baseURL as string)
  await page.goto('/')
  await page.goto('/suppliers')

  let name = await openForm(page)
  // The strip above the sheet: nothing was typed, so it closes.
  await page.touchscreen.tap(195, 10)
  await expect(page.getByRole('dialog')).toHaveCount(0)

  name = await openForm(page)
  await name.fill('Test Malt Shop')
  const question = page.getByRole('alertdialog', { name: 'Close without saving?' })
  for (const leave of [
    () => page.touchscreen.tap(195, 10),
    () => page.keyboard.press('Escape'),
  ]) {
    await leave()
    await question.getByRole('button', { name: 'Keep editing' }).click()
    await expect(question).toHaveCount(0)
    await expect(name).toHaveValue('Test Malt Shop')
  }

  await page.keyboard.press('Escape')
  await question.getByRole('button', { name: 'Close without saving' }).click()
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(page).toHaveURL(/\/suppliers$/)
})

const json = (body: unknown) => ({ status: 200, contentType: 'application/json', body: JSON.stringify(body) })
const batch = (status: string) => ({
  id: 1, batch_name: 'Test stout', batch_number: 1, batch_size: 20, status, recipe_id: 1, beverage_type: 'beer',
  brew_date: '2026-12-07T11:45:00Z', created_at: '2026-12-06T17:45:00Z', updated_at: '2026-12-07T17:45:00Z',
  inventory_fermentables: [], inventory_hops: [], inventory_yeasts: [], inventory_miscs: [],
})
const WINDOWS: Array<[name: string, status: string, open: (page: Page) => Promise<void>, box: string, typed: string]> = [
  ['Edit Batch Details', 'brewing', async (page) => {
    await page.getByRole('button', { name: 'Batch actions' }).click()
    await page.getByRole('menuitem', { name: 'Edit Batch Details' }).click()
  }, 'input[type="text"], input:not([type])', 'Test porter'],
  ['Add note', 'brewing', (page) => page.getByRole('button', { name: 'Add note' }).first().click(), '#note-title', 'Heat belt on'],
  ['Add reading', 'fermenting', (page) => page.getByTestId('add-reading').click(), '#reading-gravity', '1.020'],
  ['Keg or bottle it', 'fermenting', (page) => page.getByTestId('open-packaging-sheet').click(), '#pkg-volume', '18.5'],
  ['How was it?', 'conditioning', async (page) => {
    await page.getByRole('tab', { name: 'Setup' }).click()
    await page.getByTestId('add-tasting').click()
  }, '[data-testid="taste-notes"]', 'Smells of oranges'],
]

for (const [name, status, open, box, typed] of WINDOWS) {
  test(`a window of the batch page keeps what was typed: ${name}`, async ({ context, page, baseURL }) => {
    await seedSession(context)
    await stubNetwork(context, baseURL as string)
    await context.route('**/api/auth/me', (route) => route.fulfill(json({
      id: 1, username: 'ada', email: 'a@example.test', role: 'admin', is_active: true, is_verified: true,
      created_at: '2026-01-01T00:00:00Z',
    })))
    await context.route(/\/api\/batches(\?.*)?$/, (route) => route.fulfill(json([batch(status)])))
    await context.route(/\/api\/batches\/1(\?.*)?$/, (route) => route.fulfill(json(batch(status))))
    await page.goto('/batches')
    await page.getByRole('link', { name: 'Test stout' }).first().click()
    await expect(page).toHaveURL(/\/batches\/1/)
    await open(page)

    const input = page.locator('[role="dialog"], [role="alertdialog"]').locator(box).first()
    await input.fill(typed)
    const question = page.getByRole('alertdialog', { name: 'Close without saving?' })
    await page.keyboard.press('Escape')
    await question.getByRole('button', { name: 'Keep editing' }).click()
    await expect(question).toHaveCount(0)
    await expect(input).toHaveValue(typed)

    // The phone's own Back button.
    await page.goBack()
    const leaving = page.getByRole('alertdialog', { name: 'Leave without saving?' })
    await leaving.getByRole('button', { name: 'Stay here' }).click()
    await expect(leaving).toHaveCount(0)
    await expect(input).toHaveValue(typed)
    await expect(page).toHaveURL(/\/batches\/1/)
  })
}
