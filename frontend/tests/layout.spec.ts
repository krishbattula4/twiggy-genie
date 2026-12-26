import { expect, test, type Page } from '@playwright/test'
import { button, register, toolsRan } from './journey'

/** What the customer can see: page overflow, the frame around the chat, and the reading position. */
const view = (page: Page) => page.evaluate(() => {
  const root = document.documentElement
  const chat = document.querySelector('.conversation')!
  const bottom = (selector: string) => Math.round(document.querySelector(selector)?.getBoundingClientRect().bottom ?? 0)
  return {
    overflow: Math.max(root.scrollHeight, document.body.scrollHeight) - window.innerHeight,
    sideways: root.scrollWidth - window.innerWidth,
    header: Math.round(document.querySelector('.site-header')!.getBoundingClientRect().top),
    composer: bottom('.composer-dock') - window.innerHeight,
    chat: chat.clientHeight,
    top: Math.round(chat.scrollTop),
    below: Math.round(chat.scrollHeight - chat.scrollTop - chat.clientHeight),
  }
})

async function say(page: Page, text: string) {
  const input = page.getByLabel('Message Genie')
  await input.fill(text)
  await input.press('Enter')
  await expect(page.locator('.bubble-user').last()).toHaveText(text)
  await expect(page.locator('.chat-turn').last().locator('.tool-chip').first()).toBeVisible()
  await expect(input).toBeEnabled()
  const cart = text === 'show my cart'
  await toolsRan(page.locator('.chat-turn').last(), cart ? 'view_cart' : 'search_restaurants', cart ? 1 : 3)
}

async function framed(page: Page) {
  // Trying to scroll the page itself must do nothing.
  await page.evaluate(() => window.scrollTo(0, 9999))
  const now = await view(page)
  expect(now.overflow).toBeLessThanOrEqual(0)
  expect(now.sideways).toBeLessThanOrEqual(0)
  expect(now.header).toBe(0)
  expect(now.composer).toBeLessThanOrEqual(0)
  expect(now.chat).toBeGreaterThan(80)
}

test('long chats stay inside the window and keep the reading position', async ({ page }) => {
  test.setTimeout(90000)
  await page.setViewportSize({ width: 1280, height: 620 })
  await register(page, '3000')
  expect((await view(page)).top).toBe(0)
  const jump = page.getByRole('button', { name: /^Jump to latest/ })
  for (const text of ['kuch veg suggest karo', 'show my cart', 'kuch veg suggest karo', 'kuch veg suggest karo', 'show my cart']) {
    await say(page, text)
    await expect.poll(async () => (await view(page)).below).toBeLessThanOrEqual(2)
    await framed(page)
  }
  await expect(jump).toHaveCount(0)

  // Each reply keeps its own options. Only the newest can be chosen, and a cart question adds none.
  await expect(page.locator('.chat-turn').filter({ has: page.locator('.choices') })).toHaveCount(3)
  await expect(page.getByRole('group', { name: 'Recommended options' })).toHaveCount(1)
  await expect(page.locator('.chat-turn').nth(3).getByRole('button', { name: 'Choose option 1', exact: true })).toBeVisible()
  await expect(page.locator('.chat-turn').last().locator('.choices')).toHaveCount(0)
  await expect(page.locator('.chat-turn').first().getByRole('group', { name: 'Earlier options' }).getByRole('button')).toHaveCount(0)

  // A reply that arrives while reading earlier messages does not move them.
  await page.route('**/api/genie/turn', async route => { await new Promise(done => setTimeout(done, 1200)); await route.continue() })
  await page.getByLabel('Message Genie').fill('kuch veg suggest karo')
  await page.getByLabel('Message Genie').press('Enter')
  await page.locator('.conversation').hover()
  await page.mouse.wheel(0, -500)
  await expect(jump).toBeVisible()
  await page.waitForTimeout(400)
  const mark = page.locator('.chat-turn').nth(2)
  const before = (await mark.boundingBox())!.y
  await expect(jump).toContainText('New')
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
  await expect(page.locator('.chat-turn')).toHaveCount(6)
  expect(Math.abs((await mark.boundingBox())!.y - before)).toBeLessThanOrEqual(2)

  // Leaving and returning keeps the place. The button goes to the newest reply.
  const place = (await view(page)).top
  await button(page, 'Catalog').click()
  await button(page, 'Genie chat').click()
  await expect.poll(async () => Math.abs((await view(page)).top - place)).toBeLessThanOrEqual(2)
  await jump.click()
  await expect(jump).toHaveCount(0)
  expect((await view(page)).below).toBeLessThanOrEqual(2)
  await page.unroute('**/api/genie/turn')

  // Desktop panels, phones, and 200% and higher zoom of a laptop window.
  for (const panel of ['Toggle cart', 'Toggle MCP trace inspector']) {
    await button(page, panel).first().click()
    await expect(page.locator('.right-rail')).toBeVisible()
    await framed(page)
  }
  const parts = await page.locator('.rail-stack > *').evaluateAll(nodes => nodes.map(node => [getComputedStyle(node).overflowY, node.clientHeight] as const))
  expect(parts).toHaveLength(2)
  for (const [overflow, height] of parts) { expect(overflow).toBe('auto'); expect(height).toBeGreaterThan(120) }
  for (const theme of ['dark', 'light']) {
    await page.getByLabel('Theme').selectOption(theme)
    for (const [width, height] of [[1920, 1080], [1366, 768], [390, 844], [360, 640], [853, 413], [640, 330]]) {
      await page.setViewportSize({ width, height })
      await framed(page)
    }
  }
})

test('options stay in one row until every card is asked for', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 })
  await register(page, '3000')
  // The test menu is small, so the same real card is repeated to fill the row.
  await page.route('**/api/genie', async route => {
    const response = await route.fetch()
    const body = await response.json()
    if (body.cards?.length) body.cards = Array.from({ length: 5 }, (_, i) => ({ ...body.cards[0], dish: { ...body.cards[0].dish, id: `D${i}` } }))
    await route.fulfill({ response, json: body })
  })
  await say(page, 'kuch veg suggest karo')
  const row = page.getByRole('group', { name: 'Recommended options' })
  await expect(row.locator('.food-card')).toHaveCount(5)
  const tops = () => row.locator('.food-card').evaluateAll(nodes => new Set(nodes.map(node => Math.round((node as HTMLElement).offsetTop))).size)
  expect(await tops()).toBe(1)
  expect((await row.boundingBox())!.height).toBeLessThan(330)
  await row.focus()
  await page.keyboard.press('ArrowRight')
  await expect.poll(() => row.evaluate(node => node.scrollLeft)).toBeGreaterThan(0)
  await page.getByRole('button', { name: 'More options', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Previous options', exact: true })).toBeEnabled()
  const all = page.getByRole('button', { name: 'Show all', exact: true })
  await expect(all).toHaveAttribute('aria-expanded', 'false')
  await all.click()
  await expect.poll(tops).toBe(5)
  await expect(page.getByRole('button', { name: 'Choose option 5', exact: true })).toBeVisible()
  await framed(page)
  await page.getByRole('button', { name: 'Show less', exact: true }).click()
  expect(await tops()).toBe(1)
})
