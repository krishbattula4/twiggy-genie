import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'
import { savePlace } from './journey'

test('browse, edit cart, recover from budget error and preview without checkout', async ({ page }) => {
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
  await page.getByLabel('Default budget').fill('200')
  await click('Create account')
  await click('Catalog')
  await page.getByRole('button', { name: 'View menu' }).first().click()
  await click('Add Garden')
  await click('Increase Garden')
  await expect(page.getByText('Total ₹200')).toBeVisible()
  await click('Increase Garden')
  await expect(page.getByText(/Reduce the quantity|over your budget/)).toBeVisible()
  await click('Decrease Garden')
  await expect(page.getByText('Total ₹100')).toBeVisible()
  await savePlace(page, page.locator('.cart-panel'), 'Synthetic test pin', [0, 0])
  await click('Review order')
  await expect(page.getByText(/Review your order/)).toBeVisible()
  await expect(page.getByRole('button', { name: /checkout|place order/i })).toHaveCount(0)
  await click('Remove')
  await expect(page.getByText('Your cart is empty.')).toBeVisible()
})
