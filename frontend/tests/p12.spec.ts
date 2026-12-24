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
  await expect(receipt.getByText(/^Order ref\. [a-f0-9]{8}/)).toBeVisible()
  await expect(page.getByRole('button', { name: 'Toggle MCP trace inspector' })).toContainText(/\d+ ms/)
  await expect(page.locator('.tool-chip:visible').last()).toContainText(/\d+ ms/)
  await page.getByRole('button', { name: 'Cancel order', exact: true }).click()
  await expect(receipt.getByText('Simulation · CANCELLED')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Cancel order', exact: true })).toBeDisabled()
})

test('switches restaurants only after confirmation in catalog, Genie, memory and group', async ({ page }) => {
  const at = new Date().toISOString()
  await page.route('**/api/orders?*', route => route.fulfill({ json: [{
    order_id: randomUUID(), placed_at: at, status: 'DELIVERED', events: [],
    cart: { restaurant: { id: 'R902', name: 'Test Kitchen' }, lines: [{ dish: { id: 'D9011', name: 'Garden' } }] },
  }] }))
  await page.setViewportSize({ width: 1366, height: 900 })
  await register(page)
  await page.getByLabel('Theme').selectOption('light')
  const click = (name: string) => page.getByRole('button', { name, exact: true }).click()
  const modal = page.getByRole('dialog', { name: 'Replace cart?' })
  const move = modal.getByRole('button', { name: 'Replace cart' })
  await click('Catalog')
  await page.locator('.food-card').filter({ has: page.getByRole('heading', { name: 'Demo % Kitchen', exact: true }) })
    .getByRole('button', { name: 'View menu' }).click()
  await click('Add Garden')
  await click('Increase Garden')
  await expect(page.getByText('Total ₹200', { exact: true })).toBeVisible()
  await click('All restaurants')
  await page.locator('.food-card').filter({ has: page.getByRole('heading', { name: 'Test Kitchen', exact: true }) })
    .getByRole('button', { name: 'View menu' }).click()
  await click('Add Garden')
  await expect(modal).toContainText('2 items from Demo % Kitchen')
  const light = await modal.evaluate(node => getComputedStyle(node).backgroundColor)
  await modal.getByRole('button', { name: 'Cancel', exact: true }).click()
  await expect(page.locator('.cart-restaurant strong')).toHaveText('Demo % Kitchen')
  await expect(page.getByText('Total ₹200', { exact: true })).toBeVisible()
  await click('Add Garden'); await move.click()
  await expect(page.locator('.cart-restaurant strong')).toHaveText('Test Kitchen')
  await expect(page.getByText('Total ₹100', { exact: true })).toBeVisible()

  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByLabel('Theme').selectOption('dark')
  await click('Genie')
  await page.getByLabel('Message Genie').fill('show veg food')
  await click('Send'); await click('Choose option 1')
  await expect(modal).toContainText('Test Kitchen')
  expect(await modal.evaluate(node => getComputedStyle(node).backgroundColor)).not.toBe(light)
  expect((await modal.boundingBox())!.width).toBeLessThanOrEqual(390)
  await page.keyboard.press('Escape')
  await expect(modal).toHaveCount(0)
  await expect(page.getByRole('button', { name: 'Review cart switch' })).toHaveCount(0)
  await click('Choose option 1'); await move.click()
  await expect(modal).toHaveCount(0)
  await click('Toggle cart')
  const drawer = page.getByRole('dialog', { name: 'Cart', exact: true })
  await expect(drawer.locator('.cart-restaurant strong')).toHaveText('Demo % Kitchen')
  await page.keyboard.press('Escape')

  await click('Memory'); await click('Enable suggestions'); await click('Add Garden')
  await expect(modal).toContainText('Garden from Test Kitchen')
  await move.click()
  await expect(drawer.locator('.cart-restaurant strong')).toHaveText('Test Kitchen')
  await page.keyboard.press('Escape')

  await click('Account'); await click('Use simulated Pune destination')
  const group = page.getByRole('region', { name: 'Group ordering' })
  await group.getByRole('button', { name: 'Create group' }).click()
  await group.getByLabel('Search group catalog').fill('Garden')
  await group.getByRole('button', { name: 'Search dishes' }).click()
  await group.getByRole('button', { name: 'Choose Garden', exact: true }).first().click()
  await group.getByRole('button', { name: 'Update my items' }).click()
  await click('Lock and review group')
  await expect(modal).toContainText('group basket from Demo % Kitchen')
  await modal.getByRole('button', { name: 'Cancel' }).click()
  await expect(group.getByText('Your current cart is from Test Kitchen.', { exact: false })).toBeVisible()
  await click('Lock and review group'); await move.click()
  await expect(group.getByRole('button', { name: 'Confirm simulated group order' })).toBeVisible()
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

test('tracker reconnects after expiry, renews once and bounds automatic recovery', async ({ page }) => {
  const signedIn = Date.now()
  await page.clock.setFixedTime(signedIn)
  let renewals = 0
  page.on('response', response => {
    if (new URL(response.url()).pathname === '/api/auth/renew' && response.ok()) renewals++
  })
  const id = randomUUID()
  const at = new Date().toISOString()
  const dish = { id: 'D9001', name: 'Garden', price: 100, allergens: [], veg_type: 'veg', jain_friendly: true, spice_level: 0 }
  const order = { order_id: id, placed_at: at, status: 'PLACED', events: [{ status: 'PLACED', occurred_at: at }], cart: { cart_id: 'cart', version: 1, restaurant: { id: 'R901', name: 'Test kitchen', cuisine: 'Indian', rating: 4 }, total_paise: 10000, blockers: [], eta: null, lines: [{ dish, quantity: 1, unit_paise: 10000, subtotal_paise: 10000, blockers: [] }] }, destination: { city: 'Pune', source: 'simulated', address_text: null }, simulated: true }
  const delivered = { ...order, status: 'DELIVERED', events: [...order.events, { status: 'DELIVERED', occurred_at: at }] }
  let connects = 0
  let limited = false
  let failing = false
  let retryAfter = '1'
  await page.route('**/api/genie', route => route.fulfill({ json: {
    session: 'test', revision: 1, ai: false, busy: false, cards: [], order: id,
    history: [{ request_id: 'placed-turn', intent: 'approval', user_text: 'confirm', replies: ['Checking your request…', 'Simulated order placed.'], tools: [] }],
  } }))
  await page.route('**/api/orders?*', route => route.fulfill({ json: [order] }))
  await page.route('**/api/orders/*/stream', route => {
    connects++
    if (limited) return route.fulfill({ status: 429, headers: { 'Retry-After': retryAfter }, json: { error: 'rate_limited' } })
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
  // Resume past the 15-minute bearer lifetime. History and SSE share one renewal.
  await page.clock.setFixedTime(signedIn + 18 * 60_000)
  await page.evaluate(() => {
    Reflect.deleteProperty(document, 'visibilityState')
    document.dispatchEvent(new Event('visibilitychange'))
  })
  const chat = page.getByRole('region', { name: 'Genie chat' })
  const liveReceipt = chat.getByRole('article', { name: 'Live simulated order' })
  await expect(liveReceipt.getByText('Simulation · DELIVERED', { exact: true })).toBeVisible()
  await expect(chat.getByRole('button', { name: 'Cancel order' })).toBeDisabled()
  expect(renewals).toBe(1)
  await expect(liveReceipt.getByText('Order ref. ' + id.slice(0, 8), { exact: false })).toBeVisible()
  const chatConnections = connects
  await page.getByRole('button', { name: /Orders/ }).click()
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await expect(tracker.getByText('Complete', { exact: true })).toBeVisible()
  expect(connects).toBeGreaterThanOrEqual(8)
  expect(connects).toBe(chatConnections)
  limited = true
  await tracker.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(tracker.getByText('Live tracking is busy.', { exact: false })).toBeVisible()
  await expect(tracker.getByRole('alert')).toHaveCount(0)
  const count = connects
  await page.waitForTimeout(1500)
  expect(connects).toBe(count)
  await page.clock.setFixedTime(signedIn + 19 * 60_000)
  // Disable memory while its actual menu revalidation is pending. The delayed
  // response must not repopulate suggestions after consent is withdrawn.
  let release!: () => void
  const delayed = new Promise<void>(resolve => { release = resolve })
  let menuRequested = false
  const menuPattern = '**/api/restaurants/R901/menu?limit=50&diet=*'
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
  // Real backoff for the first retries, then jump the browser's timers to the bound.
  await expect.poll(() => connects - beforeFailures, { timeout: 12000 }).toBe(4)
  await expect(tracker.getByText('Connection interrupted. Reconnecting to live updates…')).toBeVisible()
  const disconnected = tracker.getByText('Live tracking disconnected. Click refresh to reconnect.')
  for (let i = 0; i < 8 && !await disconnected.isVisible(); i++) {
    await page.clock.fastForward(31_000)
    await page.waitForTimeout(250)
  }
  await expect(disconnected).toBeVisible()
  expect(connects - beforeFailures).toBe(9)
  await page.clock.fastForward(300_000)
  await page.waitForTimeout(250)
  expect(connects - beforeFailures).toBe(9)
  // Coming back online restarts tracking without a manual refresh.
  failing = false
  await page.evaluate(() => window.dispatchEvent(new Event('online')))
  await expect(tracker.getByText('Complete', { exact: true })).toBeVisible()

  // Refusals are bounded too, and each one waits at least the server's Retry-After.
  limited = true
  retryAfter = '30'
  const beforeRefusals = connects
  await tracker.getByRole('button', { name: 'Refresh', exact: true }).click()
  const exhausted = tracker.getByText('Live tracking is still busy. Your order is unaffected. Refresh to try again.')
  for (let i = 0; i < 16 && !await exhausted.isVisible(); i++) {
    await page.clock.fastForward(61_000)
    await page.waitForTimeout(250)
  }
  await expect(exhausted).toBeVisible()
  expect(connects - beforeRefusals).toBeLessThanOrEqual(13)
  // Giving up does not discard the last wait. Refresh still holds until it has passed.
  limited = false
  const afterRefusals = connects
  await tracker.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(tracker.getByText('Live tracking is busy.', { exact: false })).toBeVisible()
  await page.waitForTimeout(1500)
  expect(connects).toBe(afterRefusals)
  await page.clock.fastForward(30_000)
  await expect(tracker.getByText('Complete', { exact: true })).toBeVisible()
  expect(connects).toBe(afterRefusals + 1)
})

test('an expired live stream resumes once and a revoked session returns to login', async ({ page }) => {
  const id = randomUUID()
  let streams = 0
  let renewals = 0
  await page.route('**/api/genie', route => route.fulfill({ json: {
    session: 'test', revision: 1, ai: false, busy: false, cards: [], order: id, history: [],
  } }))
  await page.route('**/api/orders/*/stream', route => {
    streams++
    const event = streams === 1 ? 'error' : 'tracking_complete'
    const payload = streams === 1 ? { code: 'authentication_required' } : { order_id: id, status: 'DELIVERED' }
    return route.fulfill({
      contentType: 'text/event-stream',
      body: `event: ${event}\ndata: ${JSON.stringify(payload)}\n\n`,
    })
  })
  await page.route('**/api/auth/renew', async route => {
    renewals++
    if (renewals <= 2) await route.continue()
    else await route.fulfill({ status: 401, json: { error: 'unauthorized' } })
  })
  await register(page)
  await expect.poll(() => streams).toBe(2)
  expect(renewals).toBe(1)
  const now = Date.now()
  await page.clock.setFixedTime(now + 18 * 60_000)
  await page.getByRole('button', { name: /Orders/ }).click()
  // The second exchange must present the replacement. A spent grant gets 401.
  const refresh = page.getByRole('button', { name: 'Refresh', exact: true })
  const rotated = page.waitForResponse(r => new URL(r.url()).pathname === '/api/auth/renew' && r.ok())
  await refresh.click()
  await rotated
  await expect(refresh).toBeEnabled()
  expect(renewals).toBe(2)
  await page.clock.setFixedTime(now + 2 * 60 * 60_000)
  await refresh.click()
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeVisible()
  await expect(page.getByText('Your session ended. Sign in again to resume tracking.')).toBeVisible()
  expect(renewals).toBe(3)
  expect(await page.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)]))
    .toEqual(['theme'])
})

test('order history filters, simulator scooter/steam, one-shot celebration, reorder switching and reduced motion', async ({ page }) => {
  const screenshots = path.resolve('..', '.cache', 'p12-screenshots')
  mkdirSync(screenshots, { recursive: true })
  const now = Date.now()
  const iso = (offsetSec: number) => new Date(now + offsetSec * 1000).toISOString()

  const deliveredId = randomUUID()
  const transitId = randomUUID()
  const prepId = randomUUID()
  const cancelledId = randomUUID()

  const makeOrder = (
    id: string,
    status: string,
    rid: string,
    rname: string,
    dishId: string,
    dishName: string,
    qty: number,
    unitPaise: number,
    placedAt: string,
    events: { status: string; occurred_at: string }[],
    travelMinutes: number | null = 12,
  ) => ({
    order_id: id,
    placed_at: placedAt,
    status,
    events,
    destination: { id: randomUUID(), revision: 1, city: 'Pune', source: 'simulated', address_text: 'Simulated Pune reference' },
    cart: {
      cart_id: randomUUID(),
      version: 1,
      restaurant: { id: rid, name: rname, city: 'Pune', cuisine: 'Example', rating: 4.5, open_hours: '18:00-02:00', is_open: true, price_band: 1 },
      lines: [{
        dish: { id: dishId, name: dishName, price: unitPaise / 100, allergens: [], veg_type: 'veg', jain_friendly: true, spice_level: 1 },
        quantity: qty,
        unit_paise: unitPaise,
        subtotal_paise: qty * unitPaise,
        blockers: [],
      }],
      total_paise: qty * unitPaise,
      additional_fees_paise: 0,
      constraints: { diet: 'veg', allergens: [], unresolved: [], max_total_paise: 50000, max_eta_minutes: null },
      blockers: [],
      eta: { prep_minutes: 10, travel_minutes: travelMinutes, total_minutes: travelMinutes == null ? null : 10 + travelMinutes, destination_type: 'simulated_city' },
    },
    simulated: true,
  })

  const ordersSeed = [
    makeOrder(prepId, 'PREPARING', 'R902', 'Test Kitchen', 'D9011', 'Garden', 1, 10000, iso(-60), [
      { status: 'PLACED', occurred_at: iso(-60) },
      { status: 'ACCEPTED', occurred_at: iso(-45) },
      { status: 'PREPARING', occurred_at: iso(-20) },
    ]),
    makeOrder(transitId, 'OUT_FOR_DELIVERY', 'R901', 'Demo % Kitchen', 'D9001', 'Garden', 2, 10000, iso(-900), [
      { status: 'PLACED', occurred_at: iso(-900) },
      { status: 'ACCEPTED', occurred_at: iso(-880) },
      { status: 'PREPARING', occurred_at: iso(-840) },
      { status: 'OUT_FOR_DELIVERY', occurred_at: iso(-300) },
    ], 12),
    makeOrder(deliveredId, 'DELIVERED', 'R902', 'Test Kitchen', 'D9015', 'Plain', 1, 20000, iso(-3600), [
      { status: 'PLACED', occurred_at: iso(-3600) },
      { status: 'ACCEPTED', occurred_at: iso(-3580) },
      { status: 'PREPARING', occurred_at: iso(-3500) },
      { status: 'OUT_FOR_DELIVERY', occurred_at: iso(-3000) },
      { status: 'DELIVERED', occurred_at: iso(-2400) },
    ]),
    makeOrder(cancelledId, 'CANCELLED', 'R901', 'Demo % Kitchen', 'D9005', 'Plain', 1, 20000, iso(-7200), [
      { status: 'PLACED', occurred_at: iso(-7200) },
      { status: 'CANCELLED', occurred_at: iso(-7190) },
    ]),
  ]

  let emitDelivered = false
  await page.route('**/api/orders?*', route => route.fulfill({ json: ordersSeed }))
  await page.route('**/api/orders/*/stream', route => {
    const url = route.request().url()
    const id = ordersSeed.find(o => url.includes(o.order_id))?.order_id
    let record = ordersSeed.find(o => o.order_id === id) ?? ordersSeed[0]
    if (emitDelivered && record.order_id === transitId) {
      record = {
        ...record,
        status: 'DELIVERED',
        events: [...record.events, { status: 'DELIVERED', occurred_at: iso(0) }],
      }
    }
    const body = `event: order_status\ndata: ${JSON.stringify(record)}\n\nevent: tracking_complete\ndata: ${JSON.stringify({ order_id: record.order_id, status: record.status })}\n\n`
    return route.fulfill({ status: 200, contentType: 'text/event-stream', body })
  })

  await page.setViewportSize({ width: 1366, height: 900 })
  await register(page)
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await page.getByRole('button', { name: /Orders/ }).click()
  await expect(tracker).toBeVisible()

  // Initial load must NOT celebrate already-delivered order!
  await expect(tracker.locator('.order-celebration')).toHaveCount(0)

  // PREPARING state shows cooking steam and simulated label in both themes
  await expect(tracker.locator('.sim-kitchen-pot.is-cooking')).toBeVisible()
  await expect(tracker.getByText('Simulated · no GPS')).toBeVisible()
  for (const theme of ['light', 'dark']) {
    await page.getByLabel('Theme').selectOption(theme)
    await page.screenshot({ path: path.join(screenshots, `1366-${theme}-orders-preparing.png`), animations: 'disabled' })
  }

  // Filter pills and search
  await tracker.getByRole('button', { name: 'Delivered (1)' }).click()
  await expect(tracker.locator('.order-list-item')).toHaveCount(1)
  await tracker.getByRole('button', { name: 'All (4)' }).click()
  await tracker.getByLabel('Search order history').fill('Demo % Kitchen')
  await expect(tracker.locator('.order-list-item')).toHaveCount(2)
  await tracker.getByLabel('Search order history').fill('')

  // Switch to OUT_FOR_DELIVERY order to verify scooter progress
  await tracker.locator('.order-list-item').filter({ hasText: 'Out for delivery' }).click()
  await expect(tracker.locator('.sim-scooter.is-moving')).toBeVisible()
  await expect(tracker.getByText(/On the way · simulated progress/)).toBeVisible()
  for (const theme of ['light', 'dark']) {
    await page.getByLabel('Theme').selectOption(theme)
    await page.screenshot({ path: path.join(screenshots, `1366-${theme}-orders-transit.png`), animations: 'disabled' })
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await page.getByLabel('Theme').selectOption('light')
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  const title = tracker.getByRole('heading', { level: 1 })
  for (const width of [390, 360]) {
    await page.setViewportSize({ width, height: 800 })
    await tracker.locator('.sim-route-card').evaluate(node => node.scrollIntoView({ block: 'center' }))
    await expect(title).toBeInViewport({ ratio: 1 })
    expect(await title.evaluate(el =>
      el.getBoundingClientRect().top >= document.querySelector('.site-header')!.getBoundingClientRect().bottom - 1,
    )).toBe(true)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(width)
    await expect(tracker.getByText('Order ID: ' + transitId)).toBeVisible()
  }
  await page.setViewportSize({ width: 390, height: 844 })
  await tracker.locator('.sim-route-card').scrollIntoViewIfNeeded()
  await page.screenshot({ path: path.join(screenshots, '390-light-orders-transit.png'), animations: 'disabled' })
  await page.getByLabel('Theme').selectOption('dark')
  await page.screenshot({ path: path.join(screenshots, '390-dark-orders-transit.png'), animations: 'disabled' })

  // Capture catalog dimensional cards screenshot in both themes
  await page.setViewportSize({ width: 1366, height: 900 })
  await page.getByRole('button', { name: 'Catalog', exact: true }).click()
  for (const theme of ['light', 'dark']) {
    await page.getByLabel('Theme').selectOption(theme)
    await page.screenshot({ path: path.join(screenshots, `1366-${theme}-catalog-cards.png`), animations: 'disabled' })
  }

  // Live transition to DELIVERED triggers one-shot celebration
  await page.getByRole('button', { name: /Orders/ }).click()
  emitDelivered = true
  await tracker.getByRole('button', { name: 'Refresh', exact: true }).click()
  await expect(tracker.locator('.order-celebration.celebration-delivered')).toBeVisible()
  await page.getByLabel('Theme').selectOption('light')
  await page.screenshot({ path: path.join(screenshots, '1366-light-orders-celebration.png'), animations: 'disabled' })
  await page.getByLabel('Theme').selectOption('dark')
  await page.screenshot({ path: path.join(screenshots, '1366-dark-orders-celebration.png'), animations: 'disabled' })

  // Re-opening/re-selecting must NOT replay celebration once dismissed or refreshed
  await tracker.locator('.order-list-item').first().click()
  await tracker.getByRole('button', { name: 'Refresh', exact: true }).click()
  await page.waitForTimeout(8100)
  await expect(tracker.locator('.order-celebration')).toHaveCount(0)
  await tracker.locator('.order-list-item').filter({ hasText: 'Delivered' }).first().click()
  await expect(tracker.locator('.order-celebration')).toHaveCount(0)

  // Reduced motion suppresses steam/scooter animations and celebration bursts
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await tracker.locator('.order-list-item').filter({ hasText: 'Preparing' }).click()
  const steamAnim = await tracker.locator('.steam-wisp-1').evaluate(el => getComputedStyle(el).animationName)
  expect(steamAnim).toBe('none')

  // Reorder UX: add from Demo % Kitchen, then reorder from Test Kitchen -> explicit switch dialog
  await tracker.locator('.order-list-item').filter({ hasText: 'Demo % Kitchen' }).first().click()
  await tracker.getByRole('button', { name: 'Reorder', exact: true }).click()
  await expect(tracker.locator('.reorder-notice.is-ok')).toBeVisible()
  await tracker.locator('.order-list-item').filter({ hasText: 'Test Kitchen' }).first().click()
  await tracker.getByRole('button', { name: 'Reorder', exact: true }).click()
  const modal = page.getByRole('dialog', { name: 'Replace cart?' })
  await expect(modal).toContainText('Demo % Kitchen')
  await modal.getByRole('button', { name: 'Cancel', exact: true }).click()
  await expect(modal).toHaveCount(0)
  await tracker.getByRole('button', { name: 'Reorder', exact: true }).click()
  await modal.getByRole('button', { name: 'Replace cart' }).click()
  await expect(modal).toHaveCount(0)
  await expect(tracker.locator('.reorder-notice.is-ok')).toContainText('Test Kitchen')
})
