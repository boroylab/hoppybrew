/** The built service worker installs, so the app opens without a connection (#159). */
import { expect, test } from '@playwright/test'
import { stubNetwork } from './stubApi'

test.use({ serviceWorkers: 'allow' })

test('the service worker installs and opens the app offline', async ({ context, page, baseURL }) => {
  await stubNetwork(context, baseURL as string)
  await page.goto('/login', { waitUntil: 'domcontentloaded' })
  await expect
    // The whole app is stored first, which takes a busy machine longer than the usual 5 s.
    .poll(async () => page.evaluate(async () => (await navigator.serviceWorker.getRegistration())?.active?.state), {
      timeout: 25_000,
    })
    .toBe('activated')
  await context.setOffline(true)
  await page.goto('/login', { waitUntil: 'domcontentloaded' })
  await expect(page.locator('#username')).toBeVisible()
})
