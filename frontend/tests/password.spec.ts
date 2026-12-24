import { randomUUID } from 'node:crypto'
import { expect, test } from '@playwright/test'

test('password can be shown and hidden on registration and sign-in', async ({ page }) => {
  const login = { email: randomUUID() + '@example.org', password: randomUUID() }
  const click = (name: string) => page.getByRole('button', { name, exact: true }).click()
  const field = page.getByLabel(/^Password/)
  await page.goto('/')
  for (const register of [true, false]) {
    if (register) await click('Create account')
    // Each form starts hidden, even if the last one was left visible.
    await expect(field).toHaveAttribute('type', 'password')
    await expect(field).toHaveAttribute('autocomplete', register ? 'new-password' : 'current-password')
    await expect(field).toHaveAttribute('minlength', '15')
    await page.getByLabel('Email').fill(login.email)
    await field.fill('too short')
    await click('Show password')
    await expect(field).toHaveAttribute('type', 'text')
    await expect(field).toHaveValue('too short')
    await expect(field).toHaveAttribute('spellcheck', 'false')
    if (register) {
      await click('Sign in instead')
      await expect(field).toHaveAttribute('type', 'password')
      await click('Create account')
      await page.getByLabel('Email').fill(login.email)
      await field.fill('too short')
      await page.getByLabel('City').selectOption('Pune')
      await page.getByLabel('Diet').selectOption('veg')
    }
    // Validation still refuses a short password and the toggle never submits the form.
    await page.locator('form.account-form button[type=submit]').click()
    expect(await field.evaluate(node => (node as HTMLInputElement).matches(':invalid'))).toBe(true)
    await field.fill(login.password)
    if (register) await click('Show password')
    // Keyboard: the toggle follows the field and works with Space.
    await field.focus()
    await page.keyboard.press('Tab')
    const toggle = page.locator('.password-toggle')
    await expect(toggle).toBeFocused()
    if (await field.getAttribute('type') === 'text') { await page.keyboard.press('Space'); await expect(toggle).toHaveAccessibleName('Show password') }
    await page.keyboard.press('Space')
    await expect(toggle).toHaveAccessibleName('Hide password')
    await expect(field).toHaveAttribute('type', 'text')
    for (const width of [320, 1280]) {
      await page.setViewportSize({ width, height: 800 })
      const [box, eye] = [(await field.boundingBox())!, (await toggle.boundingBox())!]
      expect(eye.x).toBeGreaterThan(box.x)
      expect(eye.x + eye.width).toBeLessThanOrEqual(box.x + box.width + 1)
      expect(Math.min(eye.width, eye.height)).toBeGreaterThanOrEqual(24)
    }
    if (register) {
      await click('Create account')
      await expect(page.getByRole('alert')).toContainText('Account created')
    } else {
      // Sending the form hides it again, whatever the server answers.
      await page.route('**/api/auth/login', route => route.fulfill({ status: 401, json: { error: 'x', message: 'x' } }))
      await click('Sign in')
      await expect(page.getByRole('alert')).toContainText('Sign-in rejected')
      await expect(field).toHaveAttribute('type', 'password')
      await expect(field).toHaveValue(login.password)
      await page.unroute('**/api/auth/login')
      await click('Sign in')
      await expect(page.getByLabel('Message Genie')).toBeEnabled()
    }
  }
})
