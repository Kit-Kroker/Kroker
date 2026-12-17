import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { PERSONAS } from '../support/personas'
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
  settings: 'Settings',
  membersTab: 'Members',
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

test('the shell loads on MSW and shows Ann\'s sidebar (AS-ID-03)', async ({ page }) => {
  const handle = await useScenario(page, 'AS-ID-03')
  await page.goto('/')

  await expect(page.getByText(PERSONAS.ann.displayName).first()).toBeVisible()
  await expect(sidebarEntry(page, 'New chat')).toBeVisible()
  await expect(sidebarEntry(page, 'Inbox')).toBeVisible()
  await expect(sidebarEntry(page, 'Work')).toBeVisible()

  await handle.assertKnownCases()
})

test('a steered problem-403 renders the refusal in the page', async ({ page }) => {
  const handle = await useScenario(page, 'AS-ID-09')
  await page.goto('/')

  await sidebarEntry(page, LABEL.settings).click()
  await page.getByRole('tab', { name: LABEL.membersTab }).click()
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

  await expect.poll(() => handle.unknownCases().length).toBeGreaterThan(0)
  // The list is MSW's own, in the order its handler declares: 401, ok, signed-out-401.
  await expect(handle.assertKnownCases()).rejects.toThrow(
    /case "no-such-case" is not an example of this operation\. MSW has: 401, ok, signed-out-401\./,
  )
})
