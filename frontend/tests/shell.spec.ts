import { expect, test } from '@playwright/test'

test('Vite proxies the browser health request to FastAPI', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByRole('status')).toHaveText('API process online')
  const health = await page.request.get('/api/health')
  expect(health.status()).toBe(200)
  expect(await health.json()).toEqual({ status: 'ok' })
})

test('system theme, keyboard access and saved choice', async ({ page }) => {
  await page.emulateMedia({ colorScheme: 'dark', reducedMotion: 'reduce' })
  await page.route('**/api/health', r => r.fulfill({ json: { status: 'ok' } }))
  await page.goto('/')
  await expect(page.getByRole('heading', { name: 'Meet Genie' })).toBeVisible()
  await expect(page.getByRole('status')).toHaveText('API process online')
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
  let release!: () => void
  const checking = new Promise<void>(resolve => { release = resolve })
  await page.route('**/api/health', async r => { await checking; await r.fulfill({ status: 503 }) })
  await page.goto('/')
  await expect(page.locator('.health-dot')).toHaveClass(/is-checking/)
  release()
  await expect(page.getByRole('status')).toHaveText('API process unavailable')
  await page.route('**/api/health', r => r.fulfill({ json: { status: 'ok' } }))
  await page.getByRole('button', { name: 'Retry' }).click()
  await expect(page.getByRole('status')).toHaveText('API process online')
  expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(360)
})

test('a phone shows the sign-in form on the first screen in both themes', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  for (const theme of ['light', 'dark']) {
    await page.getByLabel('Theme').selectOption(theme)
    await expect(page.getByRole('button', { name: 'Create account', exact: true })).toBeInViewport({ ratio: 1 })
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeInViewport({ ratio: 1 })
  }
  expect(await page.evaluate(() => document.body.scrollWidth)).toBeLessThanOrEqual(390)
})

test('signed-out registration scrolls above the footer at the CI viewport', async ({ page }) => {
  // Playwright's CI default is 1280x720; also cover a shorter desktop window.
  for (const height of [720, 600]) {
    await page.setViewportSize({ width: 1280, height })
    await page.goto('/')
    await page.getByRole('button', { name: 'Create account', exact: true }).click()
    const submit = page.getByRole('button', { name: 'Create account', exact: true })
    const form = page.locator('.welcome-auth')
    const footer = page.locator('.site-footer')
    await expect.poll(async () => {
      const [formBox, footerBox] = await Promise.all([form.boundingBox(), footer.boundingBox()])
      return !!formBox && !!footerBox && footerBox.y >= formBox.y + formBox.height
    }).toBe(true)
    await footer.scrollIntoViewIfNeeded()
    await expect(footer).toBeInViewport()
    await page.getByLabel('Email').fill(crypto.randomUUID() + '@example.org')
    await page.getByLabel(/^Password/).fill(crypto.randomUUID())
    await page.getByLabel('City').selectOption('Pune')
    await page.getByLabel('Diet').selectOption('veg')
    await submit.scrollIntoViewIfNeeded()
    await expect(submit).toBeInViewport()
    expect(await submit.evaluate(button => {
      const box = button.getBoundingClientRect()
      return button.contains(document.elementFromPoint(box.x + box.width / 2, box.y + box.height / 2))
    })).toBe(true)
    await submit.click()
    await expect(page.getByRole('alert')).toContainText('Account created')
  }
})
