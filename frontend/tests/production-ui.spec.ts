import { expect, test, type Page, type Route } from '@playwright/test'
import { foodPhoto } from '../src/foodPhotos'
import type { Cart, Match } from '../src/api'

const profile = { city: 'Pune', diet: 'nonveg', budget: null, allergens: [], unknown_allergens: [], version: 1 }
const token = 'synthetic.test.token'
const restaurant = { id: 'R1', name: 'Sample Kitchen', cuisine: 'Indian', rating: 4.5 }
const dishes = ['Masala Dosa', ' MASALA dosa (Large) ', 'New unknown dish', 'Rasmalai'].map((name, index) => ({
  id: `D${index + 1}`, name, price: 100, allergens: [], veg_type: 'veg', jain_friendly: false, spice_level: 1,
}))
const matches: Match[] = dishes.map(dish => ({
  restaurant, dish, eta: { total_minutes: null, destination_type: 'outside_catalog_coverage' }, orderable: true,
}))
const emptyCart: Cart = { cart_id: 'test-cart', version: 1, restaurant: null, total_paise: 0, blockers: [], eta: null, lines: [] }

type Reply = number | 'timeout'

async function mockApi(page: Page, options: {
  ready?: Reply[]
  login?: Reply[]
  profiles?: Reply[]
  catalog?: Match[]
  cart?: Cart
  beforeReady?: (attempt: number) => Promise<void>
  beforeLogout?: () => Promise<void>
  beforeProfileUpdate?: () => Promise<void>
} = {}) {
  const calls = { ready: 0, login: 0, profile: 0, profileUpdate: 0, register: 0, logout: 0, preview: 0 }
  async function reply(route: Route, status: Reply, json: object) {
    if (status === 'timeout') {
      // The browser aborts a shortened real AbortSignal timeout before this response.
      await new Promise(resolve => setTimeout(resolve, 800))
      await route.abort().catch(() => undefined)
      return
    }
    await route.fulfill({ status, json: status >= 400 ? { error: 'synthetic', message: 'private fake diagnostic' } : json,
      ...(status === 429 && { headers: { 'Retry-After': '1' } }) })
  }
  await page.route('**/api/**', async route => {
    const path = new URL(route.request().url()).pathname
    switch (path) {
      case '/api/health': return route.fulfill({ json: { status: 'ok' } })
      case '/api/ready': {
        const attempt = ++calls.ready
        await options.beforeReady?.(attempt)
        return reply(route, options.ready?.[attempt - 1] ?? 200, { status: 'ready' })
      }
      case '/api/auth/login': {
        const attempt = calls.login++
        return reply(route, options.login?.[attempt] ?? 200, { token })
      }
      case '/api/profile': {
        expect(route.request().headers().authorization).toBe(`Bearer ${token}`)
        if (route.request().method() === 'PUT') {
          calls.profileUpdate++
          await options.beforeProfileUpdate?.()
          return route.fulfill({ json: { ...profile, ...route.request().postDataJSON(), version: 2 } })
        }
        const attempt = calls.profile++
        return reply(route, options.profiles?.[attempt] ?? 200, profile)
      }
      case '/api/auth/register':
        calls.register++
        return route.fulfill({ status: 201, json: { id: 'synthetic' } })
      case '/api/auth/logout':
        calls.logout++
        await options.beforeLogout?.()
        return route.fulfill({ status: 204 })
      case '/api/cart': return route.fulfill({ json: options.cart ?? emptyCart })
      case '/api/addresses': return route.fulfill({ json: [] })
      case '/api/groups': return route.fulfill({ json: [] })
      case '/api/orders': return route.fulfill({ json: [] })
      case '/api/orders/preview':
        calls.preview++
        return route.fulfill({ status: 409, json: { error: 'eta_unknown' } })
      case '/api/genie': return route.fulfill({ json: { session: 'test', revision: 1, ai: false, busy: false, history: [], cards: options.catalog ?? [] } })
      default:
        if (path.startsWith('/api/restaurants')) {
          return route.fulfill({ json: { matches: options.catalog ?? [], next_offset: null,
            restaurant: path.endsWith('/menu') ? restaurant : null } })
        }
        return route.fulfill({ status: 404, json: { error: 'not_found' } })
    }
  })
  return calls
}

async function fillCredentials(page: Page) {
  await page.getByLabel('Email').fill('synthetic@example.org')
  await page.getByLabel(/^Password/).fill('synthetic-password-for-tests')
}

async function signIn(page: Page) {
  await page.goto('/')
  await fillCredentials(page)
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
}

async function expectSignedIn(page: Page) {
  await expect(page.getByRole('button', { name: 'Account & profile', exact: true })).toBeVisible()
  expect(await page.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)])).toEqual(['theme'])
}

async function shortenTimeouts(page: Page) {
  await page.addInitScript(() => {
    const timeout = AbortSignal.timeout.bind(AbortSignal)
    AbortSignal.timeout = duration => timeout(duration === 25000 || duration === 30000 ? 200 : duration)
  })
}

test('cold readiness checks complete before a single login and profile request', async ({ page }) => {
  let resume!: () => void
  const ready = new Promise<void>(resolve => { resume = resolve })
  const calls = await mockApi(page, { ready: [503, 200], login: [200], profiles: [200], beforeReady: attempt => attempt === 2 ? ready : Promise.resolve() })
  try {
    await signIn(page)
    await expect(page.getByText('Still waking up. The first visit can take up to a minute…')).toBeVisible({ timeout: 10000 })
    expect(calls.login).toBe(0)
    await page.locator('.account-form').dispatchEvent('submit')
    expect(calls.ready).toBe(2)
  } finally {
    resume()
  }
  await expectSignedIn(page)
  expect(calls).toMatchObject({ ready: 2, login: 1, profile: 1 })
})

for (const status of [401, 429, 503]) {
  test(`login ${status} is diagnosed without automatic credential resubmission`, async ({ page }) => {
    const calls = await mockApi(page, { login: [status] })
    await signIn(page)
    await expect(page.getByRole('alert')).toContainText(status === 401 ? 'That email and password don’t match.'
      : status === 429 ? 'Please wait a minute' : 'We couldn’t sign you in.')
    await expect(page.getByRole('alert')).not.toContainText(/HTTP|\d{3}/)
    await expect(page.getByRole('alert')).not.toContainText('private fake diagnostic')
    expect(calls).toMatchObject({ ready: 1, login: 1, profile: 0 })
    if (status === 429) {
      await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeDisabled()
      await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeEnabled({ timeout: 3000 })
      expect(calls.login).toBe(1)
    }
  })
}

test('readiness timeouts stop after three probes without submitting credentials', async ({ page }) => {
  await shortenTimeouts(page)
  const calls = await mockApi(page, { ready: Array<Reply>(6).fill('timeout') })
  await signIn(page)
  await expect(page.getByRole('alert')).toContainText('Your details weren’t sent.', { timeout: 15000 })
  expect(calls).toMatchObject({ login: 0, profile: 0 })
  expect(calls.ready).toBeLessThanOrEqual(6)
})

test('rate limited readiness stops before sending credentials', async ({ page }) => {
  const calls = await mockApi(page, { ready: [429, 429] })
  await signIn(page)
  await expect(page.getByRole('alert')).toContainText('Your details weren’t sent. Please wait a minute')
  expect(calls).toMatchObject({ login: 0, profile: 0 })
})

test('login timeout stops after one credential submission', async ({ page }) => {
  await shortenTimeouts(page)
  const calls = await mockApi(page, { login: ['timeout'] })
  await signIn(page)
  await expect(page.getByRole('alert')).toContainText('We couldn’t sign you in.')
  expect(calls).toMatchObject({ ready: 1, login: 1, profile: 0 })
})

test('401 from profile is distinct from invalid credentials', async ({ page }) => {
  const calls = await mockApi(page, { login: [200], profiles: [401] })
  await signIn(page)
  await expect(page.getByRole('alert')).toContainText('We couldn’t open your profile. Please sign in again.')
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeEnabled()
  await expect(page.getByRole('button', { name: 'Try again' })).toHaveCount(0)
  expect(calls).toMatchObject({ login: 1, profile: 1 })
})

for (const status of [503, 429, 'timeout'] as const) {
  test(`profile ${status} recovers using only the issued bearer and a manual GET`, async ({ page }) => {
    if (status === 'timeout') await shortenTimeouts(page)
    const calls = await mockApi(page, { login: [200], profiles: [status, 200] })
    await signIn(page)
    await expect(page.getByRole('alert')).toContainText('You’re signed in, but')
    await expect(page.getByLabel(/^Password/)).toHaveCount(0)
    expect(calls).toMatchObject({ login: 1, profile: 1 })
    const retry = page.getByRole('button', { name: 'Try again' })
    if (status === 429) await expect(retry).toBeDisabled()
    await retry.click()
    await expectSignedIn(page)
    expect(calls).toMatchObject({ ready: 1, login: 1, profile: 2 })
  })
}

test('registration waits for readiness and submits only once', async ({ page }) => {
  let resume!: () => void
  const ready = new Promise<void>(resolve => { resume = resolve })
  const calls = await mockApi(page, { beforeReady: () => ready })
  await page.goto('/')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await fillCredentials(page)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  try {
    await page.getByRole('button', { name: 'Create account', exact: true }).click()
    await expect(page.locator('.account').getByText('Connecting…')).toBeVisible()
    await page.locator('.account-form').dispatchEvent('submit')
    expect(calls.register).toBe(0)
  } finally {
    resume()
  }
  await expectSignedIn(page)
  expect(calls).toMatchObject({ ready: 1, register: 1, login: 1 })
})

test('leaving the sign-in page cancels readiness before credentials are sent', async ({ page }) => {
  let resume!: () => void
  const ready = new Promise<void>(resolve => { resume = resolve })
  const calls = await mockApi(page, { beforeReady: () => ready })
  try {
    await signIn(page)
    await expect(page.locator('.account').getByText('Connecting…')).toBeVisible()
    await page.evaluate(() => {
      history.pushState({}, '', '/unavailable-test')
      dispatchEvent(new PopStateEvent('popstate'))
    })
    await expect(page.getByRole('heading', { name: 'Page unavailable' })).toBeVisible()
  } finally {
    resume()
  }
  await page.waitForLoadState('networkidle')
  expect(calls).toMatchObject({ ready: 1, login: 0 })
})

test('sign-out revocation completes before a new sign-in can start', async ({ page }) => {
  let resume!: () => void
  const revoked = new Promise<void>(resolve => { resume = resolve })
  const calls = await mockApi(page, { login: [200], profiles: [200], beforeLogout: () => revoked })
  await signIn(page)
  await expectSignedIn(page)
  await page.getByRole('button', { name: 'Account & profile' }).click()
  try {
    await page.getByRole('button', { name: 'Sign out' }).click()
    await expect(page.getByText('Signing out…')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeDisabled()
    expect(calls.login).toBe(1)
  } finally {
    resume()
  }
  await expect(page.getByRole('alert')).toContainText('You’re signed out.')
  await expect(page.getByRole('button', { name: 'Sign in', exact: true })).toBeEnabled()
  expect(calls.logout).toBe(1)
})

test('a successful profile update is applied even if the user switches panels', async ({ page }) => {
  let resume!: () => void
  const updated = new Promise<void>(resolve => { resume = resolve })
  const calls = await mockApi(page, { beforeProfileUpdate: () => updated })
  await signIn(page)
  await expectSignedIn(page)
  await page.getByRole('button', { name: 'Account & profile' }).click()
  await page.getByLabel('Diet').selectOption('veg')
  const saved = page.waitForResponse(response => response.url().endsWith('/api/profile') && response.request().method() === 'PUT')
  try {
    await page.getByRole('button', { name: 'Save profile' }).click()
    await expect.poll(() => calls.profileUpdate).toBe(1)
    await page.getByRole('button', { name: 'Catalog', exact: true }).click()
    await expect(page.getByRole('region', { name: 'Catalog' })).toBeVisible()
  } finally {
    resume()
  }
  await saved
  await page.getByRole('button', { name: 'Account & profile' }).click()
  await expect(page.getByLabel('Diet')).toHaveValue('veg')
  expect(calls.profileUpdate).toBe(1)
})

test('dish name normalization preserves meaningful variants and rejects unknown paths', () => {
  expect(foodPhoto(' MASALA Dosa (Large) ')).toBe(foodPhoto('Masala Dosa (Combo)'))
  expect(foodPhoto('Veg Thali (Coastal) (Special)')).toBe('/food/veg-thali-coastal.webp')
  expect(foodPhoto('Veg Thali')).toBeUndefined()
  expect(foodPhoto('Egg Biryani')).not.toBe(foodPhoto('Mutton Biryani'))
  expect(foodPhoto('https://example.org/masala-dosa')).toBeUndefined()
  expect(foodPhoto('Unknown dish')).toBeUndefined()
})

test('catalog, menu and compact cards load local representative photos and handle unavailable photos', async ({ page }) => {
  await mockApi(page, { login: [200], profiles: [200], catalog: matches })
  await page.route('**/food/rasmalai.webp', route => route.abort())
  await signIn(page)
  await expectSignedIn(page)
  const compact = page.locator('.food-card-compact').first()
  await expect(compact.locator('img')).toHaveAttribute('src', '/food/masala-dosa.webp')
  await expect(compact.getByText('Representative photo')).toBeVisible()
  await page.getByRole('button', { name: 'Catalog', exact: true }).click()
  const catalog = page.getByRole('region', { name: 'Catalog' })
  const images = catalog.locator('img[src="/food/masala-dosa.webp"]')
  await expect(images).toHaveCount(2)
  await expect(images.first()).toHaveAttribute('loading', 'eager')  // The first cards are on screen.
  await expect(images.first()).toHaveAttribute('decoding', 'async')
  await images.first().scrollIntoViewIfNeeded()
  await expect.poll(() => images.first().evaluate(image => (image as HTMLImageElement).naturalWidth)).toBe(300)
  await expect(catalog.getByText('Photo unavailable')).toHaveCount(2)
  await expect(catalog.getByText(/Photos are generated examples/)).toBeVisible()
  await page.getByRole('button', { name: 'View menu' }).first().click()
  await expect(catalog.getByRole('heading', { name: 'Masala Dosa', exact: true })).toBeVisible()
  await expect(catalog.locator('img[src="/food/masala-dosa.webp"]')).toHaveCount(2)
})

test('out-of-coverage ETA is unavailable and preview is disabled', async ({ page }) => {
  const cart = { ...emptyCart, restaurant, total_paise: 10000, eta: matches[0].eta,
    lines: [{ dish: dishes[0], quantity: 1, unit_paise: 10000, subtotal_paise: 10000, blockers: [] }] }
  const calls = await mockApi(page, { login: [200], profiles: [200], catalog: matches, cart })
  await signIn(page)
  await expectSignedIn(page)
  await page.getByRole('button', { name: 'Toggle cart' }).click()
  const photo = page.locator('.cart-line-photo img')
  await expect(photo).toHaveAttribute('src', '/food/masala-dosa.webp')
  await expect.poll(() => photo.evaluate(image => (image as HTMLImageElement).naturalWidth)).toBe(300)
  await expect(page.getByText('This address is outside the delivery area. Choose another one.')).toBeVisible()
  await expect(page.getByRole('button', { name: 'Review order' })).toBeDisabled()
  expect(calls.preview).toBe(0)
})

test('cart preview remains available when catalog discovery fails', async ({ page }) => {
  const cart = { ...emptyCart, restaurant, total_paise: 10000, eta: { total_minutes: 10, destination_type: 'simulated_city' },
    lines: [{ dish: dishes[0], quantity: 1, unit_paise: 10000, subtotal_paise: 10000, blockers: [] }] }
  await mockApi(page, { cart })
  await page.route('**/api/restaurants?*', route => route.fulfill({ status: 503, json: { error: 'unavailable' } }))
  await page.route('**/api/addresses', route => route.fulfill({ json: [{ id: 'sim', city: 'Pune', source: 'simulated', address_text: null, is_default: true }] }))
  let previews = 0
  await page.route('**/api/orders/preview', route => {
    previews++
    expect(route.request().postDataJSON().expected_version).toBe(cart.version)
    return route.fulfill({ json: { cart, destination: { city: 'Pune', source: 'simulated', address_text: null }, approvals_required: 1, expires_at: new Date(Date.now() + 300000).toISOString() } })
  })
  await signIn(page)
  await expectSignedIn(page)
  await page.getByRole('button', { name: 'Toggle cart' }).click()
  const preview = page.getByRole('button', { name: 'Review order' })
  await expect(preview).toBeEnabled()
  await preview.click()
  await expect(page.getByText('Review your order · ₹100')).toBeVisible()
  expect(previews).toBe(1)
})

test('a new account whose automatic sign-in fails keeps its email and is never created twice', async ({ page }) => {
  const calls = await mockApi(page, { login: [503, 200] })
  await page.goto('/')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await fillCredentials(page)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await page.getByRole('button', { name: 'Create account', exact: true }).click()
  await expect(page.getByRole('alert')).toHaveText('Your account is ready. Sign in to start.')
  await expect(page.getByLabel('Email')).toHaveValue('synthetic@example.org')
  await expect(page.getByLabel(/^Password/)).toHaveValue('')
  await page.getByLabel(/^Password/).fill('synthetic-password-for-tests')
  await page.getByRole('button', { name: 'Sign in', exact: true }).click()
  await expectSignedIn(page)
  expect(calls).toMatchObject({ register: 1, login: 2 })
})

test('a photo keeps its space while it loads and survives one lost request', async ({ page }) => {
  await mockApi(page, { login: [200], profiles: [200], catalog: matches })
  let asked = 0
  let release = () => {}
  const held = new Promise<void>(resolve => { release = resolve })
  await page.route('**/food/masala-dosa.webp', async route => {
    asked++
    if (asked === 1) return route.abort('connectionreset')
    await held
    return route.continue()
  })
  await page.addInitScript(() => {
    const shifts = window as unknown as { shift: number }
    shifts.shift = 0
    new PerformanceObserver(list => {
      for (const entry of list.getEntries() as (PerformanceEntry & { value: number; sources?: { node?: Node }[] })[]) {
        if (entry.sources?.some(source => (source.node as Element | undefined)?.closest?.('.food-card'))) shifts.shift += entry.value
      }
    }).observe({ type: 'layout-shift', buffered: true })
  })
  await signIn(page)
  await expectSignedIn(page)
  await page.getByRole('button', { name: 'Catalog', exact: true }).click()
  const card = page.getByRole('region', { name: 'Catalog' }).locator('.food-card').filter({ has: page.locator('img[src="/food/masala-dosa.webp"]') }).first()
  const photo = card.locator('.food-photo')
  await expect(photo).toHaveClass(/is-loading/)
  await expect(card.getByText('Photo unavailable')).toHaveCount(0)
  const before = await card.boundingBox()
  await page.evaluate(() => { (window as unknown as { shift: number }).shift = 0 })
  release()
  await expect(photo).not.toHaveClass(/is-loading/)
  await expect.poll(() => photo.locator('img').evaluate(image => (image as HTMLImageElement).naturalWidth)).toBe(300)
  const after = await card.boundingBox()
  expect(after!.height).toBeCloseTo(before!.height, 1)
  expect(await page.evaluate(() => (window as unknown as { shift: number }).shift)).toBe(0)
  expect(asked).toBeGreaterThanOrEqual(2)
})

test('an unknown address leads home, and the home link keeps the customer signed in', async ({ page }) => {
  await mockApi(page, { login: [200], profiles: [200], catalog: matches })
  await page.goto('/no-such-page')
  await expect(page.getByRole('heading', { name: 'Page unavailable' })).toBeVisible()
  await page.getByRole('link', { name: 'Home', exact: true }).click()
  await expect(page.getByRole('heading', { name: 'Meet Genie' })).toBeVisible()
  await page.goBack()
  await expect(page.getByRole('heading', { name: 'Page unavailable' })).toBeVisible()
  await signIn(page)
  await expectSignedIn(page)
  await page.locator('.brand-link').click()
  await expectSignedIn(page)
})
