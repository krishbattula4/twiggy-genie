import { mkdirSync } from 'node:fs'
import http from 'node:http'
import type { AddressInfo, Socket } from 'node:net'
import path from 'node:path'
import { expect, test, type Page } from '@playwright/test'
import { addFromCatalog, advance, button, DESKTOP, MOBILE, register, setSimulator, settle, shots, signIn } from './journey'

/**
 * Real local orders tracked through a proxy that behaves like the hosted one: when the browser's
 * connection drops, the proxy keeps the server's side open, so the server still counts it.
 */
async function holdingProxy({ hideConnectionId = false } = {}) {
  const sockets = new Set<Socket>()
  const server = http.createServer((request, response) => {
    const headers = { ...request.headers, host: `127.0.0.1:${process.env.TEST_API_PORT ?? 8000}` }
    if (hideConnectionId) Reflect.deleteProperty(headers, 'x-tracking-connection')
    const upstream = http.request({ host: '127.0.0.1', port: Number(process.env.TEST_API_PORT ?? 8000), path: request.url, method: request.method, headers }, reply => {
      response.writeHead(reply.statusCode!, reply.headers)
      reply.on('data', chunk => { if (!response.destroyed) response.write(chunk) })
      reply.on('end', () => response.end())
      reply.on('error', () => response.destroy())
    })
    upstream.on('error', () => response.destroy())
    upstream.end()
  })
  server.on('connection', socket => { sockets.add(socket); socket.on('close', () => sockets.delete(socket)) })
  await new Promise<void>(ready => server.listen(0, '127.0.0.1', ready))
  const { port } = server.address() as AddressInfo
  return {
    drop: () => { const count = sockets.size; sockets.forEach(socket => socket.destroy()); return count },
    route: (page: Page) => page.route('**/api/orders/*/stream', route => {
      const url = new URL(route.request().url())
      return route.continue({ url: `http://127.0.0.1:${port}${url.pathname}` })
    }),
    close: () => new Promise<void>(done => { server.close(() => done()); sockets.forEach(socket => socket.destroy()) }),
  }
}

type Attempt = { status: number; at: number; retryAfter: number }

function watchStreams(page: Page) {
  const attempts: Attempt[] = []
  const requests: number[] = []
  const isStream = (url: string) => new URL(url).pathname.endsWith('/stream')
  page.on('request', r => { if (isStream(r.url())) requests.push(Date.now()) })
  page.on('response', r => {
    if (isStream(r.url())) attempts.push({ status: r.status(), at: Date.now(), retryAfter: Number(r.headers()['retry-after'] ?? 0) })
  })
  return { attempts, requests, live: () => attempts.filter(a => a.status === 200).length }
}

async function placeFromCart(page: Page) {
  await addFromCatalog(page, 'Garden')
  await button(page, 'Use simulated Pune destination').click()
  await button(page, 'Preview order').click()
  await button(page, 'Place simulated order · ₹100').click()
  const tracker = page.getByRole('region', { name: 'Orders and live tracking' })
  await expect(tracker.getByText('SSE live')).toBeVisible()
  return tracker
}

const etaMinutes = async (page: Page) => Number((await page.getByText(/Estimated \d+ min when ordered/).first().textContent())!.match(/\d+/)![0])

test.beforeAll(() => { mkdirSync(shots, { recursive: true }) })
test.beforeEach(() => setSimulator(0))

test('hidden connection drops and a session renewal still end in a delivery celebration inside Genie', async ({ page }) => {
  test.setTimeout(90000)
  const proxy = await holdingProxy()
  try {
    await proxy.route(page)
    const streams = watchStreams(page)
    let renewals = 0
    page.on('response', r => { if (r.url().endsWith('/api/auth/renew') && r.ok()) renewals++ })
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
    await page.setViewportSize(MOBILE)
    const receipt = page.getByRole('region', { name: 'Genie chat' }).getByRole('article', { name: 'Live simulated order' })
    await expect(receipt.getByText('Live tracking connected')).toBeVisible()
    const eta = await etaMinutes(page)
    await advance(page, 60)
    await expect(receipt).toContainText('Cooking in the kitchen')

    // Three quick drops. The server believes every earlier stream is still open.
    for (let i = 0; i < 3; i++) {
      const before = streams.live()
      expect(proxy.drop()).toBeGreaterThan(0)
      await expect(receipt.getByText('Reconnecting to live tracking…')).toBeVisible()
      await expect.poll(streams.live, { timeout: 12000 }).toBeGreaterThan(before)
      await expect(receipt.getByText('Live tracking connected')).toBeVisible()
    }
    await advance(page, 10 * 60 + 40)
    await expect(receipt).toContainText('On the way')

    // The access token ages past renewal while the connection is down, and the food arrives.
    expect(proxy.drop()).toBeGreaterThan(0)
    await advance(page, Math.max(14, eta + 1) * 60)
    await expect(page.locator('.celebration-toast')).toContainText('Simulated order delivered!', { timeout: 25000 })
    expect(await page.locator('.confetti i').count()).toBeGreaterThan(80)
    await expect(receipt).toContainText('Delivered (simulated)')
    await settle(page)
    await page.screenshot({ path: path.join(shots, '20-genie-delivered-after-drops-390.png') })
    expect(renewals).toBe(1)
    expect(streams.attempts.filter(a => a.status !== 200)).toEqual([])
  } finally { await proxy.close() }
})

test('a refused stream waits for Retry-After, reconnects by itself and still shows the delivery', async ({ page }) => {
  test.setTimeout(120000)
  // Without the connection ID every dropped stream keeps its slot, as in the hosted failure.
  const proxy = await holdingProxy({ hideConnectionId: true })
  try {
    await proxy.route(page)
    const streams = watchStreams(page)
    await page.setViewportSize(DESKTOP)
    await register(page, '500')
    const tracker = await placeFromCart(page)
    const eta = await etaMinutes(page)
    for (let i = 0; i < 2 && !streams.attempts.some(a => a.status === 429); i++) {
      const seen = streams.attempts.length
      proxy.drop()
      await expect.poll(() => streams.attempts.length, { timeout: 12000 }).toBeGreaterThan(seen)
    }
    const refused = streams.attempts.find(a => a.status === 429)!
    expect(refused.retryAfter).toBeGreaterThanOrEqual(1)
    expect(refused.retryAfter).toBeLessThanOrEqual(17)
    await expect(tracker.getByText('Live tracking is busy. Your order is unaffected and updates resume by themselves.')).toBeVisible()
    await expect(tracker.getByRole('alert')).toHaveCount(0)
    await page.screenshot({ path: path.join(shots, '21-tracking-waiting-1366.png') })
    // A customer pressing Refresh cannot jump the server's wait either.
    const asked = streams.requests.length
    await button(tracker, 'Refresh').click()
    await expect(tracker.getByText('SSE live')).toBeVisible({ timeout: 40000 })
    expect(streams.requests[asked] - refused.at).toBeGreaterThanOrEqual(refused.retryAfter * 1000 - 50)
    // Reduced motion keeps the pictures, the message and the live update, without movement.
    await page.emulateMedia({ reducedMotion: 'reduce' })
    await advance(page, 5 * 60)
    const wisp = tracker.locator('.steam-wisp-2')
    await expect(wisp).toHaveCSS('animation-name', 'none')
    await expect(wisp).toHaveCSS('opacity', '0.7')
    await advance(page, 10 * 60 + 40)
    await expect(tracker.locator('.sim-scooter')).toBeVisible()
    for (const part of ['.bike-body', '.scene-road']) await expect(tracker.locator(part)).toHaveCSS('animation-name', 'none')
    await advance(page, (eta + 1) * 60)
    await expect(tracker.locator('.order-celebration')).toContainText('Simulated order delivered!', { timeout: 40000 })
    await expect(page.locator('.confetti i')).toHaveCount(0)
  } finally { await proxy.close() }
})

test('a third tab waits without closing the other two and every tab reaches delivery', async ({ page, context }) => {
  test.setTimeout(120000)
  await page.setViewportSize(DESKTOP)
  const login = await register(page, '500')
  const tabs = [{ page, streams: watchStreams(page), tracker: await placeFromCart(page) }]
  const eta = await etaMinutes(page)
  for (let i = 0; i < 2; i++) {
    const tab = await context.newPage()
    const streams = watchStreams(tab)
    await tab.setViewportSize(DESKTOP)
    await tab.goto('/')
    await signIn(tab, login)
    // The limit is two. Let the first tab start a fresh window so nothing rotates mid-check.
    if (i === 1) await expect.poll(() => Date.now() - tabs[0].streams.requests.at(-1)!, { timeout: 15000, intervals: [50] }).toBeLessThan(500)
    await tab.getByRole('button', { name: /^Orders/ }).click()
    tabs.push({ page: tab, streams, tracker: tab.getByRole('region', { name: 'Orders and live tracking' }) })
    if (i === 0) await expect(tabs[1].tracker.getByText('SSE live')).toBeVisible()
  }
  const [first, second, third] = tabs
  await expect.poll(() => third.streams.attempts.length).toBeGreaterThan(0)
  expect(third.streams.attempts[0].status).toBe(429)
  await expect(third.tracker.getByText('Live tracking is busy.', { exact: false })).toBeVisible()
  // The refused newcomer did not close anyone's stream.
  const opened = first.streams.requests.length
  await page.waitForTimeout(2500)
  expect(first.streams.requests.length).toBe(opened)
  await expect(first.tracker.getByText('SSE live')).toBeVisible()
  expect(second.streams.attempts.every(a => a.status === 200)).toBe(true)

  setSimulator((eta + 1) * 60)
  for (const tab of tabs) {
    await expect(tab.tracker.getByText('Delivered (simulated)')).toBeVisible({ timeout: 45000 })
    await expect(tab.tracker.getByRole('alert')).toHaveCount(0)
  }
})
