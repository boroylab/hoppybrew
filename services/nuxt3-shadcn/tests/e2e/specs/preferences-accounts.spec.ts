/**
 * Unit preferences when two accounts share one browser (#660).
 *
 * A viewer picks units, signs out, and a brewer or admin signs in on the
 * same page without a reload. The admin's screen used to keep the viewer's
 * units (the preferences were loaded once per page load, and one browser
 * copy served every account), and the admin's next change sent them to the
 * server for everybody. Then a save the server does not take: it used to be
 * kept on screen with no word, and is now undone with an error toast.
 *
 * Nothing here writes the install's preferences: the admin's saves are
 * answered by the test (`page.route`), so specs running alongside that do
 * change them are not disturbed, and the request body is still the app's.
 */
import { expect, test, unique } from '../fixtures/test'

// A fresh browser: nobody signed in, nothing stored. And no service worker,
// which would answer the API GETs these tests wait for.
test.use({ serviceWorkers: 'block', storageState: { cookies: [], origins: [] } })

const isSettingsSave = (request: { method(): string; url(): string }) =>
  request.method() === 'PATCH' && new URL(request.url()).pathname === '/api/settings'

const adminUsername = process.env.E2E_USERNAME ?? ''
const adminPassword = process.env.E2E_PASSWORD ?? ''

test('a viewer then an admin on one browser, and a refused save', async ({ page, api }) => {
  const viewer = unique('e2e-viewer').replace(' ', '-')
  const viewerPassword = 'e2e-throwaway-pass'
  const registered = await api.post('/api/auth/register', {
    data: {
      username: viewer,
      email: `${viewer}@example.com`,
      password: viewerPassword,
      role: 'viewer',
    },
  })
  expect(registered.ok(), await registered.text()).toBeTruthy()
  const { id: viewerId } = (await registered.json()) as { id: number }

  const saves: { changes: Record<string, unknown> }[] = []
  let refuse = false
  await page.route('**/api/settings', async (route) => {
    if (!isSettingsSave(route.request())) return route.fallback()
    saves.push(route.request().postDataJSON())
    if (refuse) {
      return route.fulfill({
        status: 500,
        contentType: 'application/json',
        body: JSON.stringify({ detail: 'The settings store is down.' }),
      })
    }
    return route.fulfill({
      status: 200,
      contentType: 'application/json',
      body: JSON.stringify(route.request().postDataJSON().changes),
    })
  })

  const signIn = async (username: string, password: string) => {
    await expect(page.getByText('Sign in to continue')).toBeVisible()
    await page.getByLabel('Username').fill(username)
    await page.getByLabel('Password').fill(password)
    await page.getByRole('button', { name: 'Sign in' }).click()
    await expect(page.getByText(`Signed in as ${username}`)).toBeVisible()
  }
  const colour = page.locator('#color-unit')

  try {
    // The viewer picks SRM: kept in this browser only.
    await page.goto('/login')
    await signIn(viewer, viewerPassword)
    await page.goto('/settings')
    await expect(page.getByTestId('preferences-local-only')).toBeVisible()
    await colour.click()
    await page.getByRole('option', { name: 'SRM (US)' }).click()
    await expect(colour).toContainText('SRM')

    // Sign out and in as the admin, on the same page: no reload in between.
    await page.getByRole('button', { name: 'Sign out' }).click()
    await signIn(adminUsername, adminPassword)
    await page.getByRole('link', { name: 'Settings' }).first().click()
    await expect(page).toHaveURL(/\/settings$/)
    await expect(page.getByTestId('preferences-local-only')).toHaveCount(0)
    await expect(colour).toContainText('EBC')

    // The admin's change is that setting only (#284), none of the viewer's units.
    const pressure = page.locator('#pressure-unit')
    await pressure.click()
    const saved = page.waitForRequest(isSettingsSave)
    await page.getByRole('option', { name: 'bar first: 0.69 bar (10 psi)' }).click()
    expect((await saved).postDataJSON()).toMatchObject({ changes: { pressureUnit: 'bar' } })
    await expect(pressure).toContainText('bar first')

    // A save the server refuses: said, and undone.
    refuse = true
    const temperature = page.locator('#temperature-unit')
    await expect(temperature).toContainText('Celsius')
    await temperature.click()
    const refused = page.waitForResponse(
      (response) => isSettingsSave(response.request()) && response.status() === 500
    )
    await page.getByRole('option', { name: 'Fahrenheit (°F)' }).click()
    await refused
    const toast = page.getByTestId('toast').filter({ hasText: 'Preferences not saved' })
    await expect(toast).toBeVisible()
    await expect(toast).toContainText('The settings store is down.')
    await expect(temperature).toContainText('Celsius')
    await expect(pressure).toContainText('bar first')

    // The viewer's choice was never sent.
    expect(saves.some(({ changes }) => 'colorUnit' in changes)).toBe(false)
    expect(saves).toHaveLength(2)
  } finally {
    await api.delete(`/api/users/${viewerId}`)
  }
})
