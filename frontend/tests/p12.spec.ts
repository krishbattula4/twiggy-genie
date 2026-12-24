import { randomUUID } from 'node:crypto'
import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'

async function login(page: Page, email: string, password: string) {
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
}

async function register(page: Page, budget = '500') {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await page.getByLabel('Default budget').fill(budget)
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByRole('alert')).toContainText('Account created')
  await login(page, email, password)
  return { email, password }
}

test('retained chat text, effective budget, location and catalog availability', async ({ page, context }) => {
  await page.setViewportSize({ width: 1366, height: 900 })
  await context.grantPermissions(['geolocation'])
  await context.setGeolocation({ latitude: 80, longitude: 80 })
  const { email, password } = await register(page)
  const question = 'show veg food under 250'
  await page.getByLabel('Message Genie').fill(question)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('.bubble-user').last()).toHaveText(question)
  await expect(page.getByRole('button', { name: 'Choose option 1', exact: true })).toBeEnabled()
  await page.getByRole('button', { name: 'Choose option 1', exact: true }).click()
  await expect(page.getByText('Effective cart budget')).toBeVisible()
  await expect(page.getByText('₹149.99 remaining', { exact: true })).toBeVisible()
  await expect(page.getByText('Saved profile budget ₹500')).toBeVisible()
  await expect(page.locator('.cart-line-top').first()).toHaveCSS('display', 'flex')
  await page.getByRole('button', { name: 'Use my location' }).click()
  await expect(page.getByLabel('Latitude')).toHaveValue('80')
  await expect(page.getByLabel('Longitude')).toHaveValue('80')
  await page.getByLabel('Destination label').fill('Mock location')
  await page.getByRole('button', { name: 'Save destination' }).click()
  await expect(page.locator('.cart-dest-pill strong')).toHaveText('Mock location')
  const preview = page.getByRole('button', { name: 'Preview order', exact: true })
  await expect(preview).toBeDisabled()
  await expect(page.getByText('Choose a destination within the catalog coverage.')).toBeVisible()
  await page.getByRole('button', { name: 'Add destination' }).click()
  await page.getByRole('button', { name: 'Use simulated Pune destination' }).click()
  await expect(page.getByText('City simulation', { exact: false })).toBeVisible()
  await expect(preview).toBeEnabled()
  const previewResponse = page.waitForResponse(response => response.url().endsWith('/api/orders/preview') && response.request().method() === 'POST')
  await preview.click()
  expect((await previewResponse).status()).toBe(200)
  await expect(page.getByText('Simulated preview · ₹100', { exact: true })).toBeVisible()
  await page.getByLabel('Choose saved destination').selectOption({ label: 'Mock location' })
  await expect(page.locator('.cart-dest-pill strong')).toHaveText('Mock location')
  await expect(preview).toBeDisabled()
  await page.getByRole('button', { name: 'Catalog', exact: true }).click()
  await page.getByLabel('Availability').selectOption('closed')
  await expect(page.getByText('Closed Demo', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'View menu', exact: true }).first().click()
  await expect(page.getByRole('button', { name: 'Unavailable' }).first()).toBeDisabled()
  await page.getByRole('button', { name: 'All restaurants' }).click()
  await page.getByRole('button', { name: 'Suggestions for this time' }).click()
  await expect(page.getByText(/Uses catalog hours and meal-time heuristics/)).toBeVisible()
  await page.getByRole('button', { name: 'Genie chat', exact: true }).click()
  await expect(page.locator('.bubble-user').filter({ hasText: question })).toBeVisible()
  await page.reload()
  await login(page, email, password)
  await expect(page.locator('.bubble-user').filter({ hasText: question })).toBeVisible()
  const privateText = 'my email is private@example.org'
  await page.getByLabel('Message Genie').fill(privateText)
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('.bubble-user').last()).toHaveText('Message omitted for privacy')
  await expect(page.locator('.bubble-user').filter({ hasText: privateText })).toHaveCount(0)
})

test('valid preview and high-value second approval through live chat cancellation', async ({ page }) => {
  await page.setViewportSize({ width: 1366, height: 900 })
  await register(page, '3000')
  await page.getByRole('button', { name: 'Account & profile' }).click()
  await page.getByRole('button', { name: 'Add destination' }).click()
  await page.getByLabel('Destination label').fill('Account test pin')
  await page.getByLabel('Latitude').fill('0')
  await page.getByLabel('Longitude').fill('0')
  await page.getByRole('button', { name: 'Save destination' }).click()
  await expect(page.getByText('Account test pin', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Use simulated Pune destination' }).click()
  await expect(page.getByText('Simulated destination', { exact: true })).toBeVisible()
  await page.getByRole('button', { name: 'Genie chat' }).click()
  const message = page.getByLabel('Message Genie')
  await message.fill('show veg food')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Choose option 1' })).toBeEnabled()
  await message.fill('add 21 first option')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.getByText('Total ₹2,100', { exact: true })).toBeVisible()
  const preview = page.getByRole('button', { name: 'Preview order', exact: true })
  await expect(preview).toBeEnabled()
  await preview.click()
  await expect(page.getByText('Simulated preview · ₹2,100', { exact: true })).toBeVisible()
  await expect(page.getByText(/2 approval\(s\) required/)).toBeVisible()
  await page.getByRole('button', { name: 'Review with Genie' }).click()
  await expect(page.getByText('Review · approval 1 of 2')).toBeVisible()
  await page.getByRole('button', { name: 'Confirm simulation · ₹2,100' }).click()
  await expect(page.getByText('Review · approval 2 of 2')).toBeVisible()
  await expect(page.getByRole('article', { name: 'Live simulated order' })).toHaveCount(0)
  await page.getByRole('button', { name: 'Confirm again · ₹2,100' }).click()
  const receipt = page.getByRole('article', { name: 'Live simulated order' })
  await expect(receipt.getByText('Simulation · PLACED')).toBeVisible()
  await expect(receipt.getByText('Live tracking connected')).toBeVisible()
  await page.getByRole('button', { name: 'Cancel order', exact: true }).click()
  await expect(receipt.getByText('Simulation · CANCELLED')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancel order', exact: true })).toBeDisabled()
})

test('application pages fit desktop and mobile in both themes', async ({ page }) => {
  const screenshots = path.resolve('..', '.cache', 'p12-screenshots')
  mkdirSync(screenshots, { recursive: true })
  await page.goto('/')
  for (const size of [{ width: 1366, height: 900 }, { width: 390, height: 844 }]) {
    await page.setViewportSize(size)
    for (const theme of ['light', 'dark']) {
      await page.getByLabel('Theme').selectOption(theme)
      await page.screenshot({ path: path.join(screenshots, `${size.width}-${theme}-welcome.png`), animations: 'disabled' })
    }
  }
  await register(page)
  for (const size of [{ width: 1366, height: 900 }, { width: 390, height: 844 }, { width: 360, height: 740 }]) {
    await page.setViewportSize(size)
    for (const theme of ['light', 'dark']) {
      await page.getByLabel('Theme').selectOption(theme)
      const desktop = size.width > 1000
      const pages = [
        [desktop ? 'Genie chat' : 'Genie', 'Genie chat'],
        ['Catalog', 'Catalog'], ['Orders', 'Orders and live tracking'],
        ['Memory', 'Preference memory'], [desktop ? 'Account & profile' : 'Account', 'Account and preferences'],
      ]
      for (const [button, region] of pages) {
        await page.getByRole('button', { name: button, exact: true }).click()
        await expect(page.getByRole('region', { name: region, exact: true })).toBeVisible()
        expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width)
        await page.screenshot({ path: path.join(screenshots, `${size.width}-${theme}-${region.replaceAll(' ', '-')}.png`), animations: 'disabled' })
        if (region === 'Genie chat') {
          const chat = page.getByRole('region', { name: 'Genie chat' })
          await chat.getByRole('button', { name: 'Toggle cart' }).click()
          if (desktop) await page.getByRole('button', { name: 'Collapse cart' }).click()
          else {
            await expect(page.getByRole('dialog', { name: 'Cart' })).toBeVisible()
            await page.screenshot({ path: path.join(screenshots, `${size.width}-${theme}-cart-drawer.png`), animations: 'disabled' })
            await page.keyboard.press('Escape')
          }
          await chat.getByRole('button', { name: 'Toggle MCP trace inspector' }).click()
          await page.screenshot({ path: path.join(screenshots, `${size.width}-${theme}-trace-${desktop ? 'rail' : 'drawer'}.png`), animations: 'disabled' })
          if (desktop) await page.getByRole('button', { name: 'Collapse MCP trace' }).click()
          else await page.keyboard.press('Escape')
        }
      }
      const group = page.getByRole('region', { name: 'Group ordering' })
      await expect(group.getByRole('button', { name: 'Create group' })).toBeVisible()
      await group.screenshot({ path: path.join(screenshots, `${size.width}-${theme}-group.png`), animations: 'disabled' })
    }
  }
})

test('consent links preserve the session, Stop preserves history, and navigation restores focus', async ({ page }) => {
  let release!: () => void
  const wait = new Promise<void>(resolve => { release = resolve })
  const earlier = { request_id: 'first-turn', intent: 'view', user_text: 'Cart dikhao', replies: ['Checking your request…', 'Cart is empty.'], tools: [] }
  await page.route('**/api/genie', route => route.fulfill({ json: {
    session: 'test', revision: 1, ai: false, busy: false, cards: [], cloudflare_offer: true, history: [earlier],
  } }))
  await page.route('**/api/genie/turn', async route => { await wait; await route.abort().catch(() => undefined) })
  await page.setViewportSize({ width: 1366, height: 900 })
  await register(page)
  const notice = page.getByRole('region', { name: 'Optional Cloudflare AI' })
  for (const link of await notice.getByRole('link').all()) {
    await expect(link).toHaveAttribute('target', '_blank')
    await expect(link).toHaveAttribute('rel', 'noopener noreferrer')
    await expect(link).toHaveCSS('text-decoration-line', 'underline')
  }
  await page.getByRole('button', { name: 'Delete chat', exact: true }).click()
  await expect(page.getByRole('dialog', { name: 'Delete chat' })).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(page.getByRole('button', { name: 'Delete chat', exact: true })).toBeFocused()
  await page.getByLabel('Message Genie').fill('show veg food')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('.bubble-user').last()).toHaveText('show veg food')
  try {
    await page.getByRole('button', { name: 'Stop', exact: true }).click()
    await expect(page.locator('#turn-first-turn')).toContainText('Cart dikhao')
    await expect(page.getByLabel('Message Genie')).toBeEnabled({ timeout: 10000 })
  } finally { release() }
  await page.locator('.history-item').first().click()
  await expect(page.locator('#turn-first-turn')).toBeFocused()
  await page.getByRole('button', { name: 'Catalog', exact: true }).click()
  await expect(page).toHaveURL(/#catalog$/)
  await page.getByRole('button', { name: 'Account & profile' }).click()
  await expect(page).toHaveURL(/#account$/)
  await page.goBack()
  await expect(page.getByRole('region', { name: 'Catalog' })).toBeVisible()
  expect(await page.locator('.center-column').evaluate(node => node.scrollTop)).toBe(0)
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByRole('button', { name: 'Genie', exact: true }).click()
  await page.getByRole('region', { name: 'Genie chat' }).getByRole('button', { name: 'Toggle cart' }).click()
  await expect(page.getByRole('dialog', { name: 'Cart' })).toBeVisible()
  await page.setViewportSize({ width: 1366, height: 900 })
  await expect(page.getByRole('dialog', { name: 'Cart' })).toHaveCount(0)
})

test('legacy transcript is honest and voice playback reads every chunk in selected language', async ({ page }) => {
  const reply = 'यह एक परीक्षण उत्तर है। '.repeat(28).trim()
  await page.route('**/api/genie', route => route.fulfill({ json: {
    session: 'test', revision: 1, ai: false, busy: false, cards: [],
    history: [{ request_id: 'old-turn', intent: 'search', replies: ['Checking your request…', reply], tools: [] }],
  } }))
  await page.addInitScript(() => {
    class Utterance { text: string; lang = ''; onend: (() => void) | null = null; onerror = null; constructor(text: string) { this.text = text } }
    const chunks: { text: string; lang: string }[] = []
    Object.defineProperty(window, 'speechSynthesis', { configurable: true, value: {
      cancel() {}, speak(u: Utterance) { chunks.push({ text: u.text, lang: u.lang }); document.documentElement.dataset.spoken = JSON.stringify(chunks); setTimeout(() => u.onend?.(), 10) },
    } })
    Object.assign(window, { SpeechSynthesisUtterance: Utterance })
  })
  await register(page)
  await expect(page.locator('.bubble-user').last()).toHaveText('Earlier message not retained')
  await page.getByLabel('Voice language').selectOption('hi-IN')
  await page.getByRole('button', { name: 'Play last reply' }).click()
  await page.getByRole('dialog', { name: 'Allow reply playback' }).getByRole('button', { name: 'Start playback' }).click()
  await expect.poll(async () => page.evaluate(() => {
    const chunks = JSON.parse(document.documentElement.dataset.spoken ?? '[]') as { text: string; lang: string }[]
    return chunks.map(chunk => chunk.text).join('')
  })).toBe(reply)
  const chunks = await page.evaluate(() => JSON.parse(document.documentElement.dataset.spoken ?? '[]') as { text: string; lang: string }[])
  expect(chunks.length).toBeGreaterThan(1)
  expect(chunks.every(chunk => chunk.lang === 'hi-IN')).toBe(true)
  await expect(page.getByRole('button', { name: 'Play last reply' })).toBeEnabled()
})

test('tracker reconnects after an interrupted stream and stops on rate limit', async ({ page }) => {
  const id = randomUUID()
  const at = new Date().toISOString()
  const dish = { id: 'D9001', name: 'Garden', price: 100, allergens: [], veg_type: 'veg', jain_friendly: true, spice_level: 0 }
  const order = { order_id: id, placed_at: at, status: 'PLACED', events: [{ status: 'PLACED', occurred_at: at }], cart: { cart_id: 'cart', version: 1, restaurant: { id: 'R901', name: 'Test kitchen', cuisine: 'Indian', rating: 4 }, total_paise: 10000, blockers: [], eta: null, lines: [{ dish, quantity: 1, unit_paise: 10000, subtotal_paise: 10000, blockers: [] }] }, destination: { city: 'Pune', source: 'simulated', address_text: null }, simulated: true }
  const delivered = { ...order, status: 'DELIVERED', events: [...order.events, { status: 'DELIVERED', occurred_at: at }] }
  let connects = 0
  let limited = false
  let failing = false
  await page.route('**/api/genie', route => route.fulfill({ json: {
    session: 'test', revision: 1, ai: false, busy: false, cards: [], order: id,
    history: [{ request_id: 'placed-turn', intent: 'approval', user_text: 'confirm', replies: ['Checking your request…', 'Simulated order placed.'], tools: [] }],
  } }))
  await page.route('**/api/orders?*', route => route.fulfill({ json: [order] }))
  await page.route('**/api/orders/*/stream', route => {
    connects++
    if (limited) return route.fulfill({ status: 429, headers: { 'Retry-After': '1' }, json: { error: 'rate_limited' } })
    if (failing) return route.fulfill({ status: 503, json: { error: 'unavailable' } })
    if (connects === 1) return route.fulfill({ status: 503, json: { error: 'unavailable' } })
    if (connects <= 7) return route.fulfill({ contentType: 'text/event-stream', body: `event: order_status\ndata: ${JSON.stringify(order)}\n\nevent: reconnect\ndata: {}\n\n` })
    return route.fulfill({ contentType: 'text/event-stream', body: `event: order_status\ndata: ${JSON.stringify(delivered)}\n\nevent: tracking_complete\ndata: ${JSON.stringify({ order_id: id, status: 'DELIVERED' })}\n\n` })
  })
  await register(page)
  await expect.poll(() => connects).toBeGreaterThanOrEqual(2)
  await page.evaluate(() => {
    Object.defineProperty(document, 'visibilityState', { configurable: true, value: 'hidden' })
    document.dispatchEvent(new Event('visibilitychange'))
  })
  await page.waitForTimeout(150)
  const hiddenConnections = connects
  await page.waitForTimeout(850)
  expect(connects).toBe(hiddenConnections)
  await page.evaluate(() => {
    Reflect.deleteProperty(document, 'visibilityState')
    document.dispatchEvent(new Event('visibilitychange'))
  })
  const chat = page.getByRole('region', { name: 'Genie chat' })
  const liveReceipt = chat.getByRole('article', { name: 'Live simulated order' })
  await expect(liveReceipt.getByText('Simulation · DELIVERED', { exact: true })).toBeVisible()
  await expect(chat.getByRole('button', { name: 'Cancel order' })).toBeDisabled()
  const chatConnections = connects
  await page.getByRole('button', { name: /Orders/ }).click()
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await expect(tracker.getByText('Complete', { exact: true })).toBeVisible()
  expect(connects).toBeGreaterThanOrEqual(8)
  expect(connects).toBe(chatConnections)
  limited = true
  await tracker.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(tracker.getByText('Tracking is rate limited. Wait before refreshing.')).toBeVisible()
  const count = connects
  await page.waitForTimeout(1500)
  expect(connects).toBe(count)
  // Disable memory while its actual menu revalidation is pending. The delayed
  // response must not repopulate suggestions after consent is withdrawn.
  let release!: () => void
  const delayed = new Promise<void>(resolve => { release = resolve })
  let menuRequested = false
  const menuPattern = '**/api/restaurants/R901/menu?limit=50'
  await page.route(menuPattern, async route => { menuRequested = true; await delayed; await route.continue() })
  await page.getByRole('button', { name: 'Memory', exact: true }).click()
  const memory = page.getByRole('region', { name: 'Preference memory' })
  await memory.getByRole('button', { name: 'Enable suggestions' }).click()
  try {
    await expect.poll(() => menuRequested).toBe(true)
    await memory.getByRole('button', { name: 'Disable', exact: true }).click()
  } finally { release() }
  await expect(memory.getByText('Private reorder suggestions')).toBeVisible()
  await expect(memory.getByRole('button', { name: 'Add Garden' })).toHaveCount(0)
  await page.unroute(menuPattern)
  await memory.getByRole('button', { name: 'Enable suggestions' }).click()
  await expect(memory.getByRole('button', { name: 'Add Garden' })).toBeVisible()
  limited = false
  failing = true
  const beforeFailures = connects
  await page.getByRole('button', { name: /Orders/ }).click()
  await expect(tracker.getByText('Live tracking disconnected. Click refresh to reconnect.')).toBeVisible({ timeout: 22000 })
  expect(connects - beforeFailures).toBe(5)
})
