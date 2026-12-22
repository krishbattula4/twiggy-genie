import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('Genie uses MCP for a regular account and waits twice above ₹2,000', async ({ page }) => {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  const click = (name: string) => page.getByRole('button', { name, exact: true }).click()
  async function credentials() {
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill(password)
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
