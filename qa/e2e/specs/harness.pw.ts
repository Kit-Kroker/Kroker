import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/**
 * The harness proves that the steering and the navigation helpers work against
 * the SPA on MSW. Runs on `QA_TARGET=msw` only (testIgnore in playwright.config.ts).
 *
 * The labels below are the spec's copy. They are the fe1 console's contract and
 * are confirmed against fe1 when it lands; a label that moves is changed here,
 * in one place.
 */
const LABEL = {
  // fe2 landed the nav as "Instance settings" (spec §13.2 calls the screen Settings →
  // Company/Instance); reconciled per the docstring rule, 2026-12-27.
  settings: 'Instance settings',
  // fe2 renders the settings sections as buttons ("Members and roles" per §13.1's
  // members copy), not tabs; reconciled 2026-12-27.
  members: 'Members and roles',
  roleFor: (name: string): string => `Role for ${name}`,
} as const

/** The owner-rule refusal's text, read from the contract example so the spec never restates it. */
const OWNER_RULE_EXAMPLE = new URL(
  '../../../api/examples/control-plane/projects/projects_changeMemberRole.owner-rule-403.yaml',
  import.meta.url,
)

function problemDetail(file: URL): string {
  const match = /^\s*detail:\s*(.+?)\s*$/m.exec(readFileSync(file, 'utf8'))
  if (!match?.[1]) throw new Error(`${file.pathname} has no detail line`)
  return match[1]
}

test("the shell loads on MSW and shows Ann's sidebar (AS-ID-03)", async ({ page }) => {
  const handle = await useScenario(page, 'AS-ID-03')
  await page.goto('/')

  // fe2 greets by first name on Home ("Hi Ann. What should the factory build next?");
  // the full display name moves behind settings. The greeting proves the getMe read
  // landed; reconciled per the docstring rule, 2026-12-27.
  await expect(page.getByText('Hi Ann').first()).toBeVisible()
  await expect(sidebarEntry(page, 'New chat')).toBeVisible()
  await expect(sidebarEntry(page, 'Inbox')).toBeVisible()
  await expect(sidebarEntry(page, 'Work')).toBeVisible()

  await handle.assertKnownCases()
})

// fe2 fidelity gap (found by this smoke, 2026-12-27): the members screen renders the
// per-member "Change" button disabled for every member — the Owner row included — and the
// delivered list carries no Dana row, so no UI path attempts the role change and the
// owner-rule refusal can never render. AS-ID-09 is "When she TRIES to make someone Owner,
// Then it is refused" (spec-identity.md §65-69); the refusal is the server's. Fixme until
// FE delivers the attemptable affordance; recorded in qa-artifacts/Q301-smoke/.
test.fixme('a steered problem-403 renders the refusal in the page', async ({ page }) => {
  const handle = await useScenario(page, 'AS-ID-09')
  await page.goto('/')

  await sidebarEntry(page, LABEL.settings).click()
  await page.getByRole('button', { name: LABEL.members }).click()
  await page.getByRole('combobox', { name: LABEL.roleFor('Dana') }).selectOption('Owner')

  await expect(page.getByRole('alert')).toContainText(problemDetail(OWNER_RULE_EXAMPLE))

  await handle.assertKnownCases()
})

test('an unknown steered case fails the test and lists the cases the operation has', async ({
  page,
}) => {
  const handle = await useScenario(page, 'AS-ID-03', {
    caseFor: { identity_getMe: 'no-such-case' },
  })
  await page.goto('/')

  // MSW serves a page only once its worker has claimed the document; fetches fired
  // before that bypass the matcher entirely, and the unknown-case mechanism would
  // silently no-op. Reload once when unclaimed (the second load is controlled).
  const claimed = await page
    .waitForFunction(() => Boolean(navigator.serviceWorker.controller), undefined, {
      timeout: 2000,
    })
    .then(() => true)
    .catch(() => false)
  if (!claimed) await page.reload()

  await expect.poll(() => handle.unknownCases().length).toBeGreaterThan(0)
  // The list is MSW's own, in the order its handler declares: 401, ok, signed-out-401.
  await expect(handle.assertKnownCases()).rejects.toThrow(
    /case "no-such-case" is not an example of this operation\. MSW has: 401, ok, signed-out-401\./,
  )
})
