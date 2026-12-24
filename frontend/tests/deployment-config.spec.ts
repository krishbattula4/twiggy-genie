import { readFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { expect, test } from '@playwright/test'

const yaml = createRequire(import.meta.url)('js-yaml') as { load: (text: string) => unknown }

test('Render build is valid YAML with hash-locked install', () => {
  const data = yaml.load(readFileSync('../render.yaml', 'utf8')) as { services: { buildCommand: string }[] }
  expect(data.services[0].buildCommand).toContain('--only-binary=:all: -r requirements.lock')
})

test('uptime YAML parses and remote execution is manual and default off', () => {
  const data = yaml.load(readFileSync('../.github/workflows/uptime-smoke.yml', 'utf8')) as {
    on: { schedule?: unknown; workflow_dispatch: { inputs: { approved: { default: boolean } } } }
    jobs: { smoke: { if: string } }
  }
  expect(data.on.schedule).toBeUndefined()
  expect(data.on.workflow_dispatch.inputs.approved.default).toBe(false)
  expect(data.jobs.smoke.if).toContain("github.event_name == 'workflow_dispatch'")
  expect(data.jobs.smoke.if).toContain('inputs.approved == true')
})

test('the page is branded Twiggy Genie and serves real icons', async ({ page, request }) => {
  await page.goto('/')
  await expect(page).toHaveTitle('Twiggy Genie — You crave. Genie takes care.')
  await expect(page.locator('.brand-wordmark')).toHaveText('Twiggy Genie')
  await expect(page.locator('.footer-note')).toContainText('Twiggy Genie')
  await expect(page.locator('body')).not.toContainText('Twiggy +')
  for (const icon of await page.locator('link[rel*="icon"]').evaluateAll(nodes => nodes.map(node => node.getAttribute('href')!))) {
    const response = await request.get(icon)
    expect(response.headers()['content-type'], icon).toMatch(/^image\//)
  }
})
