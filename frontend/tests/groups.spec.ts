import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('group owner creates basket and shares then revokes an invitation', async ({ page }) => {
  const email = randomUUID() + '@example.org'
  const password = randomUUID()
  await page.goto('/')
  const button = (name: string) => page.getByRole('button', { name, exact: true })
  await button('Create account').click()
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await page.getByLabel('City').selectOption('Pune')
  await page.getByLabel('Diet').selectOption('veg')
  await button('Create account').click()
  await expect(page.getByRole('alert')).toContainText('Account created')
  await page.getByLabel('Email').fill(email)
  await page.getByLabel('Password').fill(password)
  await button('Sign in').click()
  await button('Account & profile').click()
  const panel = page.getByRole('region', { name: 'Group ordering' })
  await panel.getByRole('button', { name: 'Create group', exact: true }).click()
  await expect(panel).toContainText('OPEN')
  await panel.getByLabel('Catalog dish ID').fill('D9001')
  await panel.getByRole('button', { name: 'Update my items' }).click()
  await expect(panel).toContainText('D9001 × 1')
  // Regular accounts must choose an actual destination through Account before preview.
  await expect(panel.getByRole('button', { name: 'Lock and review group' })).toBeVisible()
  await panel.getByRole('button', { name: 'Create invitation', exact: true }).click()
  await expect(panel.getByLabel('Copy this invitation once')).toHaveValue(/#group=/)
  await panel.getByRole('button', { name: 'Revoke invitation' }).click()
  await expect(panel.getByLabel('Copy this invitation once')).toHaveCount(0)
})
