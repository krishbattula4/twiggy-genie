import { randomUUID } from 'node:crypto'
import { mkdirSync, writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Locator, type Page } from '@playwright/test'

// Orders here are real rows created through the interface. Only the simulator clock moves.
const shots = path.resolve('..', '.cache', 'p12-h-journeys')
const DESKTOP = { width: 1366, height: 900 }
const MOBILE = { width: 390, height: 844 }

async function advance(page: Page, seconds: number) {
  writeFileSync(process.env.SIMULATOR_CLOCK_FILE!, String(seconds))
  await page.clock.setFixedTime(Date.now() + seconds * 1000)
}

test.beforeAll(() => { mkdirSync(shots, { recursive: true }) })
test.beforeEach(() => { writeFileSync(process.env.SIMULATOR_CLOCK_FILE!, '0') })

const button = (scope: Page | Locator, name: string) => scope.getByRole('button', { name, exact: true })

async function register(page: Page, budget: string) {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  await button(page, 'Create account').click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await page.getByLabel('Default budget').fill(budget)
  await button(page, 'Create account').click()
  await expect(page.getByRole('alert')).toContainText('Account created')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await button(page, 'Sign in').click()
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
}

/** Let theme colours finish fading. Steam, scooter and spark animations keep running. */
const settle = (page: Page) => page.evaluate(async () => {
  await Promise.all(document.getAnimations()
    .filter(a => a instanceof CSSTransition && !['left', 'width'].includes(a.transitionProperty))
    .map(a => a.finished.catch(() => undefined)))
})

/** Capture what a customer sees without scrolling, in both themes and layouts. */
async function capture(page: Page, name: string, subject: Locator, sizes = [DESKTOP, MOBILE]) {
  for (const size of sizes) {
    await page.setViewportSize(size)
    for (const theme of ['light', 'dark']) {
      await page.getByLabel('Theme').selectOption(theme)
      await settle(page)
      await expect(subject).toBeInViewport({ ratio: 0.9 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width)
      await page.screenshot({ path: path.join(shots, `${name}-${size.width}-${theme}.png`) })
    }
  }
  await page.setViewportSize(DESKTOP)
}

/** True only when the browser is changing the element's rendered style over time. */
async function moves(target: Locator) {
  const read = () => target.evaluate(node => { const s = getComputedStyle(node); return `${s.opacity} ${s.transform}` })
  const first = await read()
  await expect.poll(read).not.toBe(first)
}

const left = (target: Locator) => target.evaluate(node => parseFloat((node as HTMLElement).style.left))

async function addFromCatalog(page: Page, dish: string) {
  await button(page, 'Catalog').click()
  const cards = page.locator('.food-card')
  await cards.filter({ has: page.getByRole('heading', { name: 'Demo % Kitchen', exact: true }) })
    .getByRole('button', { name: 'View menu' }).click()
  await button(page, `Add ${dish}`).click()
}

test('customer checks out from the cart and follows a real order to delivery without Genie', async ({ page }) => {
  test.setTimeout(120000)
  const confirms: number[] = []
  let turns = 0
  page.on('response', r => { if (r.url().endsWith('/api/orders/confirm')) confirms.push(r.status()) })
  page.on('request', r => { if (r.url().endsWith('/api/genie/turn')) turns++ })
  await page.setViewportSize(DESKTOP)
  await register(page, '500')

  await button(page, 'Orders').click()
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await button(tracker, 'Browse catalog').click()
  await addFromCatalog(page, 'Garden')
  await capture(page, '01-food-cards', page.locator('.food-card').first(), [DESKTOP])
  const card = page.locator('.food-card').first()
  await page.mouse.move(0, 0)
  await expect(card).toHaveCSS('transform', 'none')
  const flat = await card.evaluate(n => getComputedStyle(n).boxShadow)
  await card.hover()
  await expect.poll(() => card.evaluate(n => getComputedStyle(n).transform)).toBe('matrix(1, 0, 0, 1, 0, -3)')
  expect(await card.evaluate(n => getComputedStyle(n).boxShadow)).not.toBe(flat)

  await button(page, 'Use simulated Pune destination').click()
  await button(page, 'Preview order').click()
  const review = page.getByRole('article', { name: 'Checkout review' })
  const place = button(review, 'Place simulated order · ₹100')
  await expect(place).toBeInViewport()
  expect(confirms).toEqual([])
  // Browsing does not discard a review. Editing the cart does.
  await button(page, 'All restaurants').click()
  await expect(page.getByRole('heading', { name: 'Test Kitchen', exact: true })).toBeVisible()
  await expect(place).toBeEnabled()
  await capture(page, '02-checkout-review', review, [DESKTOP])
  await button(page, 'Increase Garden').click()
  await expect(review).toHaveCount(0)
  await button(page, 'Decrease Garden').click()
  await expect(page.getByText('Total ₹100', { exact: true })).toBeVisible()

  // An expired review cannot be approved and is replaced in place.
  await button(page, 'Preview order').click()
  await expect(place).toBeEnabled()
  await advance(page, 301)
  await expect(review.getByText('This review has expired.', { exact: false })).toBeVisible()
  await expect(place).toHaveCount(0)
  await button(review, 'Refresh review').click()
  await expect(place).toBeEnabled()
  await place.dblclick()

  // Placement opens live tracking directly.
  await expect(page).toHaveURL(/#orders$/)
  const celebration = tracker.locator('.order-celebration')
  await expect(celebration).toContainText('Simulated order placed!')
  await moves(celebration.locator('.celebration-burst i').first())
  await page.screenshot({ path: path.join(shots, '03-placed-burst.png') })
  await capture(page, '03-placed', celebration)
  expect(confirms).toEqual([200])
  const progress = tracker.getByRole('group', { name: 'Simulated delivery progress' })
  const scooter = progress.locator('.sim-scooter')
  await expect(progress).toContainText('Waiting for kitchen acceptance')
  await expect(button(tracker, 'Cancel simulated order')).toBeEnabled()

  await advance(page, 301 + 20)
  await expect(progress).toContainText('Kitchen accepted')
  await capture(page, '04-accepted', progress)

  await advance(page, 301 + 60)
  await expect(progress).toContainText('Cooking in the kitchen')
  for (const wisp of ['.steam-wisp-1', '.steam-wisp-2', '.steam-wisp-3']) await moves(progress.locator(wisp))
  const early = await left(scooter)
  await advance(page, 301 + 6 * 60)
  await expect.poll(() => left(scooter)).toBeGreaterThan(early)
  await capture(page, '05-preparing-steam', progress)

  await advance(page, 301 + 10 * 60 + 30)
  await expect(progress).toContainText('On the way')
  await moves(scooter)
  const depart = await left(scooter)
  const eta = Number((await progress.getByText(/Estimated \d+ min/).textContent())!.match(/\d+/)![0])
  await advance(page, 301 + Math.round((10 + (eta - 10) * 0.7) * 60))
  await expect.poll(() => left(scooter)).toBeGreaterThan(depart)
  await capture(page, '06-on-the-way-scooter', progress)

  await advance(page, 301 + eta * 60 + 20)
  await expect(celebration).toContainText('Simulated order delivered!')
  await capture(page, '07-delivered', celebration)
  await expect(progress).toContainText('Delivered (simulated)')
  await expect(celebration).toHaveCount(0)
  await button(tracker, 'Refresh').click()
  await expect(celebration).toHaveCount(0)

  // History, reorder with a reachable cart, then delivered-order memory.
  await button(tracker, 'Delivered (1)').click()
  await expect(tracker.locator('.order-list-item')).toHaveCount(1)
  await button(tracker, 'Reorder').click()
  await expect(tracker.getByText('Added 1 item from Demo % Kitchen.').or(tracker.getByText('Replaced cart with 1 item from Demo % Kitchen.'))).toBeVisible()
  await capture(page, '08-history-reorder', tracker.locator('.tracker-detail-head'), [DESKTOP])
  await button(tracker, 'View cart').click()
  const drawer = page.getByRole('dialog', { name: 'Cart', exact: true })
  await expect(drawer.getByText('Total ₹100', { exact: true })).toBeVisible()
  await button(drawer, 'Preview order').click()
  await expect(button(drawer, 'Place simulated order · ₹100')).toBeEnabled()
  await page.keyboard.press('Escape')
  await button(page, 'Memory').click()
  await button(page, 'Enable suggestions').click()
  await expect(button(page, 'Add Garden')).toBeVisible()
  await capture(page, '09-memory', button(page, 'Add Garden'))
  expect(turns).toBe(0)
})

test('orders above ₹2,000 need a second approval and a lost reply never orders twice', async ({ page }) => {
  await page.setViewportSize(MOBILE)
  await register(page, '3000')
  await addFromCatalog(page, 'Spiced')
  const toggle = page.getByRole('region', { name: 'Catalog' }).getByRole('button', { name: 'Toggle cart' })
  await expect(toggle).toContainText('₹300')
  await toggle.click()
  const drawer = page.getByRole('dialog', { name: 'Cart', exact: true })
  for (let quantity = 2; quantity <= 7; quantity++) {
    await button(drawer, 'Increase Spiced').click()
    await expect(drawer.locator('.qty-value')).toHaveText(String(quantity))
  }
  await button(drawer, 'Use simulated Pune destination').click()
  await button(drawer, 'Preview order').click()
  const review = drawer.getByRole('article', { name: 'Checkout review' })
  await expect(review).toContainText('2 approval(s) required')
  await button(review, 'Approve ₹2,100 · step 1 of 2').click()
  const second = page.getByRole('dialog', { name: 'Confirm this amount again' })
  await expect(second).toContainText('above ₹2,000')
  await expect(button(second, 'Cancel')).toBeFocused()
  for (const theme of ['light', 'dark']) {
    await page.evaluate(value => { document.documentElement.dataset.theme = value }, theme)
    await settle(page)
    await page.screenshot({ path: path.join(shots, `10-second-approval-390-${theme}.png`) })
  }
  // Escape declines only the second approval. The cart and first approval remain.
  await page.keyboard.press('Escape')
  await expect(second).toHaveCount(0)
  await expect(review).toContainText('First approval recorded')
  await button(review, 'Review second approval · ₹2,100').click()

  // The server places the order but the browser never receives the reply.
  await page.route('**/api/orders/confirm', async route => { await route.fetch(); await route.abort() }, { times: 1 })
  await button(second, 'Place simulated order · ₹2,100').click()
  await expect(review.getByRole('alert')).toContainText('never places a second order')
  await button(review, 'Check this order').click()
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await expect(tracker.locator('.order-celebration')).toContainText('Simulated order placed!')
  await expect(tracker.locator('.order-list-item')).toHaveCount(1)
  await expect(tracker.locator('.tracker-detail')).toContainText('Total ₹2,100')
  await button(tracker, 'Cancel simulated order').click()
  await expect(tracker.getByText('Order cancelled · simulation stopped')).toBeVisible()
  await expect(button(tracker, 'Cancelled (1)')).toBeVisible()
})

test('Genie orders show the same progress in chat and announce delivery there', async ({ page }) => {
  test.setTimeout(90000)
  await page.setViewportSize(DESKTOP)
  await register(page, '500')
  await button(page, 'Account & profile').click()
  await button(page, 'Use simulated Pune destination').click()
  await expect(page.getByText('Simulated destination', { exact: true })).toBeVisible()
  await button(page, 'Genie chat').click()
  await page.getByLabel('Message Genie').fill('show veg food')
  await button(page, 'Send').click()
  await button(page, 'Choose option 1').click()
  await expect(page.getByText('Total ₹100', { exact: true })).toBeVisible()
  await button(page, 'Review with Genie').click()
  await button(page, 'Confirm simulation · ₹100').click()
  const chat = page.getByRole('region', { name: 'Genie chat' })
  const receipt = chat.getByRole('article', { name: 'Live simulated order' })
  const toast = page.locator('.celebration-toast')
  await expect(toast).toContainText('Simulated order placed!')
  await page.getByLabel('Theme').selectOption('dark')
  await expect(toast).toHaveCSS('background-color', 'rgb(26, 25, 23)')
  await button(toast, 'Dismiss order update').click()
  await expect(toast).toHaveCount(0)
  const progress = receipt.getByRole('group', { name: 'Simulated delivery progress' })

  await advance(page, 6 * 60)
  await expect(progress).toContainText('Cooking in the kitchen')
  await moves(progress.locator('.steam-wisp-1'))
  await progress.scrollIntoViewIfNeeded()
  await capture(page, '11-genie-preparing', progress, [DESKTOP])
  const eta = Number((await progress.getByText(/Estimated \d+ min/).textContent())!.match(/\d+/)![0])
  await advance(page, Math.round((10 + (eta - 10) / 2) * 60))
  await expect(progress).toContainText('On the way')
  await moves(progress.locator('.sim-scooter'))
  await capture(page, '12-genie-on-the-way', progress, [DESKTOP])
  await advance(page, eta * 60 + 20)
  await expect(toast).toContainText('Simulated order delivered!')
  await capture(page, '13-genie-delivered', toast)
  const [note, send] = [await toast.boundingBox(), await button(chat, 'Send').boundingBox()]
  expect(note!.y + note!.height).toBeLessThanOrEqual(send!.y)
  await button(toast, 'View order').click()
  await expect(page).toHaveURL(/#orders$/)
  await expect(page.getByRole('region', { name: 'Orders and live tracking' }).getByText('Delivered (simulated)')).toBeVisible()
})
