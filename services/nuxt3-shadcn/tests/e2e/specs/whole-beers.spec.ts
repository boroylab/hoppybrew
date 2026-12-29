/**
 * Three whole brews in the browser, from the recipe to the tasting: run this
 * before every release. An all-grain beer into bottles, a beer into kegs on a
 * phone, and a cider into bottles on a phone.
 *
 * The brewer writes a brew down afterwards, so its days lie in the past and
 * nothing has to wait. Everything is typed and pressed; the API is only asked
 * what was stored. Figures the app works out were worked out by hand here, in
 * the comment beside them.
 */
import type { Locator, Page } from '@playwright/test'
import { unique } from '../fixtures/test'
import { expect, test, type Robot } from '../fixtures/robot'

// The service worker answers from its own copy; the robot wants the server.
test.use({ serviceWorkers: 'block', locale: 'en-GB', timezoneId: 'Europe/Bratislava' })
test.describe.configure({ timeout: 300_000 })

interface Ingredient {
  kind: 'fermentable' | 'hop' | 'yeast' | 'misc'
  name: string
  /** The recipe's button for it, where it is not `Add <kind>`. */
  button?: string
  /** The boxes of the recipe's dialog, by name. */
  boxes: Record<string, string>
  /** What is bought for it before the brew, and its price per unit. */
  bought: { quantity: number; unit: string; price: string }
  /** What the brew takes out of that. */
  used: number
}

const SHELF = { fermentable: 'Fermentables', hop: 'Hops', yeast: 'Yeast', misc: 'Misc' }

/** Write the recipe and its ingredients; ends on the recipe's page. */
async function writeRecipe(page: Page, robot: Robot, form: Record<string, string>, ingredients: Ingredient[]) {
  await robot.fill(page, form)
  await page.getByRole('button', { name: 'Save Recipe' }).click()
  await expect(page.getByRole('heading', { name: form['Recipe Name'], level: 1 })).toBeVisible()
  const address = page.url()

  await page.getByRole('button', { name: 'Add ingredients' }).click()
  for (const { kind, name, boxes, button = `Add ${kind}` } of ingredients) {
    await page.getByRole('button', { name: button, exact: true }).click()
    const dialog = page.getByRole('dialog', { name: /^Add / })
    await robot.fill(dialog, boxes)
    await dialog.getByLabel('Name', { exact: true }).fill(name)
    await dialog.getByRole('button', { name: 'Add', exact: true }).click()
    await expect(dialog).toHaveCount(0)
    await expect(page.getByRole('button', { name: `Edit ${name}` })).toBeVisible()
  }
  await robot.look('the recipe, being written')
  await page.goto(address)
  for (const { name } of ingredients) await expect(page.getByText(name).first()).toBeVisible()
  await robot.look('the recipe')
}

/** Put what the brew needs on the shelf: an item, and what was bought of it. */
async function fillShelf(page: Page, robot: Robot, ingredients: Ingredient[]) {
  await page.goto('/inventory/manage')
  for (const { kind, name, bought } of ingredients) {
    await page.getByRole('button', { name: 'Add Inventory Item' }).click()
    const dialog = page.getByRole('dialog', { name: 'Add Inventory Item' })
    await dialog.getByRole('tab', { name: 'Custom Item' }).click()
    await dialog.getByLabel('Name *').fill(name)
    await robot.choose(dialog.getByLabel('Category *'), SHELF[kind])
    await robot.choose(dialog.getByLabel('Default Unit'), bought.unit)
    await dialog.getByRole('button', { name: 'Create Item' }).click()
    await expect(dialog).toHaveCount(0)

    await page.getByRole('tab', { name: 'Items' }).click()
    await page.getByPlaceholder('Search items...').fill(name)
    const row = page.getByRole('row').filter({ hasText: name })
    await row.getByRole('button', { name: 'Purchase' }).click()
    const purchase = page.getByRole('dialog', { name: 'Record Purchase' })
    await robot.fill(purchase, { 'Quantity *': String(bought.quantity), 'Unit Cost (EUR) *': bought.price })
    await purchase.getByRole('button', { name: 'Record Purchase' }).click()
    await expect(purchase).toHaveCount(0)
    await expect(row).toContainText(`${bought.quantity} ${bought.unit}`)
  }
  await robot.look('the stock, filled')
}

/** The shelf holds what was bought less what was used, on the page and on the server. */
async function shelfHolds(page: Page, robot: Robot, left: { name: string; quantity: number; unit: string }[]) {
  await page.goto('/inventory/manage')
  await page.getByRole('tab', { name: 'Items' }).click()
  for (const { name, quantity, unit } of left) {
    await page.getByPlaceholder('Search items...').fill(name)
    await expect(page.getByRole('row').filter({ hasText: name })).toContainText(`${quantity} ${unit}`)
    const [item] = await (await robot.api.get('/api/inventory/items', { params: { search: name } })).json()
    expect(item.current_stock, `${name} on the server`).toBeCloseTo(quantity, 6)
  }
}

/** Plan a batch of the recipe on the page, brewed so many days ago; ends on its Planning page. */
async function planBatch(page: Page, robot: Robot, recipe: string, brewed: number): Promise<number> {
  await page.getByRole('button', { name: 'Plan a batch' }).click()
  await expect(page.getByLabel('Batch Name')).toHaveValue(recipe)
  await robot.fill(page, { 'Batch Number': '7', Brewer: 'The Robot', 'Brew Date': robot.day(brewed) })
  await expect(page.getByText('In Inventory').first()).toBeVisible()
  await expect(page.getByText('Out of Inventory')).toHaveCount(0)
  await robot.look('the new batch')
  await page.getByRole('button', { name: 'Create Batch' }).click()
  await expect(page).toHaveURL(/\/batches\/\d+$/)
  await expect(page.getByTestId('batch-header-title')).toHaveText(recipe)
  await expect(phase(page)).toHaveText('Planning')
  return Number(page.url().split('/').pop())
}

/** The phase the batch is in, as the strip under the header says it. */
const phase = (page: Page) => page.getByText('Current:').locator('strong')

/** Load the batch page again, as a brewer does the next morning. */
async function nextMorning(page: Page, stillIn: string) {
  await page.reload()
  await expect(phase(page)).toHaveText(stillIn)
}

/** Open one of the day's steps, unless `inside`, something in it, is there: a finished step opens the next by itself. */
async function openStep(page: Page, step: RegExp, inside: Locator) {
  await expect(async () => {
    if (!(await inside.isVisible())) await page.getByRole('button', { name: step }).click()
    await expect(inside).toBeVisible({ timeout: 2_000 })
  }).toPass({ timeout: 20_000 })
}

/** Type a brew day's measurement and save it. */
async function measure(page: Page, key: string, value: string) {
  const box = page.getByTestId(`brewday-volume-${key}`)
  await box.getByRole('textbox').fill(value)
  await box.getByRole('button', { name: 'Save' }).click()
  await expect(page.getByTestId(`brewday-volume-recorded-${key}`)).toContainText(`Recorded: ${value}`)
}
const measured = (page: Page, key: string) => page.getByTestId(`brewday-volume-${key}`).getByRole('textbox')

/** Add a reading, or a keg's or the bottles'. */
async function addReading(page: Page, robot: Robot, boxes: Record<string, string>) {
  await page.getByRole('button', { name: 'Add reading' }).click()
  const dialog = page.getByRole('dialog', { name: 'Add Reading' })
  await robot.fill(dialog, boxes)
  await dialog.getByRole('button', { name: 'Save' }).click()
  await expect(dialog).toHaveCount(0)
}

/** Taste it, on the page that has the Add a tasting button. */
async function taste(page: Page, robot: Robot, notes: string, rating: string) {
  await page.getByRole('button', { name: 'Add a tasting' }).click()
  const sheet = page.getByRole('alertdialog', { name: 'How was it?' })
  await robot.fill(sheet, { Notes: notes, 'Rating out of 100': rating })
  await robot.look('the tasting')
  await sheet.getByRole('button', { name: 'Save tasting' }).click()
  await expect(sheet).toHaveCount(0)
}

const task = (page: Page, title: string): Locator =>
  page.getByTestId('schedule-task-row').filter({ has: page.getByRole('button', { name: title, exact: true }) })

/**
 * The phases of a finished batch and their views, once more in Slovak: nothing
 * may have stayed English but `own`, what the brewer named with such a word.
 */
async function lookInSlovak(page: Page, robot: Robot, batch: number, own: string[] = []) {
  await page.goto('/settings')
  await robot.choose(page.getByTestId('app-language'), 'Slovenčina')
  await expect(page.locator('html')).toHaveAttribute('lang', 'sk')
  const words = await (await page.request.get('/locales/sk.json')).json()
  await page.goto(`/batches/${batch}`)
  for (const key of ['planning', 'brewing', 'fermenting', 'conditioning', 'complete']) {
    await page.getByTestId(`phase-nav-${key}`).click()
    await expect(page.getByTestId(`phase-nav-${key}`)).toHaveAttribute('aria-pressed', 'true')
    const views = page.getByRole('tab')
    for (let view = 0; view < Math.max(1, await views.count()); view++) {
      if (await views.count()) await views.nth(view).click()
      const where = `Slovak: ${key}, view ${view + 1}`
      await robot.look(where)
      const english = (await robot.leftInEnglish(words)).filter((text) => !own.includes(text))
      expect.soft(english, `${where}: left in English`).toEqual([])
    }
  }
}

test('an all grain beer into bottles', async ({ page, robot, api }) => {
  const id = unique('').trim()
  const recipe = `Robot Bitter ${id}`
  const BREWED = 35
  const malt: Ingredient = {
    kind: 'fermentable', name: `Pale Malt ${id}`, used: 4, bought: { quantity: 10, unit: 'kg', price: '2' },
    boxes: { Type: 'Grain', 'Amount (kg)': '4', 'Colour (EBC)': '4', 'Potential (SG)': '1.037' },
  }
  const munich: Ingredient = {
    kind: 'fermentable', name: `Munich Malt ${id}`, used: 0.5, bought: { quantity: 2, unit: 'kg', price: '3' },
    boxes: { Type: 'Grain', 'Amount (kg)': '0.5', 'Colour (EBC)': '15', 'Potential (SG)': '1.035' },
  }
  const bittering: Ingredient = {
    kind: 'hop', name: `Bitter Hop ${id}`, used: 25, bought: { quantity: 100, unit: 'g', price: '0.05' },
    boxes: { Use: 'Boil', 'Amount (g)': '25', 'Alpha acid (%)': '10', 'Time (min)': '60' },
  }
  const dryHop: Ingredient = {
    kind: 'hop', name: `Aroma Hop ${id}`, used: 40, bought: { quantity: 100, unit: 'g', price: '0.06' },
    boxes: { Use: 'Dry Hop', 'Amount (g)': '40', 'Alpha acid (%)': '6', 'Time (days)': '4' },
  }
  const yeast: Ingredient = {
    kind: 'yeast', name: `Ale Yeast ${id}`, used: 11.5, bought: { quantity: 23, unit: 'g', price: '0.4' },
    boxes: { Type: 'Ale', Form: 'Dry', 'Attenuation (%)': '80', Unit: 'g', Amount: '11.5' },
  }
  const gypsum: Ingredient = {
    kind: 'misc', name: `Gypsum ${id}`, used: 5, bought: { quantity: 100, unit: 'g', price: '0.01' },
    boxes: { Unit: 'g', Amount: '5', Type: 'Water Agent', Use: 'Mash' },
  }
  const ingredients = [malt, munich, bittering, dryHop, yeast, gypsum]
  let batch = 0

  await test.step('the equipment, the mash and the fermentation', async () => {
    await page.goto('/profiles/equipment')
    await page.getByRole('button', { name: 'New Profile' }).click()
    const dialog = page.getByRole('dialog', { name: 'Create Equipment Profile' })
    await robot.fill(dialog, {
      'Equipment Name': `Kettle ${id}`, 'Holds up to (L)': '40', 'Trub/Chiller Loss (L)': '2', 'Evaporation Rate (%/hr)': '8',
    })
    await dialog.getByRole('button', { name: 'Create Profile' }).click()
    await expect(dialog).toHaveCount(0)

    await page.goto('/profiles/mash/newMash')
    const templates = page.getByRole('dialog', { name: 'Choose Mash Profile Template' })
    await templates.getByRole('heading', { name: 'Single Infusion - Medium Body' }).click()
    await templates.getByLabel('Profile Name').fill(`Mash ${id}`)
    await templates.getByRole('button', { name: 'Use Template' }).click()
    await expect(page.getByRole('heading', { name: `Mash ${id}`, level: 1 })).toBeVisible()
    await robot.look('the mash profile')

    await page.goto('/profiles/fermentation/new')
    await page.getByRole('button', { name: 'Standard Ale' }).click()
    await page.getByLabel('Profile Name *').fill(`Fermentation ${id}`)
    await page.getByRole('button', { name: 'Save Profile' }).click()
    await expect(page.getByRole('link', { name: `Fermentation ${id}` })).toBeVisible()
  })

  await test.step('the recipe', async () => {
    await page.goto('/recipes/newRecipe')
    await writeRecipe(page, robot, {
      'Recipe Name': recipe, 'Recipe Type': 'All Grain', 'Batch Size in litres': '20', 'Boil Size in litres': '25',
      'Boil Time in minutes': '60', 'Efficiency in percent': '75', Notes: 'Written by the robot.',
    }, ingredients)
    // Potential in points x litres per kg is ppg x 8.3454: (4 x 37 + 0.5 x 35) x 8.3454 x 75 % / 20 L = 51.8.
    await expect(page.getByTestId('vital-og')).toContainText('1.052')
    // 80 % of the 51.8 points ferment: 10.4 are left. (51.8 - 10.4) x 0.13125 = 5.4 %.
    await expect(page.getByTestId('vital-fg')).toContainText('1.010')
    await expect(page.getByTestId('vital-abv')).toContainText('5.4')
    // Tinseth: 25 g x 10 % / 20 L = 125 mg/L, x 1.65 x 0.000125^0.0518 x (1 - e^-2.4) / 4.15 = 28.4, and 10 % more for pellets.
    await expect(page.getByTestId('vital-ibu')).toContainText('31')
    // Morey: 1.4922 x MCU^0.6859 with MCU 5.0 is 4.5 SRM, 8.8 EBC.
    await expect(page.getByTestId('vital-colour')).toContainText('9')
  })
  const recipePage = page.url()

  await test.step('the stock', () => fillShelf(page, robot, ingredients))

  await test.step('planning', async () => {
    await page.goto(recipePage)
    batch = await planBatch(page, robot, recipe, BREWED)
    const saves = (action: () => Promise<unknown>) => robot.saves('PUT', /^\/api\/batches\/\d+$/, action)

    await page.getByRole('button', { name: 'Select Equipment' }).click()
    const dialog = page.getByRole('dialog', { name: 'Select Equipment' })
    await dialog.getByRole('button', { name: `Kettle ${id}` }).click()
    await saves(() => dialog.getByRole('button', { name: 'Confirm Selection' }).click())
    await expect(dialog).toHaveCount(0)
    await saves(() => robot.choose(page.getByRole('combobox').filter({ hasText: 'Select mash profile' }), `Mash ${id}`))
    await saves(() => robot.choose(page.getByRole('combobox').filter({ hasText: 'Select fermentation profile' }), `Fermentation ${id}`))
    await page.getByRole('button', { name: 'Add the usual tasks' }).click()
    await expect(task(page, 'Ready to Drink')).toBeVisible()
    const notes = page.getByPlaceholder(/^Add any planning notes/)
    await notes.fill('Mill the malt fine.')
    await saves(() => notes.blur())

    await nextMorning(page, 'Planning')
    await expect(notes).toHaveValue('Mill the malt fine.')
    await expect(page.getByText(`Kettle ${id}`)).toBeVisible()
    await expect(page.getByRole('combobox').filter({ hasText: `Mash ${id}` })).toBeVisible()
    await expect(page.getByRole('combobox').filter({ hasText: `Fermentation ${id}` })).toBeVisible()
    for (const { name, used } of [malt, munich]) {
      await expect(page.getByLabel(`${name} amount in kg`)).toHaveValue(String(used))
    }
    for (const { name, used } of [bittering, dryHop]) {
      await expect(page.getByLabel(`${name} amount in g`)).toHaveValue(String(used))
    }
    // The cold crash is 14 days after the brew, and the dry hop goes in 4 days before it.
    await expect(task(page, 'Brew Day')).toContainText(robot.shown(BREWED, false))
    await expect(task(page, 'Dry Hop')).toContainText(robot.shown(BREWED - 10, false))
    await expect(task(page, 'Cold Crash')).toContainText(robot.shown(BREWED - 14, false))
    await expect(task(page, 'Ready to Drink')).toContainText(robot.shown(BREWED - 30, false))
    await robot.look('planning')
  })

  await test.step('brew day', async () => {
    await page.getByRole('button', { name: 'Start Brew Day' }).click()
    const list = page.getByTestId('batch-stock-dialog')
    await expect(list.getByTestId('batch-stock-row')).toHaveCount(ingredients.length)
    // The dry hop stays on the shelf until it goes in.
    await list.getByRole('checkbox', { name: dryHop.name }).uncheck()
    await robot.look('what the brew takes from stock')
    await list.getByRole('button', { name: 'Start Brew Day' }).click()
    // Started today, brewed five weeks ago: the date and the tasks stay.
    await page.getByRole('alertdialog', { name: 'Move the open tasks too?' }).getByRole('button', { name: 'Leave them' }).click()
    await robot.saves('PUT', /^\/api\/batches\/\d+$/, () => page.getByRole('button', { name: `Keep ${robot.shown(BREWED)}` }).click())
    await expect(phase(page)).toHaveText('Brewing')

    // Into the fermenter 20 L, 2 L stay behind, 8 % boil off: 22 / 0.92 = 23.9 L, and 1 L per kg stays in
    // 4.5 kg of malt: 28.4 L. The mash takes 2.5 L per kg, 11.3 L.
    const water = page.getByTestId('brew-day-water').first()
    await expect(water).toContainText('11.3 L')
    await expect(water).toContainText('17.1 L')
    const grind = page.getByRole('checkbox', { name: /Grind \/ mill the grains/ })
    const openMash = () => openStep(page, /^Mashing/, page.getByLabel('Measured mash pH'))
    await grind.check()
    await page.getByRole('button', { name: 'Start brew timer' }).click()

    await openMash()
    await page.getByRole('button', { name: 'Start mashing' }).click()
    await page.getByRole('checkbox', { name: gypsum.name }).check()
    await page.getByLabel('Measured mash pH').fill('5.4')
    await page.getByLabel('Corrective measures').fill('None needed.')
    await measure(page, 'water_in_volume_l', '28.5')
    await openStep(page, /^Boil/, measured(page, 'pre_boil_volume_l'))
    await measure(page, 'pre_boil_volume_l', '24')
    await measure(page, 'pre_boil_gravity', '1.044')
    await page.getByRole('checkbox', { name: bittering.name }).check()
    await measure(page, 'post_boil_volume_l', '22')
    await openStep(page, /^Chilling/, measured(page, 'measured_og'))
    await page.getByLabel('Current wort temp (°C)').fill('20')
    await measure(page, 'fermenter_volume_l', '19.5')
    await measure(page, 'measured_og', '1.053')
    await page.getByRole('checkbox', { name: 'Transferred to the fermenter' }).check()
    await robot.saves('PUT', /^\/api\/batches\/\d+$/, () => page.getByRole('checkbox', { name: `Pitched yeast · ${yeast.name}` }).check())
    await robot.look('brew day')

    await nextMorning(page, 'Brewing')
    await openStep(page, /^Initialization/, grind)
    await expect(grind).toBeChecked()
    await openMash()
    await expect(page.getByRole('checkbox', { name: gypsum.name })).toBeChecked()
    await expect(page.getByLabel('Measured mash pH')).toHaveValue('5.4')
    await expect(page.getByLabel('Corrective measures')).toHaveValue('None needed.')
    await expect(measured(page, 'water_in_volume_l')).toHaveValue('28.5')
    await openStep(page, /^Boil/, measured(page, 'pre_boil_volume_l'))
    await expect(measured(page, 'pre_boil_volume_l')).toHaveValue('24')
    await expect(measured(page, 'pre_boil_gravity')).toHaveValue('1.044')
    await expect(measured(page, 'post_boil_volume_l')).toHaveValue('22')
    await expect(page.getByRole('checkbox', { name: bittering.name })).toBeChecked()
    await openStep(page, /^Chilling/, measured(page, 'measured_og'))
    await expect(measured(page, 'fermenter_volume_l')).toHaveValue('19.5')
    await expect(measured(page, 'measured_og')).toHaveValue('1.053')
    await expect(page.getByRole('checkbox', { name: `Pitched yeast · ${yeast.name}` })).toBeChecked()
    await expect(page.getByTestId('brew-day-title')).toContainText(robot.day(BREWED).split('-').reverse().join('/'))
    await robot.look('brew day, loaded again')
  })

  await test.step('stock after the brew', async () => {
    await shelfHolds(page, robot, ingredients.map((item) => ({
      name: item.name, unit: item.bought.unit, quantity: item === dryHop ? 100 : item.bought.quantity - item.used,
    })))
  })

  await test.step('fermentation', async () => {
    await page.goto(`/batches/${batch}`)
    await page.getByRole('button', { name: 'Start Fermentation' }).click()
    await expect(phase(page)).toHaveText('Fermentation')
    await page.getByRole('tab', { name: 'Plan' }).click()
    await page.getByLabel('Pitched at').fill(`${robot.day(BREWED)}T18:00`)
    await page.getByTestId('pitch-time-save').click()
    // 7 days at 20 °C, a day down to 18 °C and 7 days there.
    await expect(page.getByTestId('plan-step-0')).toContainText(`${robot.shown(BREWED, false)} → ${robot.shown(BREWED - 7, false)}`)
    await expect(page.getByTestId('plan-step-1')).toContainText(`${robot.shown(BREWED - 7, false)} → ${robot.shown(BREWED - 15, false)}`)
    await robot.look('the fermentation plan')

    for (const [ago, gravity] of [[BREWED - 2, '1.030'], [BREWED - 9, '1.012'], [BREWED - 13, '1.011'], [BREWED - 14, '1.011']] as const) {
      await addReading(page, robot, {
        'Reading Date & Time': `${robot.day(ago)}T18:00`, 'Gravity (SG)': gravity, 'Temperature (°C)': '20', 'Notes (optional)': `Read ${gravity}`,
      })
    }
  })

  await test.step('the dry hop', async () => {
    const menu = async (item: string) => {
      await page.getByRole('button', { name: 'Batch actions' }).click()
      await page.getByRole('menuitem', { name: item }).click()
    }
    await menu('Stock for this batch')
    const list = page.getByTestId('batch-stock-dialog')
    await expect(list.getByTestId('batch-stock-row')).toHaveCount(1)
    await expect(list.getByTestId('batch-stock-row')).toContainText(`40 g from ${dryHop.name}`)
    await list.getByRole('button', { name: 'Take from stock' }).click()
    await expect(list).toHaveCount(0)
    await menu('Notes')
    const note = page.getByRole('dialog')
    await robot.look('a note')
    await note.getByTestId('note-title').fill('Dry hop in')
    await note.getByTestId('note-start').fill(`${robot.day(BREWED - 10)}T18:00`)
    await note.getByTestId('note-save').click()
    await expect(note).toHaveCount(0)

    await nextMorning(page, 'Fermentation')
    await page.getByRole('tab', { name: 'Notes' }).click()
    await expect(page.getByRole('listitem').filter({ hasText: 'Dry hop in' })).toContainText(robot.shown(BREWED - 10, false))
    await page.getByRole('tab', { name: 'Readings (4)' }).click()
    for (const [ago, gravity] of [[BREWED - 2, '1.030'], [BREWED - 9, '1.012'], [BREWED - 14, '1.011']] as const) {
      const row = page.getByRole('row').filter({ hasText: robot.shown(ago) })
      await expect(row).toContainText(gravity)
      await expect(row).toContainText('20.0 °C')
      await expect(row).toContainText(`Read ${gravity}`)
    }
    await page.getByRole('tab', { name: 'Stats' }).click()
    // (53 - 11) x 0.13125 = 5.5 %, and 42 of the 53 points are gone: 79 %.
    await expect(page.getByTestId('stats-view')).toContainText(/5\.5%.*79%/)
    await robot.look('the fermentation, loaded again')
  })

  await test.step('into bottles', async () => {
    await page.getByRole('button', { name: 'Keg or bottle it' }).click()
    const sheet = page.getByRole('alertdialog', { name: 'Keg or bottle it' })
    await expect(sheet.getByLabel('Measured OG')).toHaveValue('1.053')
    await robot.fill(sheet, {
      'Packaging date': robot.day(BREWED - 15), 'Packaged into': 'Bottles', 'Packaged volume (L)': '18', 'Measured FG': '1.011',
    })
    await sheet.getByRole('button', { name: 'Priming sugar' }).click()
    await robot.fill(sheet, { 'Target carbonation (volumes of CO2)': '2.4', 'Warmest temperature since fermentation ended (°C)': '20' })
    // Beer that stood at 20 °C holds 0.86 volumes. 1.54 x 18 L x 1.977 g/L = 54.8 g of CO2, and 1 g of
    // sucrose makes 0.515 g: 106 g.
    await sheet.getByRole('button', { name: 'Use 106 g' }).click()
    await expect(sheet.getByLabel('Priming sugar (g)')).toHaveValue('106')
    await expect(sheet.getByText('2.41 volumes of CO2')).toBeVisible()
    // Bottles stand warm for two weeks.
    await expect(sheet.getByLabel('Ready to drink')).toHaveValue(robot.day(BREWED - 29))
    await robot.look('packaging')
    await sheet.getByRole('button', { name: 'Save packaging' }).click()
    await expect(phase(page)).toHaveText('Conditioning')
  })

  await test.step('conditioning', async () => {
    await nextMorning(page, 'Conditioning')
    // Bottled 20 days ago, and the first day counts.
    await expect(page.getByRole('heading', { name: 'Conditioning · day 21 · Bottles, 18 L' })).toBeVisible()
    await page.getByRole('tab', { name: 'Setup' }).click()
    await expect(page.getByTestId('packaging-record')).toContainText(robot.shown(BREWED - 15))
    await expect(page.getByTestId('priming-record')).toContainText('106 g')
    await expect(page.getByTestId('priming-record')).toContainText('2.4 volumes')
    await expect(page.getByTestId('setup-dates')).toContainText(robot.shown(BREWED - 29))
    await robot.look('conditioning')
    await taste(page, robot, 'Dry and clean.', '78')
    await expect(page.getByText('Dry and clean.')).toBeVisible()
    await page.getByRole('button', { name: 'Finish' }).click()
    await expect(phase(page)).toHaveText('Complete')
  })

  await test.step('complete', async () => {
    await nextMorning(page, 'Complete')
    const asBrewed = page.getByTestId('as-brewed')
    await expect(asBrewed.getByTestId('as-brewed-og')).toContainText('1.053')
    await expect(asBrewed.getByTestId('as-brewed-fg')).toContainText('1.011')
    await expect(asBrewed.getByTestId('as-brewed-abv')).toContainText('5.5')
    const packaging = page.getByTestId('packaging-record')
    for (const text of ['Bottles', '18.0 L', '2.41 volumes', robot.shown(BREWED - 15)]) await expect(packaging).toContainText(text)
    await expect(packaging).toContainText(/106(\.0)? g/)
    await expect(page.getByText('Dry and clean.')).toBeVisible()
    await expect(page.getByText(/78/).first()).toBeVisible()
    await robot.look('the finished beer')

    await page.goto('/batches')
    await page.getByPlaceholder('Search batches...').fill(recipe)
    await robot.look('the list of batches')
    await shelfHolds(page, robot, [{ name: dryHop.name, quantity: 60, unit: 'g' }])
    const stored = await (await api.get(`/api/batches/${batch}`)).json()
    expect(stored).toMatchObject({ status: 'complete', measured_og: 1.053, measured_fg: 1.011, packaged_volume_l: 18, priming_sugar_g: 106 })
    expect(stored.brew_date).toContain(robot.day(BREWED))
    expect(stored.packaging_date).toContain(robot.day(BREWED - 15))
  })

  // The fermentation profile was made in English, and its steps' names with it.
  await test.step('the same pages in Slovak', () => lookInSlovak(page, robot, batch, ['Primary Fermentation', 'Conditioning']))
})

test.describe('on a phone', () => {
  test.use({ viewport: { width: 390, height: 844 }, hasTouch: true })

  test.describe('in America', () => {
    test.use({ timezoneId: 'America/Los_Angeles' })

    test('a beer into kegs with forced carbonation', async ({ page, robot, api }) => {
      const id = unique('').trim()
      const recipe = `Robot Ale ${id}`
      const BREWED = 30
      const malt: Ingredient = {
        kind: 'fermentable', name: `Pale Malt ${id}`, used: 4.5, bought: { quantity: 5, unit: 'kg', price: '2' },
        boxes: { Type: 'Grain', 'Amount (kg)': '4.5', 'Colour (EBC)': '6', 'Potential (SG)': '1.037' },
      }
      const bittering: Ingredient = {
        kind: 'hop', name: `Bitter Hop ${id}`, used: 20, bought: { quantity: 50, unit: 'g', price: '0.05' },
        boxes: { Use: 'Boil', 'Amount (g)': '20', 'Alpha acid (%)': '12', 'Time (min)': '60' },
      }
      const whirlpool: Ingredient = {
        kind: 'hop', name: `Whirlpool Hop ${id}`, used: 30, bought: { quantity: 30, unit: 'g', price: '0.06' },
        boxes: { Use: 'Whirlpool', 'Amount (g)': '30', 'Alpha acid (%)': '6', 'Time (min)': '20' },
      }
      const yeast: Ingredient = {
        kind: 'yeast', name: `Ale Yeast ${id}`, used: 11.5, bought: { quantity: 11.5, unit: 'g', price: '0.4' },
        boxes: { Type: 'Ale', Form: 'Dry', 'Attenuation (%)': '78', Unit: 'g', Amount: '11.5' },
      }
      const ingredients = [malt, bittering, whirlpool, yeast]
      let batch = 0

      await test.step('the recipe', async () => {
        await page.goto('/recipes/newRecipe')
        await writeRecipe(page, robot, {
          'Recipe Name': recipe, 'Recipe Type': 'All Grain', 'Batch Size in litres': '20',
          'Boil Time in minutes': '60', 'Efficiency in percent': '72',
        }, ingredients)
        // 4.5 kg x 37 x 8.3454 x 72 % / 20 L = 50.0 points; 22 % of them stay; 39.0 x 0.13125 = 5.1 %.
        await expect(page.getByTestId('vital-og')).toContainText('1.050')
        await expect(page.getByTestId('vital-fg')).toContainText('1.011')
        await expect(page.getByTestId('vital-abv')).toContainText('5.1')
      })
      const recipePage = page.url()
      await test.step('the stock', () => fillShelf(page, robot, ingredients))

      await test.step('planning', async () => {
        await page.goto(recipePage)
        batch = await planBatch(page, robot, recipe, BREWED)
        await robot.saves('PUT', /^\/api\/batches\/\d+$/, () =>
          robot.choose(page.getByRole('combobox').filter({ hasText: 'Select fermentation profile' }), 'Standard Ale (US-05 / Clean)'))
        await nextMorning(page, 'Planning')
        await expect(page.getByRole('combobox').filter({ hasText: 'Standard Ale (US-05 / Clean)' })).toBeVisible()
        await expect(page.getByLabel(`${malt.name} amount in kg`)).toHaveValue('4.5')
        await robot.look('planning')
      })

      await test.step('brew day', async () => {
        await page.getByRole('button', { name: 'Start Brew Day' }).click()
        const list = page.getByTestId('batch-stock-dialog')
        await expect(list.getByTestId('batch-stock-row')).toHaveCount(ingredients.length)
        await robot.look('what the brew takes from stock')
        await list.getByRole('button', { name: 'Start Brew Day' }).click()
        await robot.saves('PUT', /^\/api\/batches\/\d+$/, () => page.getByRole('button', { name: `Keep ${robot.shown(BREWED)}` }).click())
        await openStep(page, /^Boil/, measured(page, 'pre_boil_volume_l'))
        await page.getByRole('button', { name: /^Start boil/ }).click()
        await measure(page, 'pre_boil_volume_l', '25')
        await page.getByRole('checkbox', { name: bittering.name }).check()
        await page.getByLabel('Actual °C').fill('79')
        await page.getByRole('checkbox', { name: whirlpool.name }).check()
        await openStep(page, /^Chilling/, measured(page, 'measured_og'))
        await measure(page, 'fermenter_volume_l', '20')
        await measure(page, 'measured_og', '1.050')
        await robot.look('brew day')
        await nextMorning(page, 'Brewing')
        await openStep(page, /^Boil/, measured(page, 'pre_boil_volume_l'))
        await expect(measured(page, 'pre_boil_volume_l')).toHaveValue('25')
        await expect(page.getByLabel('Actual °C')).toHaveValue('79')
        await expect(page.getByRole('checkbox', { name: bittering.name })).toBeChecked()
        await expect(page.getByRole('checkbox', { name: whirlpool.name })).toBeChecked()
        await openStep(page, /^Chilling/, measured(page, 'measured_og'))
        await expect(measured(page, 'fermenter_volume_l')).toHaveValue('20')
        await expect(measured(page, 'measured_og')).toHaveValue('1.050')
        await shelfHolds(page, robot, ingredients.map((item) => ({
          name: item.name, unit: item.bought.unit, quantity: item.bought.quantity - item.used,
        })))
      })

      await test.step('fermentation', async () => {
        await page.goto(`/batches/${batch}`)
        await page.getByRole('button', { name: 'Start Fermentation' }).click()
        await expect(phase(page)).toHaveText('Fermentation')
        await page.getByRole('tab', { name: 'Plan' }).click()
        await page.getByLabel('Pitched at').fill(`${robot.day(BREWED)}T20:00`)
        await page.getByTestId('pitch-time-save').click()
        await expect(page.getByTestId('plan-step-0')).toContainText(robot.shown(BREWED, false))
        await robot.look('the fermentation plan')
        for (const [ago, gravity] of [[BREWED - 3, '1.020'], [BREWED - 10, '1.011'], [BREWED - 13, '1.011']] as const) {
          await addReading(page, robot, {
            'Reading Date & Time': `${robot.day(ago)}T21:30`, 'Gravity (SG)': gravity, 'Temperature (°C)': '19.5',
          })
        }
        await nextMorning(page, 'Fermentation')
        await robot.look('the fermentation')
        await page.getByRole('tab', { name: 'Readings (3)' }).click()
        for (const ago of [BREWED - 3, BREWED - 10, BREWED - 13]) {
          await expect(page.getByText(`${robot.shown(ago)}, 21:30`).filter({ visible: true }).first()).toBeVisible()
        }
        await robot.look('the readings')
      })

      await test.step('into kegs', async () => {
        await page.getByRole('button', { name: 'Keg or bottle it' }).click()
        const sheet = page.getByRole('alertdialog', { name: 'Keg or bottle it' })
        await robot.fill(sheet, { 'Packaging date': robot.day(BREWED - 14), 'Packaged into': 'Keg', 'Measured FG': '1.011' })
        await sheet.getByRole('button', { name: 'Add keg' }).click()
        await sheet.getByRole('button', { name: 'Add another keg' }).click()
        for (const [keg, size, volume] of [[0, '19', '12'], [1, '9', '7']] as const) {
          await sheet.getByLabel('Size (L)').nth(keg).fill(size)
          await sheet.getByLabel('In it (L)').nth(keg).fill(volume)
        }
        await expect(sheet.getByLabel('Packaged volume (L)')).toHaveValue('19')
        await sheet.getByRole('button', { name: 'Forced CO2' }).click()
        await robot.fill(sheet, { 'Target carbonation (volumes of CO2)': '2.5', 'Keg temperature (C)': '4' })
        // The usual regression, at 39.2 °F: -16.6999 - 0.0101059 T + 0.00116512 T² + 0.173354 T V + 4.24267 V - 0.0684226 V² = 11.86 psi.
        await expect(sheet.getByTestId('packaging-suggested-pressure')).toContainText('11.9')
        await sheet.getByTestId('packaging-use-suggested-pressure').click()
        await expect(sheet.getByLabel('Keg pressure')).toHaveValue('11.86')
        await expect(sheet.getByText(/^2\.50? volumes of CO2$/)).toBeVisible()
        await robot.look('packaging')
        await sheet.getByRole('button', { name: 'Save packaging' }).click()
        await expect(phase(page)).toHaveText('Conditioning')
      })

      await test.step('conditioning', async () => {
        await addReading(page, robot, {
          'Reading Date & Time': `${robot.day(BREWED - 20)}T20:00`, 'Temperature (°C)': '4', 'Pressure on the regulator (optional)': '11.9',
        })
        await nextMorning(page, 'Conditioning')
        // Kegged 16 days ago, and the first day counts.
        await expect(page.getByRole('heading', { name: 'Conditioning · day 17 · 2 kegs, 19 L' })).toBeVisible()
        await robot.look('conditioning')
        await page.getByRole('tab', { name: 'Setup' }).click()
        await expect(page.getByTestId('packaging-record')).toContainText('12 L in a 19 L keg, 7 L in a 9 L keg')
        await expect(page.getByTestId('packaging-record')).toContainText(robot.shown(BREWED - 14))
        await expect(page.getByTestId('guide-volumes')).toHaveValue('2.5')
        await expect(page.getByTestId('guide-temp')).toHaveValue('4')
        await robot.look('the kegs')
        await page.getByRole('button', { name: 'Finish' }).click()
        await expect(phase(page)).toHaveText('Complete')
      })

      await test.step('tasting, and complete', async () => {
        await taste(page, robot, 'Soft and hoppy.', '84')
        await nextMorning(page, 'Complete')
        await expect(page.getByText('Soft and hoppy.')).toBeVisible()
        // (50 - 11) x 0.13125 = 5.1 %.
        await expect(page.getByTestId('as-brewed-og')).toContainText('1.050')
        await expect(page.getByTestId('as-brewed-fg')).toContainText('1.011')
        await expect(page.getByTestId('as-brewed-abv')).toContainText('5.1')
        const packaging = page.getByTestId('packaging-record')
        for (const text of ['Keg', '19.0 L', robot.shown(BREWED - 14)]) await expect(packaging).toContainText(text)
        await robot.look('the finished beer')
        const stored = await (await api.get(`/api/batches/${batch}`)).json()
        expect(stored).toMatchObject({ status: 'complete', measured_og: 1.05, measured_fg: 1.011, packaged_volume_l: 19 })
        expect(stored.brew_date).toContain(robot.day(BREWED))
        expect(stored.packaging_date).toContain(robot.day(BREWED - 14))
      })

      // The steps of an example profile, which stay in English (#136).
      await test.step('the same pages in Slovak', () => lookInSlovak(page, robot, batch, ['Primary', 'Cold Crash']))
    })
  })

  test.describe('in New Zealand', () => {
    test.use({ timezoneId: 'Pacific/Auckland' })

    test('a cider into bottles', async ({ page, robot, api }) => {
      const id = unique('').trim()
      const recipe = `Robot Cider ${id}`
      const PRESSED = 40
      const juice: Ingredient = {
        kind: 'fermentable', button: 'Add juice or sugar', name: `Apple Juice ${id}`, used: 0, bought: { quantity: 0, unit: 'L', price: '0' },
        boxes: { Type: 'Juice', 'Amount (L)': '18', Gravity: '1.048' },
      }
      const sugar: Ingredient = {
        kind: 'fermentable', button: 'Add juice or sugar', name: `Table Sugar ${id}`, used: 0.5, bought: { quantity: 1, unit: 'kg', price: '1' },
        boxes: { Type: 'Sugar', 'Amount (kg)': '0.5', 'Sugar content (%)': '100' },
      }
      const yeast: Ingredient = {
        kind: 'yeast', name: `Cider Yeast ${id}`, used: 1, bought: { quantity: 2, unit: 'pkg', price: '3' },
        boxes: { Type: 'Wine', Form: 'Dry', Unit: 'pkg', Amount: '1' },
      }
      const nutrient: Ingredient = {
        kind: 'misc', button: 'Add additive', name: `Yeast Nutrient ${id}`, used: 9, bought: { quantity: 50, unit: 'g', price: '0.1' },
        boxes: { Type: 'Nutrient', Use: 'Must', Amount: '9' },
      }
      const ingredients = [juice, sugar, yeast, nutrient]
      // A juice is pressed or bought for the day; the app does not keep it in stock (docs/beverage-types.md).
      const shelf = [sugar, yeast, nutrient]
      let batch = 0

      await test.step('the recipe', async () => {
        await page.goto('/recipes/newRecipe')
        await page.getByRole('radio', { name: 'Cider' }).click()
        await writeRecipe(page, robot, { 'Recipe Name': recipe, 'Batch Size in litres': '18' }, ingredients)
        // 18 L x 48 + 0.5 kg x 384 = 1056 points in 18 + 0.5 x 0.62 = 18.3 L: 57.7. All of it ferments: 7.6 %.
        await expect(page.getByTestId('vital-og')).toContainText('1.058')
        await expect(page.getByTestId('vital-fg')).toContainText('1.000')
        await expect(page.getByTestId('vital-abv')).toContainText('7.6')
      })
      const recipePage = page.url()
      await test.step('the stock', () => fillShelf(page, robot, shelf))
      await test.step('planning', async () => {
        await page.goto(recipePage)
        batch = await planBatch(page, robot, recipe, PRESSED)
        await nextMorning(page, 'Planning')
        await expect(page.getByTestId('must-total')).toContainText('18 L')
        for (const { name } of ingredients) await expect(page.getByText(name).filter({ visible: true }).first()).toBeVisible()
        await robot.look('planning')
      })

      const changeTime = async (title: RegExp, step: string, when: string) => {
        await openStep(page, title, page.getByTestId(`${step}-change-time`))
        await page.getByTestId(`${step}-change-time`).click()
        await page.getByTestId(`${step}-time`).fill(when)
        await page.getByTestId(`${step}-time-save`).click()
        await expect(page.getByTestId(`${step}-time`)).toHaveCount(0)
      }

      await test.step('must day', async () => {
        await page.getByRole('button', { name: 'Start must day' }).click()
        const list = page.getByTestId('batch-stock-dialog')
        await expect(list.getByTestId('batch-stock-row')).toHaveCount(shelf.length)
        await robot.look('what the must takes from stock')
        await list.getByRole('button', { name: 'Start must day' }).click()
        await robot.saves('PUT', /^\/api\/batches\/\d+$/, () => page.getByRole('button', { name: `Keep ${robot.shown(PRESSED)}` }).click())
        await expect(phase(page)).toHaveText('Must')

        await openStep(page, /^Prepare must/, measured(page, 'measured_og'))
        await measure(page, 'fermenter_volume_l', '18')
        await measure(page, 'measured_og', '1.057')
        await page.getByRole('button', { name: 'Must is ready' }).click()
        await openStep(page, /^Treat must/, page.getByTestId('must-treat-record'))
        await page.getByTestId('must-treatment-add-campden').click()
        await expect(page.getByTestId('must-additives')).toContainText('Campden')
        await page.getByTestId('must-treat-record').click()
        await changeTime(/^Treat must/, 'must-treat', `${robot.day(PRESSED)}T18:00`)
        await expect(page.getByTestId('must-treat-wait')).toContainText('The wait is over')
        await openStep(page, /^Pitch yeast/, page.getByTestId('must-pitch-record'))
        await page.getByRole('button', { name: 'Yeast pitched' }).click()
        await changeTime(/^Pitch yeast/, 'must-pitch', `${robot.day(PRESSED - 1)}T19:00`)
        await robot.look('must day')

        await nextMorning(page, 'Must')
        await openStep(page, /^Prepare must/, measured(page, 'measured_og'))
        await expect(measured(page, 'fermenter_volume_l')).toHaveValue('18')
        await expect(measured(page, 'measured_og')).toHaveValue('1.057')
        await openStep(page, /^Pitch yeast/, page.getByTestId('must-pitch-done'))
        await expect(page.getByTestId('must-pitch-done')).toContainText(robot.shown(PRESSED - 1, false))
        await shelfHolds(page, robot, shelf.map((item) => ({
          name: item.name, unit: item.bought.unit, quantity: item.bought.quantity - item.used,
        })))
      })

      await test.step('fermentation', async () => {
        await page.goto(`/batches/${batch}`)
        await page.getByRole('button', { name: 'Start Fermentation' }).click()
        await expect(phase(page)).toHaveText('Fermentation')
        for (const [ago, gravity] of [[PRESSED - 6, '1.020'], [PRESSED - 15, '1.000'], [PRESSED - 18, '1.000']] as const) {
          await addReading(page, robot, {
            'Reading Date & Time': `${robot.day(ago)}T07:30`, 'Gravity (SG)': gravity, 'Temperature (°C)': '18',
          })
        }
        await nextMorning(page, 'Fermentation')
        await page.getByRole('tab', { name: 'Plan' }).click()
        // The must day's pitch is the one the fermentation counts from.
        await expect(page.getByLabel('Pitched at')).toHaveValue(`${robot.day(PRESSED - 1)}T19:00`)
        await page.getByRole('tab', { name: 'Readings (3)' }).click()
        await expect(page.getByText(`${robot.shown(PRESSED - 18)}, 07:30`).filter({ visible: true }).first()).toBeVisible()
        await robot.look('the fermentation')
      })

      await test.step('sweetened with something the yeast leaves alone', async () => {
        await openStep(page, /^Back-sweeten/, page.getByTestId('back-sweeten-name'))
        const step = page.getByTestId('finishing-step-back_sweeten')
        await step.getByRole('button', { name: 'Non-fermentable sweetener' }).click()
        await robot.fill(step, { Name: `Erythritol ${id}`, Amount: '0.4' })
        await expect(step.getByRole('checkbox', { name: 'Yeast does not ferment it' })).toBeChecked()
        await step.getByRole('button', { name: 'Add to batch' }).click()
        await expect(page.getByTestId('back-sweeten-rows')).toContainText('the yeast leaves it alone')
        await robot.fill(step, { 'Volume before': '17', 'Gravity before': '1.000', 'Gravity after': '1.007' })
        await robot.look('back-sweetening')
        await step.getByRole('button', { name: 'Back-sweetened' }).click()
        // (57 - 0) x 0.13125 = 7.5 %, and nothing in litres went in to thin it.
        await expect(page.getByTestId('back-sweeten-abv')).toContainText(/Fermented ABV\s*7\.5 %\s*,\s*final ABV\s*7\.5 %/)
        await nextMorning(page, 'Fermentation')
        await openStep(page, /^Back-sweeten/, page.getByTestId('back-sweeten-volume'))
        await expect(page.getByTestId('back-sweeten-volume')).toHaveValue('17')
        await expect(page.getByTestId('back-sweeten-after')).toHaveValue(/^1\.007$/)
        await expect(page.getByTestId('back-sweeten-rows')).toContainText('0.4 kg')
      })

      await test.step('into bottles', async () => {
        await page.getByRole('button', { name: 'Keg or bottle it' }).click()
        const sheet = page.getByRole('alertdialog', { name: 'Keg or bottle it' })
        await expect(sheet.getByLabel('Measured OG')).toHaveValue('1.057')
        await robot.fill(sheet, {
          'Packaging date': robot.day(PRESSED - 20), 'Packaged into': 'Bottles', 'Packaged volume (L)': '16', 'Measured FG': '1.000',
        })
        await sheet.getByRole('button', { name: 'Priming sugar' }).click()
        await robot.fill(sheet, { 'Target carbonation (volumes of CO2)': '2.5', 'Warmest temperature since fermentation ended (°C)': '18' })
        // Cider that stood at 18 °C holds 0.92 volumes. 1.585 x 16 L x 1.977 g/L = 50.1 g of CO2, and 1 g of
        // sucrose makes 0.515 g: 97 g.
        await sheet.getByRole('button', { name: 'Use 97 g' }).click()
        await expect(sheet.getByLabel('Priming sugar (g)')).toHaveValue('97')
        await robot.look('packaging')
        await sheet.getByRole('button', { name: 'Save packaging' }).click()
        await expect(phase(page)).toHaveText('Conditioning')
      })

      await test.step('conditioning', async () => {
        await nextMorning(page, 'Conditioning')
        await expect(page.getByRole('heading', { name: 'Conditioning · day 21 · Bottles, 16 L' })).toBeVisible()
        await robot.look('conditioning')
        await page.getByRole('tab', { name: 'Setup' }).click()
        await expect(page.getByTestId('packaging-record')).toContainText(robot.shown(PRESSED - 20))
        await expect(page.getByTestId('priming-record')).toContainText('97 g')
        await robot.look('the bottles')
        await page.getByRole('button', { name: 'Finish' }).click()
        await expect(phase(page)).toHaveText('Complete')
      })

      await test.step('tasting, and complete', async () => {
        await taste(page, robot, 'Crisp, a touch sweet.', '81')
        await nextMorning(page, 'Complete')
        await expect(page.getByText('Crisp, a touch sweet.')).toBeVisible()
        await expect(page.getByTestId('as-brewed-og')).toContainText('1.057')
        await expect(page.getByTestId('as-brewed-fg')).toContainText('1.000')
        await expect(page.getByTestId('as-brewed-abv')).toContainText('7.5')
        await robot.look('the finished cider')
        const stored = await (await api.get(`/api/batches/${batch}`)).json()
        expect(stored).toMatchObject({ status: 'complete', measured_og: 1.057, measured_fg: 1, packaged_volume_l: 16, priming_sugar_g: 97 })
        expect(stored.brew_date).toContain(robot.day(PRESSED))
        expect(stored.packaging_date).toContain(robot.day(PRESSED - 20))
      })

      await test.step('the same pages in Slovak', () => lookInSlovak(page, robot, batch))
    })
  })
})
