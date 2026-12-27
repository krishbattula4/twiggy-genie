import { expect, test, type Page, type Request } from '@playwright/test'
import type { Cart } from '../src/api'
import { button, DESKTOP, MOBILE, register } from './journey'

/** The cart answers at once, and what the server decides is always what remains. */
const panel = (page: Page) => page.locator('.cart-panel:visible')
const isEdit = (request: Request) => /\/api\/cart(\/|\?|$)/.test(request.url()) && request.method() !== 'GET'

async function start(page: Page, budget = '2000', kitchen = 'Test Kitchen') {
  let bearer = ''
  const edits: Request[] = []
  page.on('request', request => {
    bearer = request.headers().authorization ?? bearer
    if (isEdit(request)) edits.push(request)
  })
  await register(page, budget)
  await openMenu(page, kitchen)
  const server = async (): Promise<Cart> => (await page.request.get('/api/cart', { headers: { Authorization: bearer } })).json()
  const elsewhere = async (id: string, quantity: number) => {
    const { version } = await server()
    const reply = await page.request.put(`/api/cart/items/${id}`, { headers: { Authorization: bearer },
      data: { quantity, expected_version: version, idempotency_key: crypto.randomUUID() } })
    expect(reply.ok()).toBe(true)
  }
  return { edits, server, elsewhere }
}

async function openMenu(page: Page, kitchen: string) {
  await page.locator('button:visible', { hasText: /^Catalog$/ }).first().click()
  const all = button(page, 'All restaurants')
  if (await all.isVisible()) await all.click()
  await page.locator('article').filter({ hasText: kitchen }).getByRole('button', { name: 'View menu' }).first().click()
  await expect(page.locator('h1.view-title:visible')).toHaveText(kitchen)
}

async function openCart(page: Page) {
  if (!await panel(page).count()) await page.locator('button[aria-label="Toggle cart"]:visible').first().click()
  await expect(panel(page)).toBeVisible()
}

/** Holds every cart change at the door until it is released. */
async function gate(page: Page) {
  let open = () => {}
  const opened = new Promise<void>(resolve => { open = resolve })
  await page.route(url => url.pathname.startsWith('/api/cart'), async route => {
    if (isEdit(route.request())) await opened
    await route.continue()
  })
  return () => open()
}

const names = (cart: Cart) => cart.lines.map(line => `${line.quantity} ${line.dish.name}`)

for (const [kind, size] of Object.entries({ desktop: DESKTOP, phone: MOBILE })) {
  for (const ai of [false, true]) {
    test(`no quick tap is lost on a ${kind} with AI ${ai ? 'on' : 'off'}`, async ({ page }) => {
      await page.setViewportSize(size)
      const asked: string[] = []
      page.on('request', request => { if (/\/genie\/(turn|cloudflare)/.test(request.url())) asked.push(request.url()) })
      if (ai) await page.route('**/api/genie', async route => {
        if (route.request().method() !== 'GET') return route.continue()
        const response = await route.fetch()
        await route.fulfill({ response, json: { ...await response.json(), cloudflare_notice: 'workers-ai-v2', ai: true, ai_status: 'ready',
          cloudflare_offer: true, cloudflare_consented: true, cloudflare_until: new Date(Date.now() + 3_000_000).toISOString() } })
      })
      const { edits, server } = await start(page)
      const release = await gate(page)
      await button(page, 'Add Garden').click()
      await openCart(page)
      // Nothing has reached the server yet, and the cart already answers.
      await expect(panel(page).getByText('1 × ₹100 = ₹100')).toBeVisible()
      for (let i = 0; i < 5; i++) await button(panel(page), 'Increase Garden').click()
      await button(panel(page), 'Decrease Garden').click()
      await expect(panel(page).getByText('Total ₹500')).toBeVisible()
      // Only a saved cart can be reviewed.
      await expect(button(panel(page), 'Review order')).toBeDisabled()
      expect((await server()).lines).toEqual([])
      release()
      await expect(button(panel(page), 'Review order')).toBeEnabled()
      expect(names(await server())).toEqual(['5 Garden'])
      expect(edits.map(request => request.method())).toEqual(['POST', 'PUT'])
      await button(panel(page), 'Remove').click()
      await expect(panel(page).getByText('Your cart is empty.')).toBeVisible()
      await expect.poll(async () => (await server()).lines.length).toBe(0)
      expect(asked).toEqual([])
    })
  }
}

test('a double click adds one item, and browsing goes on while it is saved', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  const { edits, server } = await start(page)
  const release = await gate(page)
  await button(page, 'Add Garden').dblclick()
  await button(page, 'All restaurants').click()
  await expect(page.locator('h1.view-title:visible')).toHaveText('Catalog')
  release()
  await expect.poll(async () => names(await server())).toEqual(['1 Garden'])
  expect(edits).toHaveLength(1)
})

test('replacing a cart shows at once, is one request, and a refusal brings the old cart back', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  const { edits, server } = await start(page)
  await button(page, 'Add Garden').click()
  await button(panel(page), 'Increase Garden').click()
  await expect.poll(async () => names(await server())).toEqual(['2 Garden'])
  await openMenu(page, 'Demo % Kitchen')
  const dialog = page.getByRole('dialog', { name: 'Replace cart?' })
  const kitchen = panel(page).locator('.cart-restaurant')

  // The server refuses: nothing was taken out, and the reason is on screen.
  await page.route('**/api/cart/switch', route => route.fulfill({ status: 409, json: { error: 'closed', message: 'This restaurant is closed.' } }))
  await button(page, 'Add Plain').click()
  await button(dialog, 'Replace cart').click()
  await expect(panel(page).getByText('This restaurant is closed.')).toBeVisible()
  await expect(kitchen).toHaveText('Test Kitchen')
  await expect(panel(page).getByText('2 × ₹100 = ₹200')).toBeVisible()
  expect(names(await server())).toEqual(['2 Garden'])
  await page.unroute('**/api/cart/switch')

  // Accepted: the new cart is drawn first and saved as a single step.
  edits.length = 0
  const release = await gate(page)
  await button(page, 'Add Plain').click()
  await button(dialog, 'Replace cart').click()
  await expect(dialog).toHaveCount(0)
  await expect(kitchen).toHaveText('Demo % Kitchen')
  await expect(panel(page).locator('.cart-line')).toHaveCount(1)
  release()
  await expect(button(panel(page), 'Review order')).toBeEnabled()
  const saved = await server()
  expect([saved.restaurant?.name, ...names(saved)]).toEqual(['Demo % Kitchen', '1 Plain'])
  expect(edits.map(request => new URL(request.url()).pathname)).toEqual(['/api/cart/switch'])
})

test('a refused change is taken back and the changes around it stay', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  const { server } = await start(page, '350')
  await button(page, 'Add Garden').click()
  await button(page, 'Add Plain').click()
  await expect(panel(page).getByText('Total ₹300')).toBeVisible()
  // Above the budget: never drawn, still decided by the server.
  await button(panel(page), 'Increase Garden').click()
  await expect(panel(page).getByText('Total ₹300')).toBeVisible()
  await expect(panel(page).getByText(/Reduce the quantity|over your budget/)).toBeVisible()
  expect(names(await server())).toEqual(['1 Garden', '1 Plain'])
})

test('a change made elsewhere is never overwritten', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  const { server, elsewhere } = await start(page)
  await button(page, 'Add Garden').click()
  await expect(button(panel(page), 'Review order')).toBeEnabled()
  await expect.poll(async () => names(await server())).toEqual(['1 Garden'])
  await elsewhere('D9011', 7)
  await button(panel(page), 'Increase Garden').click()
  await expect(panel(page).locator('.inline-alert')).toBeVisible()
  await expect(panel(page).getByText('7 × ₹100 = ₹700')).toBeVisible()
  expect(names(await server())).toEqual(['7 Garden'])
  // Agreeing to replace one cart does not replace another.
  await openMenu(page, 'Demo % Kitchen')
  await button(page, 'Add Garden').click()
  await elsewhere('D9011', 3)
  await button(page.getByRole('dialog', { name: 'Replace cart?' }), 'Replace cart').click()
  await expect(panel(page).getByText('3 × ₹100 = ₹300')).toBeVisible()
  expect((await server()).restaurant?.name).toBe('Test Kitchen')
})

test('a lost answer is asked for again without a second item', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  const { edits, server } = await start(page)
  let lost = 0
  await page.route('**/api/cart/items', async route => {
    if (lost++) return route.continue()
    await route.fetch() // The server saved it, but the answer never arrives.
    await route.abort('connectionreset')
  })
  await button(page, 'Add Garden').click()
  await expect(button(panel(page), 'Review order')).toBeEnabled()
  expect(names(await server())).toEqual(['1 Garden'])
  expect(edits).toHaveLength(2)
  expect(edits[0].postData()).toBe(edits[1].postData())
  // With no connection at all the cart returns to what is saved and says why.
  await page.route('**/api/cart/items/**', route => route.abort('connectionreset'))
  await button(panel(page), 'Increase Garden').click()
  await expect(panel(page).getByText(/connection dropped/)).toBeVisible()
  await expect(panel(page).getByText('1 × ₹100 = ₹100')).toBeVisible()
})

test('past-order suggestions stay out of the way of the cart', async ({ page }) => {
  await page.setViewportSize(DESKTOP)
  const at = new Date().toISOString()
  await page.route(url => url.pathname === '/api/orders', route => route.fulfill({ json: [{
    order_id: '00000000-0000-4000-8000-000000000001', placed_at: at, status: 'DELIVERED', events: [{ status: 'DELIVERED', occurred_at: at }],
    destination: { city: 'Pune', source: 'simulated', address_text: null },
    cart: { cart_id: 'past', version: 1, restaurant: { id: 'R902', name: 'Test Kitchen', cuisine: 'Example', rating: 4 }, total_paise: 10000, blockers: [], eta: null,
      lines: [{ dish: { id: 'D9011', name: 'Garden', price: 100, allergens: [], veg_type: 'veg', jain_friendly: true, spice_level: 0 }, quantity: 1, unit_paise: 10000, subtotal_paise: 10000, blockers: [] }] },
  }] }))
  const { server } = await start(page)
  await button(page, 'Memory').first().click()
  const memory = page.getByRole('region', { name: 'Preference memory' })
  await button(memory, 'Enable suggestions').click()
  await expect(memory.getByText('Garden', { exact: false }).first()).toBeVisible()
  await openMenu(page, 'Test Kitchen')
  const menus: string[] = []
  page.on('request', request => { if (request.url().includes('/menu')) menus.push(request.url()) })
  await button(page, 'Add Garden').click()
  await button(panel(page), 'Increase Garden').click()
  await expect.poll(async () => names(await server())).toEqual(['2 Garden'])
  await expect(button(panel(page), 'Review order')).toBeEnabled()
  expect(menus).toEqual([])
})
