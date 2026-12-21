import { expect, test } from '@playwright/test'

test('Vite proxies the browser health request to FastAPI', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('status')).toHaveText('API online')
  const health = await page.request.get('/api/health')
  expect(health.status()).toBe(200)
  expect(await health.json()).toEqual({ status: 'ok' })
})

test('system theme, keyboard access and saved choice', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.route('**/api/health', r => r.fulfill({ json: { status: 'ok' } }))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Meet Genie' })).toBeVisible()
  await expect(page.getByRole('status')).toHaveText('API online')
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'dark')
  await page.keyboard.press('Tab')
  await expect(page.getByText('Skip to content')).toBeFocused()
  await page.getByLabel('Theme').selectOption('light')
  await expect(page.locator('html')).toHaveCSS('color-scheme', 'light')
  await page.reload()
  await expect(page.getByLabel('Theme')).toHaveValue('light')
})

test('mobile recovery from API failure', async ({ page }) => {
  await page.setViewportSize({ width: 360, height: 740 })
  await page.route('**/api/health', r => r.fulfill({ status: 503 }))
  await page.goto('/')
  await expect(page.getByRole('status')).toHaveText('API unavailable')
  await page.route('**/api/health', r => r.fulfill({ json: { status: 'ok' } }))
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('status')).toHaveText('API online')
  expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(360)
})
