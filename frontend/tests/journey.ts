import { randomUUID } from 'node:crypto'
import { writeFileSync } from 'node:fs'
import path from 'node:path'
import { expect, type Locator, type Page } from '@playwright/test'

// Orders in clocked suites are real rows created through the interface. Only the simulator clock moves.
export const shots = path.resolve('..', '.cache', 'p12-j')
export const DESKTOP = { width: 1366, height: 900 }
export const MOBILE = { width: 390, height: 844 }
export const WIDE = { width: 1920, height: 1080 }

export function setSimulator(seconds: number) {
  writeFileSync(process.env.SIMULATOR_CLOCK_FILE!, String(seconds))
}

export async function advance(page: Page, seconds: number) {
  setSimulator(seconds)
  await page.clock.setFixedTime(Date.now() + seconds * 1000)
}

/** Move the simulator so that this many seconds have passed since the order. It never rewinds. */
export function reach(placed: number, seconds: number) {
  setSimulator(Math.max(0, Math.round(seconds - (Date.now() - placed) / 1000)))
}

export const button = (scope: Page | Locator, name: string) => scope.getByRole('button', { name, exact: true })

export type Login = { email: string; password: string }

export async function signIn(page: Page, { email, password }: Login) {
  await page.getByLabel('Email').fill(email)
  await page.getByLabel(/^Password/).fill(password)
  await button(page, 'Sign in').click()
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
}

export async function register(page: Page, budget: string): Promise<Login> {
  const login = { email: randomUUID() + '@example.org', password: randomUUID() }
  await page.goto('/')
  await button(page, 'Create account').click()
  await page.getByLabel('Email').fill(login.email)
  await page.getByLabel(/^Password/).fill(login.password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await page.getByLabel('Default budget').fill(budget)
  await button(page, 'Create account').click()
  // Creating an account signs the customer in, with a simulated delivery address.
  await expect(page.getByLabel('Message Genie')).toBeEnabled()
  return login
}

/** Let theme colours finish fading. Steam, bike and confetti animations keep running. */
export const settle = (page: Page) => page.evaluate(async () => {
  await Promise.all(document.getAnimations()
    .filter(a => a instanceof CSSTransition && !['left', 'width'].includes(a.transitionProperty))
    .map(a => a.finished.catch(() => undefined)))
})

/** Capture what a customer sees without scrolling, in both themes and layouts. */
export async function capture(page: Page, name: string, subject: Locator, sizes = [DESKTOP, MOBILE]) {
  for (const size of sizes) {
    await page.setViewportSize(size)
    for (const theme of ['light', 'dark']) {
      await page.getByLabel('Theme').selectOption(theme)
      await settle(page)
      await expect(subject).toBeInViewport({ ratio: 0.9 })
      expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(size.width)
      await page.screenshot({ path: path.join(shots, `${name}-${size.width}-${theme}.png`) })
    }
  }
  await page.setViewportSize(DESKTOP)
}

/** True only when the browser is changing the element's rendered style over time. */
export async function moves(target: Locator) {
  const read = () => target.evaluate(node => { const s = getComputedStyle(node); return `${s.opacity} ${s.transform} ${s.backgroundPositionX}` })
  const first = await read()
  await expect.poll(read).not.toBe(first)
}

export const left = (target: Locator) => target.evaluate(node => (node as HTMLElement).offsetLeft)

export async function addFromCatalog(page: Page, dish: string) {
  await button(page, 'Catalog').click()
  const cards = page.locator('.food-card')
  await cards.filter({ has: page.getByRole('heading', { name: 'Demo % Kitchen', exact: true }) })
    .getByRole('button', { name: 'View menu' }).click()
  await button(page, `Add ${dish}`).click()
}

/** Each tool call of one reply, as the chip lists them. */
export const toolCalls = async (turn: Locator) => (await turn.locator('.tool-chip').getAttribute('title'))!.split('\n')

/** Save a spot by its coordinates through the one address sheet. */
export async function savePlace(page: Page, from: Locator, name: string, at: [number, number]) {
  await from.locator('.place-pill').first().click()
  const sheet = page.getByRole('dialog', { name: 'Where should we deliver?' })
  await sheet.getByText('Enter map coordinates instead').click()
  await sheet.getByLabel('Latitude').fill(String(at[0]))
  await sheet.getByLabel('Longitude').fill(String(at[1]))
  await button(sheet, 'Check this spot').click()
  await sheet.getByLabel('Name this address').fill(name)
  await button(sheet, 'Save and deliver here').click()
  await expect(sheet).toHaveCount(0)
  await expect(from.locator('.place-pill').first()).toHaveText(name)
}

/** One reply may search a few times. Every call must be the expected tool, succeed and be counted. */
export async function toolsRan(turn: Locator, tool: string, most = 3) {
  const chip = turn.locator('.tool-chip')
  await expect(chip).toBeVisible()
  const calls = await toolCalls(turn)
  await expect(chip).toHaveText(new RegExp(`^${calls.length} steps? · \\d+ ms$`))
  expect(calls.length).toBeLessThanOrEqual(most)
  for (const call of calls) expect(call.trim()).toMatch(new RegExp(`^${tool} · ok · \\d+`))
  return calls.length
}
