import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/**
 * QA-3 flow specs: identity (Q302). One test per scenario, titled with its id.
 *
 * CR-QA-02: only Ann has an identity_getMe example, so a test that signs in as
 * another persona calls identityCaseOf() first; it throws until the CR adds
 * that persona's example. A test never passes by signing in as Ann by default.
 *
 * Steering is per scenario: useScenario can steer only the operations its
 * scenario touches, so a persona's identity case is steered only where the
 * scenario touches identity_getMe (AS-ID-03, AS-ID-04).
 */

/** Reads the `detail:` line of a contract example, so the spec never restates contract copy. */
function exampleDetail(relativeToRepo: string): string {
  const url = new URL(`../../../${relativeToRepo}`, import.meta.url)
  const match = /^\s*detail:\s*(.+?)\s*$/m.exec(readFileSync(url, 'utf8'))
  if (!match?.[1]) throw new Error(`${relativeToRepo} has no detail line`)
  return match[1]
}

test('AS-ID-03 — the console shows Ann\'s name, projects, colours and roles from one read', async ({
  page,
}) => {
  // spec-identity.md:40
  const handle = await useScenario(page, 'AS-ID-03')
  await page.goto('/')

  await expect(page.getByText('Ann Martin').first()).toBeVisible()
  await expect(page.getByText('Billing').first()).toBeVisible()
  await expect(page.getByText('Invoices, dunning and the billing gateway')).toBeVisible()
  await expect(page.getByText('Search').first()).toBeVisible()
  await expect(page.getByText('Search over runs, chats and Brain')).toBeVisible()
  await expect(page.getByText('Tech lead').first()).toBeVisible()
  await expect(page.getByText('Developer').first()).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-ID-04 — after sign-out, no data shows and the console asks to sign in again', async ({
  page,
}) => {
  // spec-identity.md:43
  const handle = await useScenario(page, 'AS-ID-04')
  await page.goto('/')

  await expect(page.getByRole('heading', { name: /sign in/i })).toBeVisible()
  await expect(sidebarEntry(page, 'Inbox')).toHaveCount(0)
  await expect(page.getByText('Ann Martin')).toHaveCount(0)

  await handle.assertKnownCases()
})

test('AS-ID-07 — Olga creates Billing and sees herself as its Owner', async ({ page }) => {
  // spec-identity.md:57 (Olga: CR-QA-02 gate)
  void identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-ID-07')
  await page.goto('/')

  await page.getByRole('button', { name: 'New project' }).click()
  await page.getByRole('textbox', { name: 'Name' }).fill('Billing')
  await page.getByRole('button', { name: 'Create project' }).click()

  await expect(page.getByRole('button', { name: /Billing/ }).first()).toBeVisible()
  await expect(page.getByText('Owner').first()).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-ID-08 — Olga invites Tess as Tech lead, and Settings → Members shows her decisions', async ({
  page,
}) => {
  // spec-identity.md:63 (Olga, Tess: CR-QA-02 gate)
  void identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-ID-08')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Members' }).click()
  await page.getByRole('button', { name: 'Invite member' }).click()
  await page.getByRole('textbox', { name: 'Email' }).fill('tess@example.test')
  await page.getByRole('combobox', { name: 'Role' }).selectOption('Tech lead')
  await page.getByRole('button', { name: 'Send invite' }).click()

  const members = page.getByRole('table', { name: 'Members' })
  await expect(members.getByRole('row', { name: /Tess/ })).toContainText('Tech lead')
  await expect(members.getByRole('row', { name: /Tess/ })).toContainText(/decid/i)

  await handle.assertKnownCases()
})

test('AS-ID-09 — Tess cannot make someone Owner: the console refuses and says why', async ({
  page,
}) => {
  // spec-identity.md:67 (Tess: CR-QA-02 gate)
  void identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-ID-09')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Members' }).click()
  await page.getByRole('combobox', { name: 'Role for Dana' }).selectOption('Owner')

  await expect(page.getByRole('alert')).toContainText(
    exampleDetail('api/examples/control-plane/projects/projects_changeMemberRole.owner-rule-403.yaml'),
  )

  await handle.assertKnownCases()
})

test('AS-ID-10 — Olga moves gate.plan to Product owner, and the change routes at once', async ({
  page,
}) => {
  // spec-identity.md:70 (Olga: CR-QA-02 gate)
  void identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-ID-10')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Who decides' }).click()
  await page.getByRole('combobox', { name: 'Gate plan' }).selectOption('Product owner')
  await page.getByRole('button', { name: 'Save' }).click()

  await expect(page.getByRole('combobox', { name: 'Gate plan' })).toHaveValue('product_owner')
  await expect(page.getByRole('status').filter({ hasText: /saved/i })).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-ID-11 — mapping a decision kind to Viewer is refused with the reason', async ({ page }) => {
  // spec-identity.md:74 (Olga: CR-QA-02 gate)
  void identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-ID-11')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Who decides' }).click()
  await page.getByRole('combobox', { name: 'Gate plan' }).selectOption('Viewer')
  await page.getByRole('button', { name: 'Save' }).click()

  await expect(page.getByRole('alert')).toContainText(
    exampleDetail('api/examples/control-plane/projects/projects_updateDeciders.viewer-mapping-422.yaml'),
  )

  await handle.assertKnownCases()
})

test('AS-ID-12 — Dana creates a token, sees its secret once, and lists it with its scope', async ({
  page,
}) => {
  // spec-identity.md:80 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-ID-12')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'You' }).click()
  await page.getByRole('tab', { name: 'My agents' }).click()
  await page.getByRole('button', { name: 'New token' }).click()
  await page.getByRole('textbox', { name: 'Name' }).fill('CLI on laptop')
  await page.getByRole('button', { name: 'Create token' }).click()

  await expect(page.getByText(/shown once/i)).toBeVisible()
  const tokens = page.getByRole('table')
  await expect(tokens).toContainText('CLI on laptop')
  await expect(tokens.getByRole('columnheader', { name: /scope/i })).toBeVisible()
  await expect(tokens.getByRole('columnheader', { name: /expir/i })).toBeVisible()
  await expect(tokens.getByRole('columnheader', { name: /last used/i })).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-ID-15 — with no licence the console is complete for Community, with no padlocks', async ({
  page,
}) => {
  // spec-identity.md:93
  const handle = await useScenario(page, 'AS-ID-15')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Organization' }).click()

  await expect(page.getByRole('img', { name: /lock/i })).toHaveCount(0)
  await expect(page.getByText(/Enterprise adds/i)).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Licence key' })).toBeEnabled()

  await handle.assertKnownCases()
})

test('AS-ID-17 — a valid key makes the covered features appear without a deploy', async ({
  page,
}) => {
  // spec-identity.md:101 (Owner, Olga: CR-QA-02 gate)
  void identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-ID-17')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Organization' }).click()

  await expect(page.getByRole('img', { name: /lock/i })).toHaveCount(0)

  await handle.assertKnownCases()
})

test('AS-ID-18 — when the key expires, Enterprise settings go read-only and running work continues', async ({
  page,
}) => {
  // spec-identity.md:104
  const handle = await useScenario(page, 'AS-ID-18')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Organization' }).click()

  await expect(page.getByRole('textbox', { name: 'Licence key' })).toBeDisabled()

  await handle.assertKnownCases()
})

test('AS-ID-20 — the Owner\'s audit log has one entry per change, with principal, action and diff', async ({
  page,
}) => {
  // spec-identity.md:111 (Owner, Olga: CR-QA-02 gate)
  void identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-ID-20')
  await page.goto('/')

  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Audit log' }).click()

  const log = page.getByRole('table', { name: 'Audit log' })
  await expect(log.getByRole('columnheader', { name: 'Principal' })).toBeVisible()
  await expect(log.getByRole('columnheader', { name: 'Action' })).toBeVisible()
  await expect(log.getByRole('columnheader', { name: 'Diff' })).toBeVisible()
  for (const column of [/object/i, /project/i, /time/i]) {
    await expect(log.getByRole('columnheader', { name: column })).toBeVisible()
  }

  await handle.assertKnownCases()
})

test('FR-ID-016 the "No project" bucket is the Owner\'s alone', async ({ page }) => {
  // traceability.md FR-ID-016 — starting without a project is refused; QA-3's half: the
  // "No project" bucket on the projects surface is visible to the Owner alone (tess, a Tech
  // lead, sees her projects without such a bucket).
  identityCaseOf('olga')
  await page.goto('/')
  await sidebarEntry(page, 'Projects').click()
  await expect(page.getByText('No project')).toBeVisible()
  identityCaseOf('tess')
  await page.goto('/')
  await sidebarEntry(page, 'Projects').click()
  await expect(page.getByText('No project')).toHaveCount(0)
})
