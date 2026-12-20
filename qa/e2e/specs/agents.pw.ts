import { expect, test, type Page } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/**
 * Q310 — agents: the agent gateway connection and the Brain (documents, reverts, spaces, merges).
 * Source: .specify/specs/027-p7-console/spec-agents.md (cited per test).
 *
 * Persona precondition: identityCaseOf(key) before each persona-acting test (see
 * decisions.pw.ts for the frozen-surface gap). AS-BRN-06 names no persona, so it has none.
 */

/** The document list and its version history live under Brain; the document is opened by name. */
async function openDocument(page: Page, name: string): Promise<void> {
  await sidebarEntry(page, 'Brain').click()
  await page.getByRole('link', { name }).click()
}

/** The History panel's version rows, for the document open on the page. */
function historyRows(page: Page) {
  return page.getByRole('listitem')
}

test('AS-GW-01 creating an agent connection shows a waiting session with its locked role and a command', async ({
  page,
}) => {
  // spec-agents.md:26 — Dana picks Claude Code on behalf of "Me", role builder; the session
  // "waiting for the first call" appears with role builder locked, the command to paste, the
  // builder tools one per line, and the line "Never available to agents: score · approve · verify ·
  // registry write · hidden set · lab rules write".
  identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-GW-01')
  await page.goto('/')
  await sidebarEntry(page, 'Agent access').click()
  await page.getByRole('button', { name: 'Connect your agent' }).click()
  await page.getByRole('radio', { name: 'Claude Code' }).check()
  const role = page.getByRole('combobox', { name: 'Role' })
  await role.selectOption('builder')
  await page.getByRole('button', { name: 'Create connection' }).click()
  await expect(page.getByText('waiting for the first call')).toBeVisible()
  // The role is locked once the connection exists.
  await expect(role).toBeDisabled()
  await expect(page.getByText(/Never available to agents/)).toContainText('approve')
  await handle.assertKnownCases()
})

test('AS-BRN-01 reverting one edit adds a version that undoes only that edit', async ({ page }) => {
  // spec-agents.md:139 — builder-2 edits how-to/run-perf-tests.md (v6 → v7), a person edits it
  // (v8); Tess presses "Revert this edit" on v7: a new version v9 undoes only v7's change, v8's
  // change stays, and history shows v6…v9 with v7 marked reverted. The content half (v8's text
  // survives) needs the document body, checked here as history only (see the report).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-BRN-01')
  await page.goto('/')
  await openDocument(page, 'how-to/run-perf-tests.md')
  await page.getByRole('button', { name: 'History' }).click()
  await historyRows(page).filter({ hasText: 'v7' }).getByRole('button', { name: 'Revert this edit' }).click()
  await expect(page.getByText('v9')).toBeVisible()
  await expect(historyRows(page).filter({ hasText: 'v7' })).toContainText(/reverted/i)
  // v6 through v9 are all listed, so the revert did not rewrite history.
  await expect(historyRows(page).filter({ hasText: /v[6-9]/ })).toHaveCount(4)
  await handle.assertKnownCases()
})

test('AS-BRN-02 reverting everything by one agent reverts each of its edits and keeps the rest', async ({
  page,
}) => {
  // spec-agents.md:143 — builder-2 made edits in three documents; Tess presses "Revert everything by
  // builder-2": each of those edits is reverted by a new version, and every other author's edits
  // stay. The bind is in one document's history: builder-2's version is reverted, and the other
  // author's version is not (the second author is the edit that must survive the revert).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-BRN-02')
  await page.goto('/')
  await sidebarEntry(page, 'Brain').click()
  await page.getByRole('button', { name: 'Revert everything by builder-2' }).click()
  await expect(page.getByRole('status')).toContainText(/reverted/i)

  await openDocument(page, 'how-to/run-perf-tests.md')
  await page.getByRole('button', { name: 'History' }).click()
  await expect(historyRows(page).filter({ hasText: 'builder-2' }).filter({ hasText: /reverted/i }))
    .not.toHaveCount(0)
  const otherAuthors = historyRows(page).filter({ hasNotText: 'builder-2' })
  await expect(otherAuthors).not.toHaveCount(0)
  await expect(otherAuthors.filter({ hasText: /reverted/i })).toHaveCount(0)
  await handle.assertKnownCases()
})

test('AS-BRN-03 a non-Owner sees "Ask the Owner to revert" on an agent edit in Decisions, and it asks', async ({
  page,
}) => {
  // spec-agents.md:147 — an agent edit in the protected Decisions space: Tess (not Owner) sees the
  // button "Ask the Owner to revert", and pressing it opens brain.revert_protected for the Owner.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-BRN-03')
  await page.goto('/')
  await openDocument(page, 'Decisions')
  await page.getByRole('button', { name: 'Ask the Owner to revert' }).click()
  await expect(page.getByRole('status')).toContainText(/Owner/)
  await handle.assertKnownCases()
})

test('AS-BRN-06 a space at 81% of its cap shows the waiting colour in the Spaces list', async ({
  page,
}) => {
  // spec-agents.md:159 — a space at 81% of its storage cap: its bar shows the waiting colour.
  // No persona: the Given names none. The bar's value is bound; the waiting colour is a visual
  // token the spec does not name in text, so the colour itself is not decidable here (see report).
  const handle = await useScenario(page, 'AS-BRN-06')
  await page.goto('/')
  await sidebarEntry(page, 'Brain').click()
  await page.getByRole('button', { name: 'Spaces' }).click()
  await expect(page.getByRole('progressbar', { name: /storage/i }).first()).toHaveAttribute(
    'aria-valuenow',
    '81',
  )
  await handle.assertKnownCases()
})

test('AS-BRN-07 two concurrent edits of one document both land, as versions when they conflict', async ({
  browser,
}) => {
  // spec-agents.md:161 — two concurrent edits of one document: both are written; they merge, or if
  // they conflict both become versions and each is revertible. Either branch passes: a merged
  // body holds both edits, or history holds at least two revertible versions.
  identityCaseOf('tess')
  const first = await browser.newPage()
  const second = await browser.newPage()
  try {
    const handleFirst = await useScenario(first, 'AS-BRN-07')
    const handleSecond = await useScenario(second, 'AS-BRN-07')
    await Promise.all([first.goto('/'), second.goto('/')])
    await Promise.all([
      openDocument(first, 'how-to/run-perf-tests.md'),
      openDocument(second, 'how-to/run-perf-tests.md'),
    ])
    await first.getByRole('textbox', { name: 'Document body' }).fill('first edit')
    await second.getByRole('textbox', { name: 'Document body' }).fill('second edit')
    await Promise.all([
      first.getByRole('button', { name: 'Save' }).click(),
      second.getByRole('button', { name: 'Save' }).click(),
    ])

    await first.reload()
    await openDocument(first, 'how-to/run-perf-tests.md')
    const body = first.getByRole('textbox', { name: 'Document body' })
    await first.getByRole('button', { name: 'History' }).click()
    const revertable = await first.getByRole('button', { name: 'Revert this edit' }).count()
    const bodyText = await body.inputValue()
    const merged = bodyText.includes('first edit') && bodyText.includes('second edit')
    expect(merged || revertable >= 2).toBe(true)

    await handleFirst.assertKnownCases()
    await handleSecond.assertKnownCases()
  } finally {
    await first.close()
    await second.close()
  }
})
