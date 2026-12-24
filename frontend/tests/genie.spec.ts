import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'

test('Cloudflare notice requires an explicit login-scoped opt-in and withdrawal', async ({ page }) => {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  const actions: string[] = []
  let consented = false
  await page.route('**/api/genie', async route => {
    const response = await route.fetch()
    await route.fulfill({
      response,
      json: { ...await response.json(), ai: consented, cloudflare_offer: true, cloudflare_consented: consented },
    })
  })
  await page.route('**/api/genie/cloudflare-consent', async route => {
    const request = route.request()
    expect(request.headers().authorization).toMatch(/^Bearer /)
    actions.push(request.method())
    if (request.method() === 'PUT') {
      expect(request.postDataJSON()).toEqual({ accepted: true, notice: 'workers-ai-v1' })
      consented = true
    } else {
      expect(request.method()).toBe('DELETE')
      consented = false
    }
    await route.fulfill({ json: { consented } })
  })
  await page.goto('/')
  const click = (name: string) => page.getByRole('button', { name, exact: true }).click()
  await click('Create account')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill(password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await click('Create account')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill(password)
  await click('Sign in')
  const region = page.getByRole('region', { name: 'Optional Cloudflare AI' })
  const enable = region.getByRole('button', { name: 'Allow Cloudflare AI for this login' })
  await expect(enable).toBeVisible()
  expect(actions).toEqual([])
  await enable.click()
  await expect(region.getByRole('button', { name: 'Withdraw Cloudflare consent' })).toBeEnabled()
  await region.getByRole('button', { name: 'Withdraw Cloudflare consent' }).click()
  await expect(enable).toBeEnabled()
  expect(actions).toEqual(['PUT', 'DELETE'])
})

test('Genie uses MCP for a regular account and waits twice above ₹2,000', async ({ page }) => {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  const click = (name: string) => page.getByRole('button', { name, exact: true }).click()
  async function credentials() {
    await page.getByLabel('Email').fill(email)
    await page.getByLabel(/^Password/).fill(password)
  }
  await click('Create account')
  await credentials()
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await click('Create account')
  await credentials()
  await click('Sign in')
  const chat = page.getByRole('region', { name: 'Genie chat' })
  const input = chat.getByLabel('Message Genie')
  async function send(message: string) {
    await input.fill(message)
    await click('Send')
    await expect(input).toBeEnabled()
  }
  await send('kuch veg suggest karo')
  await expect(chat.getByText(/search_restaurants · ok/)).toBeVisible()
  await click('Choose option 1')
  await expect(page.getByText('Total ₹100', { exact: true })).toBeVisible()
  await send('make it 21')
  await page.getByLabel('Destination label').fill('Demo pin')
  await page.getByLabel('Latitude').fill('0')
  await page.getByLabel('Longitude').fill('0')
  await click('Save destination')
  await expect(page.getByLabel('Destination label')).toHaveCount(0)
  await click('Review with Genie')
  await expect(chat.getByText(/Demo pin/)).toBeVisible()
  await expect(chat.getByText(/21 × Garden at ₹100/)).toBeVisible()
  await click('Confirm simulation · ₹2,100')
  await expect(chat.getByText('Review · approval 2 of 2')).toBeVisible()
  await expect(chat.getByText('Simulation · PLACED')).toHaveCount(0)
  await click('Refresh conversation')
  await click('Confirm again · ₹2,100')
  await expect(chat.getByText('Simulation · PLACED')).toBeVisible()
  await expect(page.getByText('Your cart is empty.')).toBeVisible()
  await click('Cancel order')
  await expect(chat.getByText('Simulation · CANCELLED')).toBeVisible()
})

/** Pixels between the chat's visible content and the edges of the space it should fill. */
const room = (page: Page) => page.evaluate(() => {
  const box = document.querySelector('.conversation')!.getBoundingClientRect()
  const style = getComputedStyle(document.querySelector('.conversation')!)
  const items = [...document.querySelector('.conversation-inner')!.children].map(node => node.getBoundingClientRect())
  return {
    above: items[0].top - box.top - parseFloat(style.paddingTop),
    below: box.bottom - parseFloat(style.paddingBottom) - items.at(-1)!.bottom,
    overflows: document.querySelector('.conversation')!.scrollHeight > document.querySelector('.conversation')!.clientHeight + 1,
  }
})

test('chat fills its space when empty, short and full, beside any panel', async ({ page }) => {
  const login = { email: randomUUID() + '@example.org', password: randomUUID() }
  await page.goto('/')
  const click = (name: string) => page.getByRole('button', { name, exact: true }).click()
  await click('Create account')
  await page.getByLabel('Email').fill(login.email)
  await page.getByLabel(/^Password/).fill(login.password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await click('Create account')
  await expect(page.getByRole('alert')).toContainText('Account created')
  await page.getByLabel('Email').fill(login.email)
  await page.getByLabel(/^Password/).fill(login.password)
  await click('Sign in')
  await expect(page.locator('.chat-welcome')).toBeVisible()
  const sizes = [{ width: 1366, height: 900 }, { width: 1920, height: 1080 }, { width: 390, height: 844 }]
  const eachLayout = async (check: () => Promise<void>) => {
    for (const size of sizes) {
      await page.setViewportSize(size)
      await check()
      if (size.width < 1000) continue
      for (const panel of ['Toggle cart', 'Toggle MCP trace inspector']) {
        await page.getByRole('button', { name: panel, exact: true }).first().click()
        await expect(page.locator('.right-rail')).toBeVisible()
        await check()
      }
      for (const panel of ['Toggle cart', 'Toggle MCP trace inspector']) await page.getByRole('button', { name: panel, exact: true }).first().click()
      await expect(page.locator('.right-rail')).toHaveCount(0)
    }
  }
  await eachLayout(async () => {
    const { above, below, overflows } = await room(page)
    if (!overflows) expect(Math.abs(above - below)).toBeLessThanOrEqual(2)
  })
  await page.getByLabel('Message Genie').fill('hello')
  await page.keyboard.press('Enter')
  await expect(page.getByRole('group', { name: 'Try asking' })).toBeVisible()
  await eachLayout(async () => {
    const { above, below, overflows } = await room(page)
    if (overflows) return
    expect(below).toBeLessThanOrEqual(2)
    // The introduction floats in the spare room, so no single gap dominates the page.
    expect(above).toBeLessThanOrEqual(page.viewportSize()!.height * 0.25)
  })
})
