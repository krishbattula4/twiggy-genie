import { expect, test, type Page } from '@playwright/test'
import { button, DESKTOP, MOBILE, register } from './journey'

const panel = (page: Page) => page.getByRole('region', { name: 'Group ordering' })
const isCreate = (method: string, url: string) => method === 'POST' && new URL(url).pathname === '/api/groups'

/** Opened on a wide screen, then used on the given one. */
async function openGroups(page: Page, size = MOBILE) {
  await page.setViewportSize(DESKTOP)
  await register(page, '3000')
  await button(page, 'Group order').click()
  await expect(button(page, 'Create group')).toBeEnabled()
  await page.setViewportSize(size)
}

async function groupsOf(page: Page) {
  await button(panel(page), 'All groups').click()
  return panel(page).locator('.group-pick')
}

test.use({ actionTimeout: 10000 })

for (const [device, size] of [['desktop', DESKTOP], ['phone', MOBILE]] as const) {
  test(`one click creates one group although the server was asleep (${device})`, async ({ page }) => {
    await openGroups(page, size)
    // The first request dies on its way, as it does while a free server starts.
    const keys: string[] = []
    let checks = 0
    await page.route('**/api/ready', async route => {
      checks++
      if (checks === 1) return route.fulfill({ status: 503, json: { error: 'unavailable' } })
      return route.continue()
    })
    await page.route('**/api/groups', async route => {
      if (!isCreate(route.request().method(), route.request().url())) return route.continue()
      keys.push(route.request().postDataJSON().key)
      return keys.length === 1 ? route.abort('timedout') : route.continue()
    })
    await button(page, 'Create group').click()
    await expect(button(page, 'Creating your group…')).toBeDisabled()
    await expect(panel(page).getByRole('status').filter({ hasText: 'Waking the server' })).toBeVisible()
    await expect(panel(page).getByLabel('Invitation link')).toHaveValue(/#group=/, { timeout: 20000 })
    await expect(panel(page).getByRole('alert')).toHaveCount(0)
    expect(keys).toHaveLength(2)
    expect(new Set(keys).size).toBe(1)
    await expect(await groupsOf(page)).toHaveCount(1)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width)
  })
}

test('a group whose reply was lost is found again, not created twice', async ({ page }) => {
  await openGroups(page)
  let made = 0
  await page.route('**/api/groups', async route => {
    if (!isCreate(route.request().method(), route.request().url())) return route.continue()
    const reply = await route.fetch()  // The server did create it.
    made++
    return made === 1 ? route.abort('connectionreset') : route.fulfill({ response: reply })
  })
  await button(page, 'Create group').dblclick()
  await expect(panel(page).getByLabel('Invitation link')).toHaveValue(/#group=/, { timeout: 20000 })
  expect(made).toBe(2)
  await expect(await groupsOf(page)).toHaveCount(1)
})

test('a lost invitation reply still ends with a working link', async ({ page }) => {
  await openGroups(page)
  let invites = 0
  await page.route(/\/api\/groups\/[a-f0-9-]{36}$/, async route => {
    if (route.request().method() !== 'POST' || route.request().postDataJSON().operation !== 'invite') return route.continue()
    const reply = await route.fetch()
    invites++
    return invites === 1 ? route.abort('connectionreset') : route.fulfill({ response: reply })
  })
  await button(page, 'Create group').click()
  await expect(panel(page).getByLabel('Invitation link')).toHaveValue(/#group=[a-f0-9-]{36}:[\w-]{43}$/, { timeout: 20000 })
  await expect(await groupsOf(page)).toHaveCount(1)
})

test('a new click after a complete failure continues the same attempt', async ({ page }) => {
  test.setTimeout(90000)
  await openGroups(page)
  const keys: string[] = []
  let down = true
  await page.route('**/api/groups', async route => {
    if (!isCreate(route.request().method(), route.request().url())) return route.continue()
    keys.push(route.request().postDataJSON().key)
    if (!down) return route.continue()
    await route.fetch()  // Created, but no reply ever arrives.
    return route.abort('connectionreset')
  })
  await button(page, 'Create group').click()
  await expect(panel(page).getByRole('alert')).toContainText('Nothing is lost or added twice', { timeout: 30000 })
  down = false
  await button(page, 'Create group').click()
  await expect(panel(page).getByLabel('Invitation link')).toHaveValue(/#group=/, { timeout: 20000 })
  expect(new Set(keys).size).toBe(1)
  await expect(await groupsOf(page)).toHaveCount(1)
})

test('group creation works on a slow phone connection', async ({ page }) => {
  await openGroups(page)
  const client = await page.context().newCDPSession(page)
  await client.send('Network.enable')
  await client.send('Network.emulateNetworkConditions', { offline: false, latency: 1200, downloadThroughput: 50000, uploadThroughput: 25000 })
  await button(page, 'Create group').click()
  await expect(button(page, 'Creating your group…')).toBeVisible()
  await expect(panel(page).getByLabel('Invitation link')).toHaveValue(/#group=/, { timeout: 30000 })
  await expect(await groupsOf(page)).toHaveCount(1)
})

test('after a quiet spell every request waits for the server first and says so', async ({ page }) => {
  await page.clock.install()
  await page.setViewportSize(MOBILE)
  await register(page, '3000')
  const order: string[] = []
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    if (/ready|genie\/turn/.test(path)) order.push(path)
    if (path.endsWith('/ready')) await new Promise(resolve => setTimeout(resolve, 2500))
    return route.continue()
  })
  await page.clock.fastForward('11:00')
  await page.getByLabel('Message Genie').fill('hello')
  await page.getByLabel('Message Genie').press('Enter')
  await page.clock.runFor(1500)
  await expect(page.getByText('Waking the server after a quiet spell.', { exact: false })).toBeVisible()
  await expect(page.locator('.bubble-genie, .bubble-assistant').last()).toBeVisible({ timeout: 20000 })
  await expect(page.getByText('Waking the server after a quiet spell.', { exact: false })).toHaveCount(0)
  expect(order[0]).toMatch(/ready$/)
  expect(order.filter(path => path.endsWith('/turn'))).toHaveLength(1)
})
