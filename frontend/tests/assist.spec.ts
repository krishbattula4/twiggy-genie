import { randomUUID } from 'node:crypto'
import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'

// AI is never called here. These pages show what a customer sees for each server answer.
type Fields = Record<string, unknown>
const shots = path.resolve('..', '.cache', 'p14-1-screenshots')

type Login = { email: string; password: string }
async function signIn(page: Page, { email, password }: Login) {
  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill(password)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
}

/** The layout checks share one customer, so that they stay under the real sign-up limit. */
let shared: Login | undefined
async function enter(page: Page) {
  if (!shared) { shared = (await register(page)).login; return }
  await page.goto('/')
  await signIn(page, shared)
}

async function register(page: Page) {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill(password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
  const login = { email, password }
  return Object.assign(() => signIn(page, login), { login })
}

/** Real server state with the AI fields a production server would add. */
async function withAi(page: Page, state: Fields) {
  const actions: string[] = []
  await page.route('**/api/genie', async route => {
    if (route.request().method() !== 'GET') return route.continue()
    const response = await route.fetch()
    if (!response.ok()) return route.fulfill({ response })
    await route.fulfill({ response, json: { ...await response.json(), ...state } })
  })
  await page.route('**/api/genie/cloudflare-consent', async route => {
    const request = route.request()
    actions.push(request.method())
    const on = request.method() === 'PUT'
    // A server from before versioned notices names none. It accepts only the first version.
    if (on) expect(request.postDataJSON()).toEqual({ accepted: true, notice: state.cloudflare_notice ?? 'workers-ai-v1' })
    Object.assign(state, on ? ON() : OFF)
    await route.fulfill({ json: { consented: on } })
  })
  return actions
}

const OFF = { cloudflare_notice: 'workers-ai-v2', ai: false, ai_status: 'off', cloudflare_offer: true, cloudflare_consented: false, cloudflare_until: null }
const ON = (minutes = 60) => ({
  ai: true, ai_status: 'ready', cloudflare_offer: true, cloudflare_consented: true,
  cloudflare_until: new Date(Date.now() + minutes * 60_000).toISOString(),
})
const status = (page: Page) => page.getByRole('button', { name: /AI settings and privacy/ })
const label = (page: Page) => status(page).locator('span').first()
const sheet = (page: Page) => page.getByRole('dialog', { name: 'AI assistance' })
const enable = (page: Page) => sheet(page).getByRole('button', { name: 'Enable AI assistance' })

test('AI starts off, explains itself before the choice and is easy to turn off', async ({ page }) => {
  const actions = await withAi(page, { ...OFF })
  await page.setViewportSize({ width: 1366, height: 768 })
  await register(page)
  await expect(label(page)).toHaveText('Local · AI off')
  // The offer is one control in the header. Nothing opens or turns on by itself.
  await expect(sheet(page)).toHaveCount(0)
  await status(page).focus()
  await page.keyboard.press('Enter')
  await expect(sheet(page).getByRole('heading', { name: 'AI assistance' })).toBeFocused()
  await expect(sheet(page)).toContainText('sends ordinary words from some messages to Cloudflare, even most of a short one')
  await expect(sheet(page).getByText('Not sent:')).toBeVisible()
  await expect(sheet(page)).toContainText('for up to 1 hour')
  await expect(sheet(page)).toContainText('By enabling, you accept')
  await expect(sheet(page).getByRole('link', { name: /AI use rules/ })).toBeVisible()
  await expect(sheet(page).getByRole('link', { name: /How Cloudflare handles data/ })).toBeVisible()
  // A second Enter, Escape, a click outside, the cross and "Not now" all leave AI off.
  await page.keyboard.press('Enter')
  await page.keyboard.press('Escape')
  await expect(sheet(page)).toHaveCount(0)
  await expect(status(page)).toBeFocused()
  await status(page).click()
  await page.mouse.click(5, 5)
  await expect(sheet(page)).toHaveCount(0)
  await status(page).click()
  await sheet(page).getByRole('button', { name: 'Close AI assistance' }).click()
  await status(page).click()
  await sheet(page).getByRole('button', { name: 'Not now' }).click()
  await expect(label(page)).toHaveText('Local · AI off')
  expect(actions).toEqual([])
  await status(page).click()
  await enable(page).click()
  await expect(sheet(page)).toHaveCount(0)
  await expect(label(page)).toHaveText('AI on')
  await expect(status(page)).toBeFocused()
  // The same full terms stay available afterwards, with the way out.
  await status(page).click()
  await expect(sheet(page)).toContainText('AI assistance is on.')
  await expect(sheet(page).getByText('Not sent:')).toBeVisible()
  await expect(sheet(page).getByRole('link')).toHaveCount(2)
  await expect(enable(page)).toHaveCount(0)
  await sheet(page).getByRole('button', { name: 'Turn off AI' }).click()
  await expect(label(page)).toHaveText('Local · AI off')
  expect(actions).toEqual(['PUT', 'DELETE'])
})

test('a choice the server did not confirm never looks like AI is on', async ({ page }) => {
  await withAi(page, { ...OFF })
  await page.route('**/api/genie/cloudflare-consent', route => route.fulfill({ status: 503, json: {} }))
  await register(page)
  await status(page).click()
  await enable(page).click()
  await expect(sheet(page).getByRole('alert')).toContainText('Couldn’t confirm the change')
  await page.keyboard.press('Escape')
  await expect(label(page)).toHaveText('Local · AI off')
})

test('availability, a paused limit and each reply are labelled for what they are', async ({ page }) => {
  const state: Fields = {
    ...ON(), ai_status: 'limited',
    history: [
      { request_id: 'local', user_text: 'Cart dikhao', replies: ['', 'Cart is empty.'], intent: 'view', tools: [], attempts: [] },
      { request_id: 'used', user_text: 'surprise me', replies: ['', 'Here are ideas.'], intent: 'search', tools: [], attempts: [{ outcome: 'ok', used: true }] },
      { request_id: 'unused', user_text: 'whatever', replies: ['', 'What would you like?'], intent: 'ask', tools: [], attempts: [{ outcome: 'timeout', used: false }] },
    ],
  }
  const actions = await withAi(page, state)
  await register(page)
  await expect(label(page)).toHaveText('AI paused')
  await expect(page.locator('#turn-local .bubble-mode')).toHaveText('Local reply')
  await expect(page.locator('#turn-used .bubble-mode')).toHaveText('AI-assisted reply')
  await expect(page.locator('#turn-unused .bubble-mode')).toHaveText('Local reply. AI didn’t help this time.')
  // A paused limit never blocks turning AI off.
  await status(page).click()
  await expect(sheet(page)).toContainText('Genie keeps answering in local mode')
  await sheet(page).getByRole('button', { name: 'Turn off AI' }).click()
  await expect(label(page)).toHaveText('Local · AI off')
  expect(actions).toEqual(['DELETE'])
})

test('a page with an older notice cannot turn AI on', async ({ page }) => {
  const actions = await withAi(page, { ...OFF, cloudflare_notice: 'workers-ai-v3' })
  await register(page)
  await status(page).click()
  await expect(sheet(page)).toContainText('This page is out of date')
  await expect(enable(page)).toHaveCount(0)
  await page.keyboard.press('Escape')
  await expect(label(page)).toHaveText('Local · AI off')
  await page.getByLabel('Message Genie').fill('Cart dikhao')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('.bubble-mode > span').last()).toHaveText('Local reply')
  expect(actions).toEqual([])
})

test('the earlier server still accepts this page', async ({ page }) => {
  const actions = await withAi(page, { ...OFF, cloudflare_notice: undefined })
  await register(page)
  await status(page).click()
  await enable(page).click()
  await expect(label(page)).toHaveText('AI on')
  expect(actions).toEqual(['PUT'])
})

test('no AI service means no offer, and the status says so', async ({ page }) => {
  await register(page)
  await expect(label(page)).toHaveText('Local · AI unavailable')
  await status(page).click()
  await expect(sheet(page)).toContainText('AI assistance isn’t available right now')
  await expect(enable(page)).toHaveCount(0)
})

test('renewal keeps the choice the server kept, and the end of the hour is announced', async ({ page }) => {
  const state: Fields = { ...ON() }
  const actions = await withAi(page, state)
  await register(page)
  await expect(label(page)).toHaveText('AI on')
  const start = Date.now()
  const renew = async (minutes: number) => {
    await page.clock.setFixedTime(start + minutes * 60_000)
    const renewed = page.waitForResponse(r => r.url().endsWith('/api/auth/renew') && r.ok())
    const reread = page.waitForResponse(r => r.url().endsWith('/api/genie') && r.ok())
    await page.getByRole('button', { name: 'Refresh conversation' }).click()
    await renewed
    await reread
  }
  await renew(18)
  await expect(label(page)).toHaveText('AI on')
  // When the server says the consent is gone, the page follows without asking for it again.
  Object.assign(state, OFF)
  await renew(36)
  await expect(label(page)).toHaveText('Local · AI off')
  expect(actions).toEqual([])
})

test('consent that runs out turns AI off by itself', async ({ page }) => {
  const state: Fields = { ...ON(0.2) }
  const actions = await withAi(page, state)
  await register(page)
  await expect(label(page)).toHaveText('AI on')
  Object.assign(state, OFF)
  await expect(label(page)).toHaveText('Local · AI turned off', { timeout: 20000 })
  await expect(page.getByRole('status').filter({ hasText: 'AI assistance has turned off.' })).toHaveCount(1)
  await status(page).click()
  await expect(sheet(page)).toContainText('AI assistance has turned off.')
  expect(actions).toEqual([])
})

test('typed words stay on this page only, and private ones never stay', async ({ page }) => {
  const signIn = await register(page)
  const send = async (text: string) => {
    await page.getByLabel('Message Genie').fill(text)
    await page.getByRole('button', { name: 'Send', exact: true }).click()
    await expect(page.getByLabel('Message Genie')).toBeEnabled()
    await expect(page.getByRole('button', { name: 'Send', exact: true })).toBeVisible()
  }
  const bubble = page.locator('.bubble-user').last()
  // A word the server doesn't know may be anything, so it isn't saved. It's still on this page.
  const unsaved = 'show veg food like zorblatt'
  await send(unsaved)
  await expect(bubble).toHaveText(unsaved)
  await expect(page.locator('.bubble-note').last()).toHaveText('Shown on this page only. Not saved.')
  const stored = page.waitForResponse(r => r.url().endsWith('/api/genie') && r.request().method() === 'GET')
  await page.getByRole('button', { name: 'Refresh conversation' }).click()
  const body = await (await stored).text()
  expect(body).toContain('"withheld":"unsaved"')
  expect(body).not.toContain('zorblatt')
  await expect(bubble).toHaveText(unsaved)
  await send('my email is private@example.org')
  await expect(bubble).toHaveText('Message omitted for privacy')
  await expect(page.getByText('private@example.org')).toHaveCount(0)
  expect(await page.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)])).toEqual(['theme'])
  await page.reload()
  await signIn()
  await expect(page.locator('.bubble-user').first()).toHaveText('Message not saved')
  await expect(page.getByText('zorblatt')).toHaveCount(0)
})

// Phones at four widths, a phone with its keyboard open, one on its side, and two desktops.
const sizes = [
  [320, 640], [360, 740], [390, 844], [430, 932], [320, 330], [390, 430], [740, 360], [1024, 768], [1366, 768],
].map(([width, height]) => ({ width, height }))
for (const size of sizes) {
  test(`the AI status fits the header and its terms fit the screen at ${size.width}x${size.height}`, async ({ page }) => {
    mkdirSync(shots, { recursive: true })
    const state: Fields = { ...OFF }
    await withAi(page, state)
    await page.setViewportSize({ width: size.width, height: Math.max(size.height, 640) })
    await enter(page)
    await page.getByLabel('Message Genie').focus()
    await page.setViewportSize(size) // A keyboard opens after the page is drawn.
    const box = async (selector: string) => (await page.locator(selector).boundingBox())!
    const name = `${size.width}x${size.height}`
    const shot = (tag: string) => page.screenshot({ path: path.join(shots, `${name}-${tag}.png`), animations: 'disabled' })
    const layout = async () => {
      const header = await box('.genie-header')
      const pill = await box('.ai-status')
      const chat = await box('.conversation')
      const composer = await box('.composer')
      expect(pill.x).toBeGreaterThanOrEqual(header.x)
      expect(pill.x + pill.width).toBeLessThanOrEqual(header.x + header.width)
      expect(pill.y + pill.height).toBeLessThanOrEqual(header.y + header.height + 1)
      expect(pill.height).toBeGreaterThanOrEqual(24)
      // Nothing stands between the header and the chat.
      expect(Math.abs(chat.y - header.y - header.height)).toBeLessThanOrEqual(1)
      expect(composer.y + composer.height).toBeLessThanOrEqual(size.height)
      // The status overlaps no other control in the header.
      for (const other of await page.locator('.genie-header button:not(.ai-status)').all()) {
        const b = await other.boundingBox()
        if (b) expect(b.x >= pill.x + pill.width || b.x + b.width <= pill.x || b.y >= pill.y + pill.height || b.y + b.height <= pill.y).toBe(true)
      }
      expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0)
      return { header, chat }
    }
    // Every state, as other tests set them. The longest label must fit too.
    for (const [tag, next] of Object.entries({ unavailable: { ...OFF, ai_status: 'unavailable', cloudflare_offer: false }, limited: { ...ON(), ai_status: 'limited' }, ready: ON(), off: OFF })) {
      Object.assign(state, next)
      const read = page.waitForResponse(r => r.url().endsWith('/api/genie') && r.ok())
      await page.getByRole('button', { name: 'Refresh conversation' }).click()
      await read
      await expect(status(page)).toHaveClass(new RegExp(`is-${tag}`))
      const { header, chat } = await layout()
      if (tag === 'off') console.log(`${name}: header ${Math.round(header.height)} px, chat ${Math.round(chat.height)} px`)
      await shot(tag)
    }
    await status(page).click()
    await page.locator('.ai-sheet').evaluate(node => Promise.all(node.getAnimations().map(a => a.finished)))
    const terms = await box('.ai-sheet')
    expect(terms.x).toBeGreaterThanOrEqual(0)
    expect(terms.y).toBeGreaterThanOrEqual(0)
    expect(terms.x + terms.width).toBeLessThanOrEqual(size.width)
    expect(terms.y + terms.height).toBeLessThanOrEqual(size.height + 1)
    if (size.width < 640) expect(Math.round(terms.y + terms.height)).toBe(size.height)
    // The choice and its rules never scroll away, and every word of the terms can be reached.
    await expect(enable(page)).toBeInViewport({ ratio: 1 })
    await expect(sheet(page).getByRole('link', { name: /AI use rules/ })).toBeInViewport({ ratio: 1 })
    const scroller = sheet(page).getByRole('region', { name: 'What AI assistance does' })
    expect((await scroller.boundingBox())!.height).toBeGreaterThan(60)
    await shot('terms')
    await scroller.focus()
    await page.keyboard.press('End')
    await expect(sheet(page).getByRole('link', { name: /How Cloudflare handles data/ })).toBeInViewport({ ratio: 1 })
    // The page behind can't be reached with the keyboard.
    for (let i = 0; i < 8; i++) {
      await page.keyboard.press('Tab')
      expect(await page.evaluate(() => document.activeElement === document.body || !!document.activeElement?.closest('.ai-sheet'))).toBe(true)
    }
    await page.evaluate(() => { document.documentElement.dataset.theme = 'dark' })
    await shot('terms-dark')
    await page.keyboard.press('Escape')
    await expect(status(page)).toBeFocused()
    await shot('dark')
  })
}

test('opening the terms keeps a draft and the place in a long chat', async ({ page }) => {
  const history = Array.from({ length: 14 }, (_, n) => ({
    request_id: `turn-${n}`, user_text: 'Cart dikhao', replies: ['', 'Cart is empty. '.repeat(8)], intent: 'view', tools: [], attempts: [],
  }))
  await withAi(page, { ...OFF, history })
  await page.setViewportSize({ width: 390, height: 844 })
  await register(page)
  const chat = page.locator('.conversation')
  await page.getByLabel('Message Genie').fill('show veg food')
  await chat.hover()
  await page.mouse.wheel(0, -900)
  await expect(page.getByRole('button', { name: /Jump to latest/ })).toBeVisible()
  const before = await chat.evaluate(node => node.scrollTop)
  expect(before).toBeGreaterThan(0)
  await status(page).click()
  await enable(page).click()
  await expect(label(page)).toHaveText('AI on')
  expect(Math.abs(await chat.evaluate(node => node.scrollTop) - before)).toBeLessThan(3)
  await expect(page.getByLabel('Message Genie')).toHaveValue('show veg food')
})
