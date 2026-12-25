import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test } from '@playwright/test'
import { addFromCatalog, advance, button, capture, DESKTOP, left, MOBILE, moves, register, setSimulator, reach, settle, shots, WIDE } from './journey'

test.beforeAll(() => { mkdirSync(shots, { recursive: true }) })
test.beforeEach(() => setSimulator(0))

test('customer checks out from the cart and follows a real order to delivery without Genie', async ({ page }) => {
  test.setTimeout(240000)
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
  // Labels stay readable whatever the photograph behind them.
  for (const theme of ['light', 'dark']) {
    await page.getByLabel('Theme').selectOption(theme)
    await settle(page)
    const ratios = await page.locator('.food-visual-top .badge').evaluateAll(nodes => nodes.map(node => {
      const style = getComputedStyle(node)
      const context = document.createElement('canvas').getContext('2d', { willReadFrequently: true })!
      const paint = (...colors: string[]) => {
        context.clearRect(0, 0, 1, 1)
        for (const color of colors) { context.fillStyle = color; context.fillRect(0, 0, 1, 1) }
        return [...context.getImageData(0, 0, 1, 1).data]
      }
      const luminance = (rgb: number[]) => rgb.slice(0, 3).map(v => v / 255)
        .map(v => v <= 0.04045 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4)
        .reduce((sum, v, i) => sum + v * [0.2126, 0.7152, 0.0722][i], 0)
      const base = paint(style.backgroundColor, style.backgroundImage.match(/rgba?\([^)]+\)/)![0])
      if (paint(style.backgroundColor)[3] !== 255) return 0
      const [a, b] = [luminance(paint(style.color)), luminance(base)].sort((x, y) => y - x)
      return (a + 0.05) / (b + 0.05)
    }))
    expect(ratios.length).toBeGreaterThan(1)
    expect(Math.min(...ratios)).toBeGreaterThanOrEqual(4.5)
  }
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
  const placed = Date.now()

  // Placement opens live tracking directly.
  await expect(page).toHaveURL(/#orders$/)
  const celebration = tracker.locator('.order-celebration')
  await expect(celebration).toContainText('Simulated order placed!')
  await moves(celebration.locator('.celebration-burst i').first())
  expect(await page.locator('.confetti i').count()).toBeGreaterThan(50)
  await moves(page.locator('.confetti i').nth(30))
  await page.waitForTimeout(900)
  await page.screenshot({ path: path.join(shots, '03-placed-burst.png') })
  await capture(page, '03-placed', celebration)
  expect(confirms).toEqual([200])
  const progress = tracker.getByRole('group', { name: 'Simulated delivery progress' })
  const scooter = progress.locator('.sim-scooter')
  const marker = progress.locator('.sim-marker')
  const remaining = progress.locator('.sim-remaining strong')
  const confetti = page.locator('.confetti i')
  // The clock is not moved again: this is the full two-minute order a customer sees.
  await expect(progress).toContainText('Waiting for kitchen acceptance')
  await expect(button(tracker, 'Cancel simulated order')).toBeEnabled()
  await expect(progress).toContainText('Real-world estimate: 14 min')
  await expect(progress).toContainText('10 min cooking + 4 min travel. This simulation takes about 2 min.')
  const secondsLeft = async () => {
    const [, minutes, seconds] = (await remaining.textContent())!.match(/^(\d+):(\d\d)$/)!
    return Number(minutes) * 60 + Number(seconds)
  }
  const onServer = () => (Date.now() - placed) / 1000

  await expect(progress).toContainText('Kitchen accepted', { timeout: 20000 })
  await expect(button(tracker, 'Cancel simulated order')).toHaveCount(0)
  await capture(page, '04-accepted', progress, [DESKTOP])

  await expect(progress).toContainText('Cooking in the kitchen', { timeout: 20000 })
  for (const wisp of ['.steam-wisp-1', '.steam-wisp-2', '.steam-wisp-3']) await moves(progress.locator(wisp))
  // Food is still in the kitchen. No bike may be on the road yet.
  await expect(scooter).toHaveCount(0)
  const early = await left(marker)
  await capture(page, '05-preparing-steam', progress, [DESKTOP, WIDE, MOBILE])
  await expect.poll(() => left(marker)).toBeGreaterThan(early)
  expect(Math.abs(await secondsLeft() + onServer() - 120)).toBeLessThan(5)

  await expect(progress).toContainText('On the way · simulated progress', { timeout: 60000 })
  await expect(progress.locator('.steam-wisp')).toHaveCount(0)
  for (const part of ['.bike-body', '.bike-wheel >> nth=0', '.scene-road']) await moves(progress.locator(part))
  const depart = await left(scooter)
  await capture(page, '06-on-the-way-scooter', progress, [DESKTOP, WIDE, MOBILE])
  await expect.poll(() => left(scooter)).toBeGreaterThan(depart)
  expect(await secondsLeft()).toBeLessThan(30)

  await expect(celebration).toContainText('Simulated order delivered!', { timeout: 45000 })
  expect(Math.abs(onServer() - 121)).toBeLessThan(6)
  expect(await confetti.count()).toBeGreaterThan(80)
  await moves(confetti.nth(40))
  await page.waitForTimeout(900)
  await page.screenshot({ path: path.join(shots, '07-delivered-confetti-1366.png') })
  await capture(page, '07-delivered', celebration)
  await expect(progress).toContainText('Delivered (simulated)')
  await expect(celebration).toHaveCount(0, { timeout: 10000 })
  const listed = page.waitForResponse(r => new URL(r.url()).pathname === '/api/orders')
  await button(tracker, 'Refresh').click()
  const [saved] = await (await listed).json() as { placed_at: string; events: { occurred_at: string }[] }[]
  expect(saved.events.map(event => (Date.parse(event.occurred_at) - Date.parse(saved.placed_at)) / 1000))
    .toEqual([0, 15, 30, 90, 120])
  await expect(celebration).toHaveCount(0)
  await expect(confetti).toHaveCount(0)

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
  test.setTimeout(120000)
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
  const placed = Date.now()
  const chat = page.getByRole('region', { name: 'Genie chat' })
  const receipt = chat.getByRole('article', { name: 'Live simulated order' })
  const toast = page.locator('.celebration-toast')
  await expect(toast).toContainText('Simulated order placed!')
  expect(await page.locator('.confetti i').count()).toBeGreaterThan(50)
  await page.getByLabel('Theme').selectOption('dark')
  await expect(toast).toHaveCSS('background-color', 'rgb(26, 25, 23)')
  await button(toast, 'Dismiss order update').click()
  await expect(toast).toHaveCount(0)
  const progress = receipt.getByRole('group', { name: 'Simulated delivery progress' })

  reach(placed, 35)
  await expect(progress).toContainText('Cooking in the kitchen')
  await moves(progress.locator('.steam-wisp-1'))
  await progress.scrollIntoViewIfNeeded()
  await capture(page, '11-genie-preparing', progress, [DESKTOP, WIDE])
  await expect(progress).toContainText('Real-world estimate: 14 min')
  reach(placed, 95)
  await expect(progress).toContainText('On the way · simulated progress')
  await moves(progress.locator('.bike-body'))
  await capture(page, '12-genie-on-the-way', progress, [DESKTOP])
  reach(placed, 120)
  await expect(toast).toContainText('Simulated order delivered!')
  await moves(page.locator('.confetti i').nth(40))
  await capture(page, '13-genie-delivered', toast)
  const [note, send] = [await toast.boundingBox(), await button(chat, 'Send').boundingBox()]
  expect(note!.y + note!.height).toBeLessThanOrEqual(send!.y)
  await button(toast, 'View order').click()
  await expect(page).toHaveURL(/#orders$/)
  await expect(page.getByRole('region', { name: 'Orders and live tracking' }).getByText('Delivered (simulated)')).toBeVisible()

  // Status and past orders in plain words. Memory is off until asked for, and nothing is ordered.
  const ask = async (text: string) => {
    await page.getByLabel('Message Genie').fill(text)
    await button(chat, 'Send').click()
  }
  const reply = chat.locator('.bubble-genie .bubble-text').last()
  await button(page, 'Genie chat').click()
  await ask('mera order kahan hai')
  await expect(reply).toContainText('Demo % Kitchen ka order deliver ho chuka hai')
  await expect(chat.locator('.chat-turn').last().locator('.tool-chip')).toHaveText(/^track_order · ok/)
  await ask('reorder my last order')
  await expect(reply).toContainText('Past-order memory is off')
  await expect(chat.locator('.chat-turn').last().locator('.tool-chip')).toHaveCount(0)
  const enable = button(chat, 'Turn on past-order memory')
  await capture(page, '14-genie-memory-off', enable)
  await enable.click()
  await expect(enable).toHaveCount(0)
  await expect(page.getByLabel('Message Genie')).toHaveValue('reorder my last order')
  // Sending straight after a press inside the chat must still bring the new reply into view.
  await button(chat, 'Send').evaluate((node: HTMLElement) => {
    document.querySelector('.conversation')!.dispatchEvent(new PointerEvent('pointerdown'))
    node.click()
  })
  await expect(reply).toContainText('Added 1 × Garden from Demo % Kitchen')
  await expect.poll(() => chat.locator('.chat-turn').last().evaluate(node =>
    Math.abs(node.getBoundingClientRect().top - document.querySelector('.conversation')!.getBoundingClientRect().top))).toBeLessThan(24)
  await expect(chat.locator('.chat-turn').last().locator('.tool-chip')).toHaveCount(4)
  await capture(page, '15-genie-reordered', reply)
  await page.setViewportSize(DESKTOP)
  await expect(page.getByLabel('Cart', { exact: true }).getByText('Total ₹100', { exact: true })).toBeVisible()
  await expect(button(chat, 'Confirm simulation · ₹100')).toHaveCount(0)
  await ask('checkout')
  await expect(button(chat, 'Confirm simulation · ₹100')).toBeVisible()
  await button(page, 'Orders').click()
  await expect(button(page, 'Delivered (1)')).toBeVisible()
  // The Memory page shares the same consent, and turning it off there applies to the chat.
  await button(page, 'Memory').click()
  await button(page, 'Disable').click()
  await button(page, 'Genie chat').click()
  await ask('pichla order phir se karo')
  await expect(reply).toContainText('Past-order memory band hai')
})

test('an older order that is not selected still reaches delivery and celebrates on time', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  await register(page, '500')
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  const placed: number[] = []
  for (let i = 0; i < 2; i++) {
    if (i === 0) {
      await addFromCatalog(page, 'Garden')
      await button(page, 'Use simulated Pune destination').click()
    } else {
      // The catalog keeps the menu that was open.
      await button(page, 'Catalog').click()
      await button(page, 'Add Garden').click()
    }
    await button(page, 'Preview order').click()
    await button(page, 'Place simulated order · ₹100').click()
    placed.push(Date.now())
    await expect(tracker.locator('.order-celebration')).toContainText('Simulated order placed!')
    // The second order starts well after the first.
    if (i === 0) reach(placed[0], 60)
  }
  const [newer, older] = [0, 1].map(i => tracker.locator('.order-list-item').nth(i))
  await expect(tracker.locator('.order-list-item')).toHaveCount(2)
  await expect(older).toContainText('Preparing')
  reach(placed[0], 60 + 56)
  await expect(older).toContainText('Delivered', { timeout: 45000 })
  await expect(tracker.locator('.celebration-delivered')).toContainText('Simulated order delivered!')
  await expect(newer).not.toContainText('Delivered')
})
