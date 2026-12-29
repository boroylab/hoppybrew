/**
 * A recipe's life against the real backend: written, read, searched for,
 * copied, edited and deleted.
 */
import type { Locator } from '@playwright/test'
import { createRecipe, expect, test, unique } from '../fixtures/test'

const SEARCH = 'Search by name, style, brewer...'

test.describe('Recipe management', () => {
  test('a recipe written in the form is saved and listed', async ({ page }) => {
    const name = unique('E2E Form Bitter')

    await page.goto('/recipes')
    await page.getByRole('button', { name: 'New Recipe' }).click()
    await expect(page).toHaveURL(/\/recipes\/newRecipe$/)

    await page.getByLabel('Recipe Name').fill(name)
    await page.getByLabel('Recipe Type').selectOption('All Grain')
    await page.getByLabel('Batch Size').fill('23')
    await page.getByLabel('Boil Time').fill('75')
    await page.getByLabel('Target OG').fill('1.044')
    await page.getByRole('button', { name: 'Save Recipe' }).click()

    // Saving opens the new recipe, where its ingredients are added.
    await expect(page).toHaveURL(/\/recipes\/\d+$/)
    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()

    await page.goto('/recipes')
    await page.getByPlaceholder(SEARCH).fill(name)
    const row = page.getByRole('row').filter({ hasText: name })
    await expect(row.getByRole('cell', { name: 'All Grain' })).toBeVisible()
    await expect(row.getByRole('cell', { name: '23 L' })).toBeVisible()

    // And it is what was typed, read back from the server.
    await row.getByRole('link', { name }).click()
    await expect(page.getByRole('heading', { name, level: 1 })).toBeVisible()
    await expect(page.getByText('Boil Duration:75 min')).toBeVisible()
  })

  test('the form refuses to save without its required fields', async ({
    page,
  }) => {
    let posted = false
    page.on('request', (request) => {
      if (
        request.method() === 'POST' &&
        new URL(request.url()).pathname === '/api/recipes'
      ) {
        posted = true
      }
    })

    await page.goto('/recipes/newRecipe')
    await page.getByLabel('Recipe Type').selectOption('All Grain')
    await page.getByRole('button', { name: 'Save Recipe' }).click()

    // The browser stops the submit on the empty required name.
    await expect(page.locator('#name:invalid')).toHaveCount(1)
    await expect(page).toHaveURL(/\/recipes\/newRecipe$/)
    expect(posted).toBe(false)
  })

  test('a name that is already taken is refused, and the form says why', async ({
    page,
    api,
  }) => {
    const existing = await createRecipe(api)

    await page.goto('/recipes/newRecipe')
    await page.getByLabel('Recipe Name').fill(existing.name)
    await page.getByLabel('Recipe Type').selectOption('All Grain')
    await page.getByLabel('Batch Size').fill('20')
    await page.getByLabel('Boil Time').fill('60')
    await page.getByRole('button', { name: 'Save Recipe' }).click()

    await expect(page.getByText('Could not save this recipe:')).toBeVisible()
    await expect(page).toHaveURL(/\/recipes\/newRecipe$/)
    // What was typed is still there to correct.
    await expect(page.getByLabel('Recipe Name')).toHaveValue(existing.name)
  })

  test('the recipe page shows the parameters and every ingredient', async ({
    page,
    api,
  }) => {
    const recipe = await createRecipe(api)

    await page.goto(`/recipes/${recipe.id}`)

    await expect(
      page.getByRole('heading', { name: recipe.name, level: 1 })
    ).toBeVisible()
    await expect(page.getByText('Batch Volume:20 L')).toBeVisible()
    await expect(page.getByText('Boil Duration:60 min')).toBeVisible()
    await expect(page.getByText('Efficiency:72%')).toBeVisible()
    await expect(page.getByText('1.052').first()).toBeVisible()

    await expect(page.getByText('Maris Otter')).toBeVisible()
    await expect(page.getByText('4.50 kg').first()).toBeVisible()
    await expect(page.getByText('East Kent Goldings')).toBeVisible()
    await expect(page.getByText('Nottingham')).toBeVisible()
  })

  test('searching the list finds a recipe by its name', async ({
    page,
    api,
  }) => {
    const wanted = await createRecipe(api, { name: unique('E2E Findable Porter') })
    const other = await createRecipe(api, { name: unique('E2E Other Saison') })

    await page.goto('/recipes')
    await expect(page.getByRole('link', { name: other.name })).toBeVisible()

    await page.getByPlaceholder(SEARCH).fill(wanted.name)

    await expect(page.getByRole('link', { name: wanted.name })).toBeVisible()
    await expect(page.getByRole('link', { name: other.name })).toHaveCount(0)
    await expect(page.getByText(/^\s*1 of \d+ recipes\s*$/)).toBeVisible()
  })

  test('Clone makes a copy and opens it', async ({ page, api }) => {
    const recipe = await createRecipe(api)

    await page.goto(`/recipes/${recipe.id}`)
    await page.getByRole('button', { name: 'Recipe actions' }).click()
    await page.getByRole('menuitem', { name: 'Clone' }).click()

    const copyName = `${recipe.name} (copy)`
    await expect(
      page.getByRole('heading', { name: copyName, level: 1 })
    ).toBeVisible()
    await expect(page).not.toHaveURL(new RegExp(`/recipes/${recipe.id}$`))
    await expect(page).toHaveURL(/\/recipes\/\d+$/)
    // The copy has the original's ingredients.
    await expect(page.getByText('Maris Otter')).toBeVisible()
  })

  test('an edited name is saved', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const renamed = unique('E2E Renamed Mild')

    await page.goto(`/recipes/${recipe.id}`)
    // Edit is a visible button of its own, not in the actions menu.
    await page.getByRole('button', { name: 'Edit', exact: true }).click()

    await page.locator('#recipe-name').fill(renamed)
    await page.getByRole('button', { name: 'Save', exact: true }).click()

    await expect(
      page.getByRole('heading', { name: renamed, level: 1 })
    ).toBeVisible()

    // From the server, not from the form's memory.
    await page.reload()
    await expect(
      page.getByRole('heading', { name: renamed, level: 1 })
    ).toBeVisible()
  })

  test('leaving a half-written recipe asks first, Back too', async ({ page, api }) => {
    const recipe = await createRecipe(api)
    const question = page.getByRole('alertdialog', { name: 'Leave without saving?' })

    await page.goto('/recipes')
    await page.getByRole('button', { name: 'New Recipe' }).click()
    await page.getByLabel('Recipe Name').fill('Half an idea')
    await page.goBack()
    await question.getByRole('button', { name: 'Stay here' }).click()
    await expect(page).toHaveURL(/\/recipes\/newRecipe$/)
    await expect(page.getByLabel('Recipe Name')).toHaveValue('Half an idea')
    await page.goBack()
    await question.getByRole('button', { name: 'Leave without saving' }).click()
    await expect(page).toHaveURL(/\/recipes$/)

    // The edit form: nothing changed, nothing asked.
    await page.goto(`/recipes/${recipe.id}?edit=1`)
    await expect(page.locator('#recipe-name')).toHaveValue(recipe.name)
    await page.getByRole('link', { name: 'Back to Recipes' }).click()
    await expect(page).toHaveURL(/\/recipes$/)

    await page.goto(`/recipes/${recipe.id}?edit=1`)
    await page.locator('#recipe-name').fill('Half an idea')
    await page.getByRole('link', { name: 'Back to Recipes' }).click()
    await question.getByRole('button', { name: 'Stay here' }).click()
    await page.getByRole('button', { name: 'Cancel', exact: true }).click()
    await page.getByRole('button', { name: 'Stop without saving' }).click()
    await expect(page.getByRole('heading', { name: recipe.name, level: 1 })).toBeVisible()
  })

  test('Delete asks first, then removes the recipe', async ({ page, api }) => {
    const recipe = await createRecipe(api)

    await page.goto(`/recipes/${recipe.id}`)
    await page.getByRole('button', { name: 'Recipe actions' }).click()
    await page.getByRole('menuitem', { name: 'Delete' }).click()

    const dialog = page.getByRole('dialog', { name: 'Delete Recipe' })
    await expect(dialog).toContainText(recipe.name)
    await dialog.getByRole('button', { name: 'Delete' }).click()

    await expect(page).toHaveURL(/\/recipes$/)
    await page.getByPlaceholder(SEARCH).fill(recipe.name)
    await expect(page.getByText(/^\s*0 of \d+ recipes\s*$/)).toBeVisible()
    await expect(page.getByRole('link', { name: recipe.name })).toHaveCount(0)

    const gone = await api.get(`/api/recipes/${recipe.id}`)
    expect(gone.status()).toBe(404)
  })
})

test('a photo on a recipe is a small picture in the list, not part of it (#214)', async ({ page, api }) => {
  const recipe = await createRecipe(api, { name: unique('E2E Photo') })
  await page.goto(`/recipes/${recipe.id}`)
  // A photo as large as a phone's, drawn here so that no file is needed.
  const base64 = await page.evaluate(async () => {
    const canvas = new OffscreenCanvas(3000, 2250)
    const context = canvas.getContext('2d')!
    context.fillStyle = 'green'
    context.fillRect(0, 0, 3000, 2250)
    const bytes = new Uint8Array(await (await canvas.convertToBlob({ type: 'image/png' })).arrayBuffer())
    return btoa(Array.from(bytes, (byte) => String.fromCharCode(byte)).join(''))
  })
  await page.getByTestId('recipe-image-action').click()
  await page.locator('input[type="file"]').setInputFiles({
    name: 'photo.png', mimeType: 'image/png', buffer: Buffer.from(base64, 'base64'),
  })
  const width = (image: Locator) => image.evaluate((el: HTMLImageElement) => el.naturalWidth)
  const onPage = page.getByAltText('Recipe image')
  await expect.poll(() => width(onPage)).toBe(400)

  const listed = page.waitForResponse((response) => new URL(response.url()).pathname === '/api/recipes')
  await page.goto('/recipes')
  expect(await (await listed).text()).not.toContain('data:image')
  await page.getByPlaceholder(SEARCH).fill(recipe.name)
  await expect.poll(() => width(page.getByRole('img', { name: recipe.name }))).toBe(400)
})
