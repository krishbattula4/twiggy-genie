import { mkdirSync } from 'node:fs'
import { randomUUID } from 'node:crypto'
import path from 'node:path'
import { expect, test } from '@playwright/test'
import { savePlace, toolsRan } from './journey'

const shotDir = path.resolve('..', '.cache', 'p7-screenshots')

async function signUpAndSignIn(page: import('@playwright/test').Page, budget?: string) {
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
  if (budget) await page.getByLabel('Default budget').fill(budget)
  await click('Create account')
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
}

test('P7 desktop: chat-first collapsed workspace, independent cart/trace panels, clean dedicated views and screenshots', async ({ page }) => {
  mkdirSync(shotDir, { recursive: true })
  await page.setViewportSize({ width: 1366, height: 900 })

  // Signed-out welcome view
  await page.goto('/')
  await page.getByLabel('Theme').selectOption('light')
  await expect(page.getByRole('heading', { name: 'Meet Genie' })).toBeVisible()
  await expect(page.getByText('You crave. Genie takes care.').first()).toBeVisible()
  await page.waitForTimeout(150)
  await page.screenshot({ path: path.join(shotDir, 'welcome-light.png'), fullPage: false })

  await signUpAndSignIn(page, '450')

  const chat = page.getByRole('region', { name: 'Genie chat' })
  await expect(chat).toBeVisible()
  await expect(page.getByLabel('Voice language')).toBeVisible()
  await expect(chat.getByText('You crave. Genie takes care.')).toBeVisible()

  // Initial state: spacious chat-first with BOTH Cart and MCP trace collapsed
  const traceToggle = page.getByRole('button', { name: 'Toggle MCP trace inspector' })
  const cartToggle = page.getByRole('button', { name: 'Toggle cart' })
  await expect(traceToggle).toHaveAttribute('aria-expanded', 'false')
  await expect(cartToggle).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByRole('complementary')).toHaveCount(0)
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(1366)

  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(150)
  await page.screenshot({ path: path.join(shotDir, 'desktop-chat-welcome.png'), fullPage: false })

  // Send a query: MCP trace stays collapsed, showing real execution summary pill
  await chat.getByLabel('Message Genie').fill('kuch veg suggest karo')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByRole('button', { name: 'Choose option 1', exact: true })).toBeVisible()
  await expect(chat.getByLabel('Message Genie')).toBeEnabled()
  const calls = await toolsRan(chat.locator('.chat-turn').last(), 'search_restaurants')
  await expect(traceToggle).toContainText(new RegExp(`${calls} steps? · \\d+ ms`))
  await expect(traceToggle).toHaveAttribute('aria-expanded', 'false')

  // Capture spacious chat with collapsed side panels & real execution summary pill
  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(180)
  await page.screenshot({ path: path.join(shotDir, 'desktop-chat-collapsed-light.png'), fullPage: false })

  // Choosing option 1 adds to cart and auto-reveals Cart while MCP trace stays collapsed
  await page.getByRole('button', { name: 'Choose option 1', exact: true }).click()
  await expect(page.getByText('Total ₹100', { exact: true })).toBeVisible()
  await expect(page.getByText('₹350 left')).toBeVisible()
  await expect(cartToggle).toContainText(/Cart · 1 · ₹100/)
  await expect(traceToggle).toHaveAttribute('aria-expanded', 'false')

  await savePlace(page, page.locator('.cart-panel'), 'P7 Demo Pin', [0, 0])

  // Independently open MCP trace panel and expand a real row
  await traceToggle.click()
  await expect(traceToggle).toHaveAttribute('aria-expanded', 'true')
  const traceList = page.getByRole('list', { name: 'MCP tool execution trace' })
  await expect(traceList).toBeVisible()
  await traceList.getByRole('button').first().click()
  await expect(traceList.getByText('MCP tool').first()).toBeVisible()

  // Capture desktop light & dark with both panels open on demand
  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(180)
  await page.screenshot({ path: path.join(shotDir, 'desktop-light.png'), fullPage: false })

  await page.getByLabel('Theme').selectOption('dark')
  await page.waitForTimeout(180)
  await page.screenshot({ path: path.join(shotDir, 'desktop-dark.png'), fullPage: false })

  // Independently collapse Cart while MCP trace stays open
  await page.getByRole('button', { name: 'Collapse cart' }).click()
  await expect(cartToggle).toHaveAttribute('aria-expanded', 'false')
  await expect(traceToggle).toHaveAttribute('aria-expanded', 'true')
  await expect(cartToggle).toContainText(/Cart · 1 · ₹100/)

  // Collapse MCP trace as well
  await page.getByRole('button', { name: 'Collapse MCP trace' }).click()
  await expect(traceToggle).toHaveAttribute('aria-expanded', 'false')
  await expect(page.getByRole('complementary')).toHaveCount(0)

  // Dedicated Catalog view: NO MCP trace panel, clean full grid
  await page.getByRole('button', { name: 'Catalog', exact: true }).click()
  const catalog = page.getByRole('region', { name: 'Catalog' })
  await expect(catalog).toBeVisible()
  await expect(catalog.getByText('Photo unavailable').first()).toBeVisible()
  await expect(page.getByRole('complementary')).toHaveCount(0)
  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(180)
  await page.screenshot({ path: path.join(shotDir, 'desktop-catalog-light.png'), fullPage: false })

  // Return to Genie chat and place a simulated order
  await page.getByRole('button', { name: 'Genie chat', exact: true }).click()
  await page.getByRole('button', { name: 'Review with Genie', exact: true }).click()
  await expect(chat.locator('.review-card').getByText('P7 Demo Pin')).toBeVisible()
  // A saved-destination mutation invalidates the visible approval even at the same cart version.
  await page.getByRole('button', { name: 'Account & profile', exact: true }).click()
  const places = page.getByRole('region', { name: 'Delivery address' })
  await places.locator('.place-pill').click()
  const sheet = page.getByRole('dialog', { name: 'Where should we deliver?' })
  await sheet.getByRole('button', { name: 'Remove P7 Demo Pin' }).click()
  await expect(sheet.getByText('P7 Demo Pin')).toHaveCount(0)
  await sheet.getByRole('button', { name: 'Close delivery address' }).click()
  // There is always somewhere to deliver to.
  await expect(places.locator('.place-pill')).toHaveText('Simulated address · Pune')
  await page.getByRole('button', { name: 'Genie chat', exact: true }).click()
  await expect(page.getByRole('button', { name: 'Place simulated order · ₹100', exact: true })).toHaveCount(0)
  await cartToggle.click()
  await savePlace(page, page.locator('.cart-panel'), 'P7 Replacement Pin', [0, 0])
  await page.getByRole('button', { name: 'Review with Genie', exact: true }).click()
  await expect(chat.locator('.review-card').getByText('P7 Replacement Pin')).toBeVisible()
  await page.getByRole('button', { name: 'Place simulated order · ₹100', exact: true }).click()
  await expect(chat.getByText('Placed (simulated)')).toBeVisible()

  // Dedicated Orders view: NO side panels
  await page.getByRole('button', { name: /Orders/ }).click()
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await expect(tracker).toBeVisible()
  await expect(tracker.getByText(/^(Live|Complete)$/)).toBeVisible()
  await expect(page.getByRole('complementary')).toHaveCount(0)
  await page.waitForTimeout(180)
  await page.screenshot({ path: path.join(shotDir, 'desktop-orders-light.png'), fullPage: false })

  await tracker.getByRole('button', { name: 'Cancel simulated order' }).click()
  await expect(tracker.getByText('Cancelled').first()).toBeVisible()

  // Dedicated Memory view: NO side panels
  await page.getByRole('button', { name: 'Memory', exact: true }).click()
  const memory = page.getByRole('region', { name: 'Preference memory' })
  await expect(memory).toBeVisible()
  await expect(page.getByRole('complementary')).toHaveCount(0)
  await memory.getByRole('button', { name: 'Enable suggestions' }).click()
  expect(await page.evaluate(() => Object.keys(localStorage).sort())).toEqual(['theme'])
  await expect(memory.getByText(/No past orders yet/)).toBeVisible()
  await page.waitForTimeout(150)
  await page.screenshot({ path: path.join(shotDir, 'desktop-memory-light.png'), fullPage: false })
  await memory.getByRole('button', { name: 'Clear' }).click()
  await expect(memory.getByText(/No past orders yet/)).toBeVisible()
  await memory.getByRole('button', { name: 'Disable' }).click()
  await expect(memory.getByText(/Memory suggestions are off/)).toBeVisible()

  // Dedicated Account view: NO side panels
  await page.getByRole('button', { name: 'Account & profile', exact: true }).click()
  await expect(page.getByRole('region', { name: 'Account and preferences' })).toBeVisible()
  await expect(page.getByRole('complementary')).toHaveCount(0)
  await page.waitForTimeout(150)
  await page.screenshot({ path: path.join(shotDir, 'desktop-account-light.png'), fullPage: false })

  expect(await page.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)].sort()))
    .toEqual(['theme'])
})

test('P7 mobile: single bottom nav, pinned composer, independent drawers and no overlap/overflow', async ({ page }) => {
  mkdirSync(shotDir, { recursive: true })
  await page.setViewportSize({ width: 390, height: 844 })
  await signUpAndSignIn(page, '450')

  const chat = page.getByRole('region', { name: 'Genie chat' })
  await expect(chat.getByLabel('Message Genie')).toBeVisible()
  await expect(chat.getByText('You crave. Genie takes care.')).toBeVisible()
  await expect(page.getByRole('navigation', { name: 'Primary navigation' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Menu', exact: true })).toHaveCount(0)

  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(150)
  await page.screenshot({ path: path.join(shotDir, 'mobile-chat-welcome.png'), fullPage: false })

  await chat.getByLabel('Message Genie').fill('kuch veg suggest karo')
  await page.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(chat.getByRole('button', { name: 'Choose option 1', exact: true })).toBeVisible()
  await expect(chat.getByLabel('Message Genie')).toBeEnabled()
  await toolsRan(chat.locator('.chat-turn').last(), 'search_restaurants')
  await page.getByRole('button', { name: 'Choose option 1', exact: true }).click()
  const cartToggle = page.getByRole('button', { name: 'Toggle cart' })
  const traceToggle = page.getByRole('button', { name: 'Toggle MCP trace inspector' })
  await expect(cartToggle).toContainText(/Cart · 1 · ₹100/)

  // Verify no horizontal overflow at 390px and 360px
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390)
  await page.setViewportSize({ width: 360, height: 740 })
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(360)
  await page.setViewportSize({ width: 390, height: 844 })

  // Verify composer sits cleanly above bottom nav with zero overlap
  const composerBox = await page.locator('.composer-dock').boundingBox()
  const bottomNavBox = await page.locator('.mobile-bottom-nav').boundingBox()
  expect(composerBox && bottomNavBox && composerBox.y + composerBox.height <= bottomNavBox.y + 1).toBeTruthy()

  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(200)
  await page.screenshot({ path: path.join(shotDir, 'mobile-light.png'), fullPage: false })

  await page.getByLabel('Theme').selectOption('dark')
  await page.waitForTimeout(200)
  await page.screenshot({ path: path.join(shotDir, 'mobile-dark.png'), fullPage: false })

  // Verify single mobile bottom nav switches cleanly to Catalog
  const bottomNav = page.getByRole('navigation', { name: 'Primary navigation' })
  await bottomNav.getByRole('button', { name: 'Catalog' }).click()
  await expect(page.getByRole('region', { name: 'Catalog' })).toBeVisible()
  await page.getByLabel('Theme').selectOption('light')
  await page.waitForTimeout(180)
  await page.screenshot({ path: path.join(shotDir, 'mobile-catalog-light.png'), fullPage: false })
  await bottomNav.getByRole('button', { name: 'Genie' }).click()
  await expect(chat).toBeVisible()

  // Independent Cart drawer focus trap / Escape / focus return
  await cartToggle.click()
  await expect(page.getByRole('dialog', { name: 'Cart' })).toBeVisible()
  const cartDialog = page.getByRole('dialog', { name: 'Cart' })
  const closeCart = cartDialog.getByRole('button', { name: 'Close Cart', exact: true })
  await expect(closeCart).toBeFocused()
  await page.keyboard.press('Shift+Tab')
  await expect(cartDialog.getByRole('button', { name: 'Clear cart', exact: true })).toBeFocused()
  await page.keyboard.press('Tab')
  await expect(closeCart).toBeFocused()
  // The address sheet opens over the cart and hands focus back to it.
  const pill = cartDialog.locator('.place-pill')
  await pill.click()
  await expect(page.getByRole('heading', { name: 'Where should we deliver?' })).toBeFocused()
  await page.keyboard.press('Escape')
  await expect(pill).toBeFocused()
  await expect(cartDialog).toBeVisible()
  await page.waitForTimeout(240)
  await page.screenshot({ path: path.join(shotDir, 'mobile-cart-drawer.png'), fullPage: false })
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(cartToggle).toBeFocused()

  // Independent MCP trace drawer focus trap / Escape / focus return
  await traceToggle.click()
  await expect(page.getByRole('dialog', { name: 'MCP trace' })).toBeVisible()
  await page.waitForTimeout(240)
  await page.screenshot({ path: path.join(shotDir, 'mobile-trace-drawer.png'), fullPage: false })
  await page.keyboard.press('Escape')
  await expect(page.getByRole('dialog')).toHaveCount(0)
  await expect(traceToggle).toBeFocused()
})

test('voice requires disclosure consent, stays a draft and aborts on navigation; legacy memory is not consent', async ({ page }) => {
  await page.addInitScript(() => {
    localStorage.setItem('memory-opt-in', JSON.stringify({ enabled: true }))
    class Recognition {
      lang = ''; continuous = false; interimResults = false
      onresult: ((event: unknown) => void) | null = null
      onerror = null; onend = null
      start() {
        document.documentElement.dataset.mic = 'started'
        this.onresult?.({ results: [{ 0: { transcript: 'private draft' }, length: 1 }], resultIndex: 0 })
      }
      stop() { this.abort() }
      abort() { document.documentElement.dataset.mic = 'stopped' }
    }
    Object.assign(window, { SpeechRecognition: Recognition })
  })
  await signUpAndSignIn(page)
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
  await page.getByRole('button', { name: 'Dictate message' }).click()
  await page.getByRole('dialog', { name: 'Allow microphone' }).getByRole('button', { name: 'Cancel' }).click()
  expect(await page.evaluate(() => document.documentElement.dataset.mic)).toBeUndefined()
  await page.getByRole('button', { name: 'Dictate message' }).click()
  const consent = page.getByRole('dialog', { name: 'Allow microphone' })
  await expect(consent.getByText(/process microphone audio remotely/)).toBeVisible()
  await consent.getByRole('button', { name: 'Start dictation' }).click()
  await expect(page.getByLabel('Message Genie')).toHaveValue('private draft')
  await page.getByRole('button', { name: 'Memory', exact: true }).click()
  expect(await page.evaluate(() => document.documentElement.dataset.mic)).toBe('stopped')
  await expect(page.getByRole('button', { name: 'Enable suggestions' })).toBeVisible()
})
