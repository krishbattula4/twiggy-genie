import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('browse, edit cart, recover from budget error and preview without checkout', async ({ page }) => {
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
  await page.getByLabel('Default budget').fill('200')
  await click('Create account')
  await expect(page.getByRole('alert')).toContainText('Account created')
  await credentials()
  await click('Sign in')
  await page.getByRole('button', { name: 'View menu' }).first().click()
  await click('Add D9001')
  await click('Increase D9001')
  await expect(page.getByText('Total ₹200')).toBeVisible()
  await click('Increase D9001')
  await expect(page.getByText(/Reduce the quantity/)).toBeVisible()
  await click('Decrease D9001')
  await expect(page.getByText('Total ₹100')).toBeVisible()
  await page.getByLabel('Destination label').fill('Synthetic test pin')
  await page.getByLabel('Latitude').fill('0')
  await page.getByLabel('Longitude').fill('0')
  await click('Save destination')
  await click('Preview order')
  await expect(page.getByText(/Simulated preview/)).toBeVisible()
  await expect(page.getByRole('button', { name: /checkout|place order/i })).toHaveCount(0)
  await click('Remove')
  await expect(page.getByText('Your cart is empty.')).toBeVisible()
})
