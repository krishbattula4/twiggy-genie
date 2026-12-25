import { randomUUID } from 'node:crypto'
import { expect, test, type Page } from '@playwright/test'
import { addFromCatalog, button, capture, DESKTOP, left, MOBILE, moves, reach, register, setSimulator, signIn } from './journey'

const panel = (page: Page) => page.getByRole('region', { name: 'Group ordering' })
const basket = (page: Page) => panel(page).getByRole('article', { name: 'Shared basket' })
const kitchen = (page: Page, name: string) => panel(page).getByRole('article', { name, exact: true })
const progress = (page: Page) => panel(page).getByRole('group', { name: 'Simulated delivery progress' })

/** A new person opens the host's link in their own browser and creates an account there. */
async function openInvitation(page: Page, link: string, city = 'Pune', allergens = '') {
  const login = { email: randomUUID() + '@example.org', password: randomUUID() }
  await page.goto(link)
  await expect(page.getByText('You’ve been invited to a group order.', { exact: false })).toBeVisible()
  await button(page, 'Create account').click()
  await page.getByLabel('Email').fill(login.email)
  await page.getByLabel(/^Password/).fill(login.password)
  await page.getByLabel('City').selectOption(city)
  await page.getByLabel('Diet').selectOption('veg')
  await page.getByLabel('Default budget').fill('3000')
  if (allergens) await page.getByLabel('Another allergy').fill(allergens)
  await button(page, 'Create account').click()
  await expect(page.getByRole('alert')).toContainText('Account created')
  await page.getByLabel('Email').fill(login.email)
  await page.getByLabel(/^Password/).fill(login.password)
  await button(page, 'Sign in').click()
  await expect(panel(page)).toBeVisible()
}

test.use({ actionTimeout: 10000 })
test.beforeEach(() => setSimulator(0))

test('two customers go from invitation to delivered order', async ({ page, browser }) => {
  test.setTimeout(150000)
  await page.setViewportSize(DESKTOP)
  await register(page, '3000')
  await button(page, 'Group order').click()
  await panel(page).getByLabel('Group budget in rupees').fill('3000')
  await button(page, 'Create group').click()

  // Restaurants and the link appear without another step, and Add works on the spot.
  await expect(kitchen(page, 'Demo % Kitchen')).toBeVisible()
  await expect(kitchen(page, 'Test Kitchen')).toBeVisible()
  await expect(kitchen(page, 'Closed Demo')).toHaveCount(0)
  await expect(button(panel(page), 'Add Spiced').first()).toBeVisible()
  const link = await panel(page).getByLabel('Invitation link').inputValue()
  expect(link).toMatch(/\/#group=[a-f0-9-]{36}:[\w-]{43}$/)

  const context = await browser.newContext({ viewport: MOBILE })
  try {
    const guest = await context.newPage()
    await openInvitation(guest, link, 'Pune', 'peanut')
    await button(guest, 'Join group').click()
    await expect(basket(guest).getByText('Guest 1 (you)')).toBeVisible()

    // The host sees the guest and loses the peanut dish without refreshing.
    await expect(basket(page).getByText('Guest 1', { exact: true })).toBeVisible()
    await expect(button(panel(page), 'Add Spiced')).toHaveCount(0)

    // Search by dish and by restaurant.
    await panel(page).getByLabel('Search group menu').fill('veg garden')
    await expect(button(panel(page), 'Add Plain')).toHaveCount(0)
    await panel(page).getByLabel('Search group menu').fill('test kitchen')
    await expect(kitchen(page, 'Demo % Kitchen')).toHaveCount(0)
    await panel(page).getByLabel('Search group menu').fill('')
    await panel(page).getByRole('button', { name: 'View Demo % Kitchen menu' }).click()
    await button(panel(page), 'Add Garden').click()
    await expect(basket(page).getByRole('group', { name: 'Quantity of Garden' })).toContainText('1')

    // The first dish fixes the restaurant for the guest as well.
    await expect(basket(guest).getByText('Demo % Kitchen')).toBeVisible()
    await expect(panel(guest).getByRole('heading', { name: 'Demo % Kitchen' })).toBeVisible()
    await expect(kitchen(guest, 'Test Kitchen')).toHaveCount(0)

    // Both edit at the same moment. Quick taps and version conflicts lose nothing.
    const add = async (who: Page, total: number) => {
      await button(panel(who), 'Add Plain').click()
      const more = panel(who).locator('.group-dishes').getByRole('button', { name: 'Increase Plain' })
      for (let i = 1; i < total; i++) await more.click()
    }
    await Promise.all([add(page, 8), add(guest, 2)])
    for (const who of [page, guest]) await expect(basket(who).locator('.group-total')).toContainText('₹2,100')
    await expect(panel(guest).getByRole('button', { name: 'Review and check out' })).toHaveCount(0)
    await expect(basket(guest).getByText('Use simulated Pune destination')).toHaveCount(0)

    await expect(button(basket(page), 'Review and check out')).toBeDisabled()
    await button(basket(page), 'Use simulated Pune destination').click()
    await button(basket(page), 'Review and check out').click()
    await expect(basket(guest).getByText('The host is reviewing the order.', { exact: false })).toBeVisible()
    await expect(panel(guest).getByRole('button', { name: /Increase|Add / })).toHaveCount(0)

    // Above ₹2,000 one approval places nothing.
    await panel(page).getByRole('button', { name: 'Confirm simulated order' }).click()
    const second = page.getByRole('dialog', { name: 'Second approval' })
    await expect(second).toContainText('₹2,100')
    await second.getByRole('button', { name: 'Cancel' }).click()
    await expect(basket(guest).getByText('The host is reviewing the order.', { exact: false })).toBeVisible()
    await panel(page).getByRole('button', { name: 'Confirm again' }).click()
    const placed = Date.now()
    await second.getByRole('button', { name: 'Approve ₹2,100' }).click()

    // Both see the same live order. The guest never sees where it goes.
    for (const who of [page, guest]) {
      await expect(who.getByText('Simulated order placed!')).toBeVisible()
      await expect(progress(who)).toContainText('Real-world estimate')
      await expect(progress(who)).toContainText('Simulated time left')
    }
    await expect(panel(guest)).not.toContainText(/destination ·|Open in Orders/)
    reach(placed, 32)
    for (const viewer of [page, guest]) {
      await expect(progress(viewer).locator('.scene-preparing')).toBeVisible({ timeout: 8000 })
      await moves(progress(viewer).locator('.steam-wisp-2'))
    }
    await capture(guest, 'group-guest-cooking', progress(guest))
    reach(placed, 92)
    for (const viewer of [page, guest]) {
      const bike = progress(viewer).locator('.sim-scooter')
      await expect(bike).toBeVisible({ timeout: 8000 })
      const from = await left(bike)
      await expect.poll(() => left(bike), { timeout: 8000 }).toBeGreaterThan(from)
    }
    reach(placed, 121)
    for (const viewer of [page, guest]) {
      await expect(viewer.getByText('Simulated order delivered!')).toBeVisible({ timeout: 10000 })
      await expect(panel(viewer).getByText('Your group order arrived')).toBeVisible()
    }
    // A finished order never changes again, so neither page keeps asking.
    let asked = 0
    guest.on('request', request => { if (/\/api\/groups\//.test(request.url())) asked++ })
    await guest.waitForTimeout(4000)
    expect(asked).toBe(0)
    await button(page, 'Open in Orders').click()
    await expect(page.getByRole('region', { name: 'Orders and live tracking' })).toContainText('Delivered')
    await button(guest, 'Orders').click()
    await expect(guest.getByRole('region', { name: 'Orders and live tracking' })).not.toContainText('Demo % Kitchen')
  } finally { await context.close() }
})

test('a save that keeps losing to another member is retried, not dropped', async ({ page }) => {
  await register(page, '3000')
  await button(page, 'Group order').click()
  await button(page, 'Create group').click()
  await expect(button(kitchen(page, 'Demo % Kitchen'), 'Add Garden')).toBeVisible()
  let refused = 0
  await page.route(/\/api\/groups\/[a-f0-9-]{36}$/, async route => {
    const request = route.request()
    if (request.method() !== 'POST' || request.postDataJSON().operation !== 'item' || refused >= 7) return route.fallback()
    refused++
    await route.fulfill({ status: 409, json: { error: 'cart_changed', message: 'Refresh the cart and try again.' } })
  })
  await button(kitchen(page, 'Demo % Kitchen'), 'Add Garden').click()
  await expect(basket(page).locator('.group-total')).toContainText('₹100', { timeout: 15000 })
  expect(refused).toBe(7)
  await expect(panel(page).getByRole('alert')).toHaveCount(0)
})

test('links can be turned off, other cities are explained and a basket can be reopened', async ({ page, browser }) => {
  test.setTimeout(90000)
  const login = await register(page, '500')
  await addFromCatalog(page, 'Garden')
  await button(page, 'Order as a group').click()
  await panel(page).getByLabel('Group budget in rupees').fill('900')
  await expect(panel(page).getByText('Your saved budget of ₹500 also limits the group.', { exact: false })).toBeVisible()
  await button(page, 'Create group').click()
  await expect(basket(page)).toBeVisible()
  const stale = await panel(page).getByLabel('Invitation link').inputValue()
  await button(panel(page), 'Create new link').click()
  await expect(panel(page).getByLabel('Invitation link')).not.toHaveValue(stale)
  const link = await panel(page).getByLabel('Invitation link').inputValue()

  const context = await browser.newContext()
  try {
    const guest = await context.newPage()
    await openInvitation(guest, link, 'Mumbai')
    await button(guest, 'Join group').click()
    await expect(panel(guest).getByRole('alert')).toContainText('orders in another city')
    await guest.evaluate(hash => { window.location.hash = hash }, stale.slice(stale.indexOf('#')))
    await button(guest, 'Join group').click()
    await expect(panel(guest).getByRole('alert')).toContainText('Invitation is invalid')
  } finally { await context.close() }
  await button(panel(page), 'Turn off link').click()
  await expect(panel(page).getByLabel('Invitation link')).toHaveCount(0)

  // The lowest saved budget caps the group. Dishes that no longer fit say so.
  await kitchen(page, 'Test Kitchen').getByRole('button', { name: 'Add Plain' }).click()
  await panel(page).locator('.group-dishes').getByRole('button', { name: 'Increase Plain' }).click()
  await expect(basket(page).locator('.group-total')).toContainText('₹400')
  await expect(panel(page).getByRole('button', { name: 'Spiced is over budget' })).toBeDisabled()
  await expect(panel(page).locator('.group-dishes').getByRole('button', { name: 'Increase Plain' })).toBeDisabled()

  for (const size of [DESKTOP, MOBILE]) {
    await page.setViewportSize(size)
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width)
  }
  await page.setViewportSize(DESKTOP)

  // Signing in again returns to the same basket.
  await page.reload()
  await signIn(page, login).catch(() => undefined)
  await button(page, 'Group order').click()
  await expect(basket(page).getByRole('group', { name: 'Quantity of Plain' })).toContainText('2')
  await button(basket(page), 'Decrease Plain').click()
  await button(basket(page), 'Remove Plain').click()
  await expect(kitchen(page, 'Demo % Kitchen')).toBeVisible()
})

test('a service failure while creating a group is explained and can be retried', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  await register(page, '3000')
  await button(page, 'Group order').click()
  await panel(page).getByLabel('Group budget in rupees').fill('3000')
  await page.route('**/api/groups', route => route.request().method() === 'POST'
    ? route.fulfill({ status: 503, json: { error: 'unavailable' } }) : route.continue())
  await button(page, 'Create group').click()
  const alert = panel(page).getByRole('alert')
  await expect(alert).toContainText('temporarily unavailable')
  await expect(alert).toContainText('Your details are fine')
  await expect(alert).not.toContainText('Check the submitted details')
  await expect(panel(page).getByLabel('Group budget in rupees')).toHaveValue('3000')
  await page.unroute('**/api/groups')
  await button(page, 'Create group').click()
  await expect(panel(page).getByText('Group budget ₹3,000', { exact: false })).toBeVisible()
  await expect(alert).toHaveCount(0)
})
