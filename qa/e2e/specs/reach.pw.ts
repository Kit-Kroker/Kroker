import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/** A YAML scalar as written in a contract example: strips the quotes and unescapes them. */
function yamlScalar(raw: string): string {
  const quoted = /^(['"])([\s\S]*)\1$/.exec(raw)
  if (!quoted) return raw
  const body = quoted[2] ?? ''
  return quoted[1] === "'" ? body.replace(/''/g, "'") : body
}

/**
 * Q309 — reach: automations and connections (what Kroker can touch, and who may bind it).
 * Source: .specify/specs/027-p7-console/spec-factory.md (AS-AUT-*) and spec.md (AS-CON-*), cited
 * per test.
 *
 * Persona precondition: identityCaseOf(key) before each persona-acting test (see
 * decisions.pw.ts for the frozen-surface gap).
 */

const CONTRACT = new URL('../../../api/examples/control-plane/automations/', import.meta.url)

/** The refusal text from a contract example, so the spec never restates it. */
function refusalDetail(file: string): string {
  const match = /^\s*detail:\s*(.+?)\s*$/m.exec(readFileSync(new URL(file, CONTRACT), 'utf8'))
  if (!match?.[1]) throw new Error(`${file} has no detail line`)
  return yamlScalar(match[1])
}

test('AS-AUT-01 a template makes an automation in Yours, in shadow, with its owners set', async ({
  page,
}) => {
  // spec-factory.md:107 — Tess creates one from the template "Triage new Sentry issues": it is in
  // Yours, in shadow, with trigger, action, run-as and budget owner set.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-AUT-01')
  await page.goto('/')
  await sidebarEntry(page, 'Automations').click()
  await page.getByRole('button', { name: 'Triage new Sentry issues' }).click()
  const yours = page.getByRole('region', { name: 'Yours' })
  await expect(yours).toContainText('Triage new Sentry issues')
  await expect(yours.getByText(/shadow/i).first()).toBeVisible()
  await expect(yours.getByText(/run as/i).first()).toBeVisible()
  await expect(yours.getByText(/budget owner/i).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-AUT-02 an automation whose tracker is not bound cannot go live, and the refusal names it', async ({
  page,
}) => {
  // spec-factory.md:110 — the trigger needs a tracker not bound to the project: Tess's attempt to
  // make it live is refused, naming the missing binding.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-AUT-02')
  await page.goto('/')
  await sidebarEntry(page, 'Automations').click()
  await page.getByRole('button', { name: 'Go live' }).click()
  await expect(page.getByRole('alert')).toContainText(
    refusalDetail('automations_goLive.missing-binding-422.yaml'),
  )
  await handle.assertKnownCases()
})

test('AS-AUT-04 Run now queues one run as the automation\'s identity, sourced to the automation', async ({
  page,
}) => {
  // spec-factory.md:116 — Dana presses Run now: one run is queued as the automation's run-as
  // identity, with the automation as its source. (The spec's AS-AUT-04 is this Run now scenario.
  // It has no shadow→live boundary; the brief's wording does not match the spec. See the report.)
  identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-AUT-04')
  await page.goto('/')
  await sidebarEntry(page, 'Automations').click()
  await page.getByRole('button', { name: 'Run now' }).click()
  await expect(page.getByRole('status')).toContainText(/queued/i)
  await expect(page.getByText(/source: automation/i).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-CON-01 connecting GitHub shows its scopes, egress host and audit entry before Connect', async ({
  page,
}) => {
  // spec-factory.md:122 — Olga connects GitHub: the review shows scopes, the egress host it adds and
  // that an audit entry will be written; after Connect the card shows status, detail, who
  // connected it and the projects using it.
  identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-CON-01')
  await page.goto('/')
  await sidebarEntry(page, 'Connections').click()
  await page.getByRole('button', { name: 'Connect GitHub' }).click()
  const review = page.getByRole('dialog', { name: /GitHub/i })
  await expect(review.getByText(/scopes/i)).toBeVisible()
  await expect(review.getByText(/egress/i)).toBeVisible()
  await expect(review.getByText(/audit entry/i)).toBeVisible()
  await review.getByRole('button', { name: 'Connect' }).click()
  const card = page.getByRole('region', { name: /GitHub/i })
  await expect(card).toContainText(/connected/i)
  await expect(card).toContainText('Olga')
  await expect(card.getByText(/projects/i).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-CON-02 Tess binds repositories and a channel to Billing but cannot connect an integration', async ({
  page,
}) => {
  // spec-factory.md:126 — Tess binds two repositories and a Slack channel to Billing: they show under
  // Connected resources, and Tess cannot connect a new integration (owners connect, leads bind).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-CON-02')
  await page.goto('/')
  await sidebarEntry(page, 'Connections').click()
  // Three bindings: two repositories and a channel. Each bind removes its own button, so the
  // first remaining one is the next resource.
  const bind = page.getByRole('button', { name: 'Bind to Billing' }).first()
  await bind.click()
  await bind.click()
  await bind.click()
  const connected = page.getByRole('region', { name: 'Connected resources' })
  await expect(connected).toBeVisible()
  await expect(connected.getByRole('listitem')).toHaveCount(3)
  await expect(page.getByRole('button', { name: /^Connect / })).toHaveCount(0)
  await handle.assertKnownCases()
})

test('AS-CON-04 an added model key is stored, not shown, and masked afterwards', async ({ page }) => {
  // spec-factory.md:133 — Olga adds an Anthropic key: the value is stored in the data plane, the
  // control plane keeps only its reference and metadata, and the key is shown masked afterwards.
  // The data-plane storage is not visible from the console; the console-side half is bound here.
  identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-CON-04')
  await page.goto('/')
  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Models and keys' }).click()
  await page.getByRole('button', { name: 'Add a key' }).click()
  await page.getByRole('textbox', { name: 'Anthropic key' }).fill('sk-test-key-not-real')
  await page.getByRole('button', { name: 'Save key' }).click()
  await expect(page.getByText('sk-test-key-not-real')).toHaveCount(0)
  await expect(page.getByText(/••••|\*\*\*\*/).first()).toBeVisible()
  await handle.assertKnownCases()
})
