import { randomUUID } from 'node:crypto'
import { mkdirSync } from 'node:fs'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'

// AI is never called here. These pages show what a customer sees for each server answer.
type Fields = Record<string, unknown>
const shots = path.resolve('..', '.cache', 'p13-e-screenshots')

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
  await expect(page.getByRole('alert')).toContainText('Account created')
  const signIn = async () => {
    await page.getByLabel('Email').fill(email)
    await page.getByLabel(/^Password/).fill(password)
    await page.getByRole('button', { name: 'Sign in', exact: true }).click()
    await expect(page.getByLabel('Message Genie')).toBeEnabled()
  }
  await signIn()
  return signIn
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
const strip = (page: Page) => page.getByRole('region', { name: 'AI assistance' })
const label = (page: Page) => page.locator('.mode-dot-label')

test('AI starts off, explains itself before the choice and is easy to turn off', async ({ page }) => {
  const actions = await withAi(page, { ...OFF })
  await page.setViewportSize({ width: 1366, height: 768 })
  await register(page)
  await expect(label(page)).toHaveText('Local')
  await expect(strip(page)).toContainText('sends ordinary words from some messages to Cloudflare, even most of a short one')
  await expect(strip(page).getByRole('link', { name: /AI use rules/ })).toBeVisible()
  const details = strip(page).getByRole('button', { name: /Details/ })
  await expect(details).toHaveAttribute('aria-expanded', 'false')
  await expect(strip(page).getByText('Not sent:')).toBeHidden()
  // The details open with the keyboard and need no consent.
  await details.focus()
  await page.keyboard.press('Enter')
  await expect(strip(page).getByText('Not sent:')).toBeVisible()
  await expect(strip(page)).toContainText('for up to 1 hour')
  await expect(strip(page).getByRole('link', { name: /How Cloudflare handles data/ })).toBeVisible()
  expect(actions).toEqual([])
  await strip(page).getByRole('button', { name: 'Hide details' }).click()
  await strip(page).getByRole('button', { name: 'Enable AI assistance' }).click()
  await expect(label(page)).toHaveText('AI ready')
  await expect(strip(page).getByRole('button', { name: 'Enable AI assistance' })).toHaveCount(0)
  await strip(page).getByRole('button', { name: 'About AI' }).click()
  await expect(strip(page)).toContainText('AI assistance is on.')
  await strip(page).getByRole('button', { name: 'Turn off AI' }).click()
  await expect(label(page)).toHaveText('Local')
  await expect(strip(page).getByRole('button', { name: 'Enable AI assistance' })).toBeEnabled()
  expect(actions).toEqual(['PUT', 'DELETE'])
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
  await expect(strip(page)).toContainText('Genie keeps answering in local mode')
  await expect(page.locator('#turn-local .bubble-mode')).toHaveText('Local reply')
  await expect(page.locator('#turn-used .bubble-mode')).toHaveText('AI-assisted reply')
  await expect(page.locator('#turn-unused .bubble-mode')).toHaveText('Local reply. AI didn’t help this time.')
  // A paused limit never blocks turning AI off.
  await strip(page).getByRole('button', { name: 'Turn off AI' }).click()
  await expect(strip(page).getByRole('button', { name: 'Enable AI assistance' })).toBeVisible()
  expect(actions).toEqual(['DELETE'])
})

test('a page with an older notice cannot turn AI on', async ({ page }) => {
  const actions = await withAi(page, { ...OFF, cloudflare_notice: 'workers-ai-v3' })
  await register(page)
  await expect(strip(page)).toContainText('This page is out of date')
  await expect(strip(page).getByRole('button')).toHaveCount(0)
  await expect(label(page)).toHaveText('Local')
  await page.getByLabel('Message Genie').fill('Cart dikhao')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(page.locator('.bubble-mode').last()).toHaveText('Local reply')
  expect(actions).toEqual([])
})

test('the earlier server still accepts this page', async ({ page }) => {
  const actions = await withAi(page, { ...OFF, cloudflare_notice: undefined })
  await register(page)
  await strip(page).getByRole('button', { name: 'Enable AI assistance' }).click()
  await expect(label(page)).toHaveText('AI ready')
  expect(actions).toEqual(['PUT'])
})

test('no AI service means no offer', async ({ page }) => {
  await register(page)
  await expect(label(page)).toHaveText('Local')
  await expect(strip(page)).toHaveCount(0)
})

test('renewal keeps the choice the server kept, and the end of the hour is announced', async ({ page }) => {
  const state: Fields = { ...ON() }
  const actions = await withAi(page, state)
  await register(page)
  await expect(label(page)).toHaveText('AI ready')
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
  await expect(label(page)).toHaveText('AI ready')
  // When the server says the consent is gone, the page follows without asking for it again.
  Object.assign(state, OFF)
  await renew(36)
  await expect(label(page)).toHaveText('Local')
  expect(actions).toEqual([])
})

test('consent that runs out turns AI off by itself', async ({ page }) => {
  const state: Fields = { ...ON(0.2) }
  const actions = await withAi(page, state)
  await register(page)
  await expect(label(page)).toHaveText('AI ready')
  Object.assign(state, OFF)
  await expect(strip(page)).toContainText('AI assistance has turned off.', { timeout: 20000 })
  await expect(label(page)).toHaveText('Local')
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

for (const size of [{ width: 1366, height: 768 }, { width: 390, height: 844 }, { width: 320, height: 640 }]) {
  test(`the AI strip stays small and clear of the chat at ${size.width}`, async ({ page }) => {
    mkdirSync(shots, { recursive: true })
    await withAi(page, { ...OFF })
    await page.setViewportSize(size)
    await register(page)
    for (const theme of ['light', 'dark']) {
      await page.evaluate(value => { document.documentElement.dataset.theme = value }, theme)
      await page.screenshot({ path: path.join(shots, `${size.width}-${theme}-off.png`), animations: 'disabled' })
    }
    const box = async (selector: string) => (await page.locator(selector).boundingBox())!
    const off = await box('.ai-strip')
    const chat = await box('.conversation')
    const composer = await box('.composer')
    expect(off.y + off.height).toBeLessThanOrEqual(chat.y + 1)
    expect(composer.y + composer.height).toBeLessThanOrEqual(size.height)
    expect(chat.height).toBeGreaterThan(off.height)
    // Inside the panel, with room on both sides.
    expect(off.x).toBeGreaterThanOrEqual(chat.x + 8)
    expect(off.x + off.width).toBeLessThanOrEqual(chat.x + chat.width - 8)
    console.log(`strip ${size.width}: off ${Math.round(off.height)} px, chat ${Math.round(chat.height)} px`)
    expect(await page.evaluate(() => document.documentElement.scrollWidth - document.documentElement.clientWidth)).toBe(0)
    await strip(page).getByRole('button', { name: /Details/ }).click()
    await page.screenshot({ path: path.join(shots, `${size.width}-details.png`), animations: 'disabled' })
    await expect(page.getByLabel('Message Genie')).toBeInViewport()
    await strip(page).getByRole('button', { name: 'Hide details' }).click()
    await strip(page).getByRole('button', { name: 'Enable AI assistance' }).click()
    await expect(label(page)).toHaveText('AI ready')
    const on = await box('.ai-strip')
    console.log(`strip ${size.width}: on ${Math.round(on.height)} px`)
    expect(on.height).toBeLessThan(40)
    await page.screenshot({ path: path.join(shots, `${size.width}-on.png`), animations: 'disabled' })
  })
}
