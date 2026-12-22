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
