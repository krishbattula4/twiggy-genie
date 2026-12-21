import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('register, sign in, edit, reload and sign out with a real API', async ({ page }) => {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  const credentials = async () => {
    await page.getByLabel('Email').fill(email)
    await page.getByLabel('Password').fill(password)
  }
  await button('Create account').click()
  await credentials()
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await button('Create account').click()
  await expect(page.getByRole('alert')).toContainText('Account created')
  await credentials()
  await button('Sign in').click()
  await expect(page.getByLabel('City')).toHaveValue('Pune')
  await page.getByLabel('Diet').selectOption('jain')
  await page.getByLabel('Allergens').fill('peanuts\nunknown term')
  await page.getByLabel('Default budget').fill('600')
  await button('Save profile').click()
  await expect(page.getByRole('alert')).toHaveText('Profile saved.')
  await expect(page.getByText(/Needs clarification/)).toBeVisible()
  expect(await page.evaluate(() => [...Object.keys(localStorage), ...Object.keys(sessionStorage)]))
    .toEqual(['theme'])
  await page.reload()
  await credentials()
  await button('Sign in').click()
  await expect(page.getByLabel('Diet')).toHaveValue('jain')
  await expect(page.getByLabel('Default budget')).toHaveValue('600')
  await button('Sign out').click()
  await expect(page.getByRole('alert')).toHaveText('Signed out.')
  await expect(page.getByLabel('Email')).toHaveValue('')
})
