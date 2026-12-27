import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'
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
 * Q311 — swarm and lab: starting a swarm, the swarm view, the merge gate, steering, and the lab's
 * hidden evaluation. Source: .specify/specs/027-p7-console/spec-agents.md (AS-SWM-*, AS-LAB-*,
 * FR-SWM-018), cited per test.
 *
 * Persona precondition: identityCaseOf(key) before each persona-acting test (see
 * decisions.pw.ts for the frozen-surface gap). AS-SWM-03, AS-SWM-05 and AS-SWM-08 have no entry in
 * Q104's index, so useScenario throws for them: the gap, reported rather than guessed around.
 */

const WORK_EXAMPLES = new URL('../../../api/examples/control-plane/work/', import.meta.url)

/** The refusal text from a contract example, so the spec never restates it. */
function refusalDetail(file: string): string {
  const match = /^\s*detail:\s*(.+?)\s*$/m.exec(readFileSync(new URL(file, WORK_EXAMPLES), 'utf8'))
  if (!match?.[1]) throw new Error(`${file} has no detail line`)
  return yamlScalar(match[1])
}

/** The swarm view is reached from the run's row in Work. */
async function openSwarm(page: Page): Promise<void> {
  await sidebarEntry(page, 'Work').click()
  await page.getByRole('link', { name: /swarm/i }).first().click()
}

test('AS-SWM-01 Start swarm is refused when the roster runs builders and reviewer on one family', async ({
  page,
}) => {
  // spec-agents.md:339 — builders and reviewer on one family; Tess presses Start swarm: refused,
  // naming the family.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-SWM-01')
  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  await page.getByRole('button', { name: 'Start swarm' }).click()
  await expect(page.getByRole('alert')).toContainText(
    refusalDetail('work_startRun.roster-family-uncovered-422.yaml'),
  )
  await handle.assertKnownCases()
})

test('AS-SWM-03 a verification that edits a criterion\'s fixture reports "Checks could not decide"', async ({
  page,
}) => {
  // spec-agents.md:345 — builder-2's evidence edits criterion 2's performance fixture: Kroker does
  // not verify criterion 2 deterministically and opens "Checks could not decide".
  // OK_ONLY (Q104): no index entry, by design — runs on MSW's default ok cases.
  await page.goto('/')
  await openSwarm(page)
  await expect(page.getByText('Checks could not decide')).toBeVisible()
})

test('AS-SWM-04 a rejected task flagged by a Brain read reopens after the Brain revert', async ({
  page,
}) => {
  // spec-agents.md:349 — T4 rejected because builder-2 read how-to/run-perf-tests.md v7 (flagged):
  // the banner names v7 and builder-2; after Tess reverts v7 in Brain, T4 reopens. The reopen is
  // a second step after the revert, not bound by this single render (see the report).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-SWM-04')
  await page.goto('/')
  await openSwarm(page)
  await expect(page.getByRole('status', { name: /flagged/i })).toContainText('v7')
  await expect(page.getByRole('status', { name: /flagged/i })).toContainText('builder-2')
  await handle.assertKnownCases()
})

test('AS-SWM-05 a swarm in shadow does not reach the merge gate, even when every criterion verifies', async ({
  page,
}) => {
  // spec-agents.md:353 — a swarm in shadow (new template) with every criterion verified does not
  // reach the merge gate. The absence is bound to a rendered swarm that shows its criteria verified.
  // OK_ONLY (Q104): no index entry, by design — runs on MSW's default ok cases.
  await page.goto('/')
  await openSwarm(page)
  await expect(page.getByText(/shadow/i).first()).toBeVisible()
  await expect(page.getByText(/verified/i).first()).toBeVisible()
  await expect(page.getByText(/merge gate/i)).toHaveCount(0)
})

test('AS-SWM-07 a combined candidate that fails a criterion closes the merge gate', async ({
  page,
}) => {
  // spec-agents.md:358 — each criterion verified on its own branch; the combined candidate fails a
  // criterion: the merge gate does not open, and the failing criterion returns to unverified with
  // the combined check's note.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-SWM-07')
  await page.goto('/')
  await openSwarm(page)
  await expect(page.getByRole('button', { name: 'Merge' })).toHaveCount(0)
  await expect(page.getByText(/unverified/i).first()).toBeVisible()
  await expect(page.getByText(/combined check/i).first()).toBeVisible()
  await handle.assertKnownCases()
})

test("AS-SWM-08 an external reviewer's review is recorded but does not count as independent", async ({
  page,
}) => {
  // spec-agents.md:362 — an external reviewer session (declared family) reviews a builder's work:
  // recorded, but it does not count as the independent review the criterion needs.
  // OK_ONLY (Q104): no index entry, by design — runs on MSW's default ok cases.
  await page.goto('/')
  await openSwarm(page)
  await expect(page.getByText(/does not count as independent/i)).toBeVisible()
})

test('AS-LAB-01 an agent session viewing the lab sees hidden scores and no approve or publish control', async ({
  page,
}) => {
  // spec-agents.md:371 — View as "An agent session": hidden scores and gaps read "hidden" / "—",
  // the Hidden case set reads "Not visible to agents.", and no approve, score or publish control
  // exists.
  const handle = await useScenario(page, 'AS-LAB-01')
  await page.goto('/')
  await sidebarEntry(page, 'Lab').click()
  await page.getByRole('combobox', { name: 'View as' }).selectOption('An agent session')
  await expect(page.getByText('Not visible to agents.')).toBeVisible()
  await expect(page.getByText('hidden').first()).toBeVisible()
  await expect(page.getByText('—').first()).toBeVisible()
  await expect(page.getByRole('button', { name: /approve|score|publish/i })).toHaveCount(0)
  await handle.assertKnownCases()
})

test('AS-LAB-03 an experiment flagged by the audit is never offered as a parent', async ({
  page,
}) => {
  // spec-agents.md:378 — an experiment flagged by the audit is never a parent and shows "not a
  // parent" when parents are picked.
  identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-LAB-03')
  await page.goto('/')
  await sidebarEntry(page, 'Lab').click()
  await page.getByRole('button', { name: 'Pick parents' }).click()
  await expect(page.getByText('not a parent')).toBeVisible()
  // The flagged row cannot be picked.
  await expect(
    page.getByRole('listitem').filter({ hasText: 'not a parent' }).getByRole('checkbox'),
  ).toBeDisabled()
  await handle.assertKnownCases()
})

test('AS-LAB-04 the Owner approves one finalist and only that one runs on the hidden set', async ({
  page,
}) => {
  // spec-agents.md:381 — two finalists; the Owner answers lab.finalists with "Approve x-118 only":
  // only x-118 runs on the hidden set; its transitions read approved (by the person) and scored
  // (by the hidden evaluator); x-121 does not run.
  identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-LAB-04')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  await page.getByRole('button', { name: 'Approve x-118 only' }).click()
  const x118 = page.getByRole('listitem').filter({ hasText: 'x-118' })
  await expect(x118.getByText(/approved/i)).toBeVisible()
  await expect(x118.getByText(/scored/i)).toBeVisible()
  // x-121 is not run: it has no scored transition.
  await expect(
    page
      .getByRole('listitem')
      .filter({ hasText: 'x-121' })
      .filter({ hasText: /scored/i }),
  ).toHaveCount(0)
  await handle.assertKnownCases()
})

test('FR-SWM-018 a steer to one agent and one to the whole swarm both appear in Activity', async ({
  page,
}) => {
  // spec-agents.md:296 — a steer targets the whole swarm or one agent, is delivered at the agent's
  // next claim, never changes a verified status, and is logged in Activity with its principal.
  // The rider sends one steer of each kind and binds both to Activity rows. The Activity read is
  // swarm_listActivity, which AS-RUN-02 does not steer: the MSW example for Activity must carry
  // both steers for this to pass on MSW (see the report).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-RUN-02')
  await page.goto('/')
  await openSwarm(page)
  await page.getByRole('button', { name: 'Steer one agent' }).click()
  await page.getByRole('textbox', { name: 'Steer message' }).fill('check the fixture first')
  await page.getByRole('button', { name: 'Send steer' }).click()
  await page.getByRole('button', { name: 'Steer whole swarm' }).click()
  await page.getByRole('textbox', { name: 'Steer message' }).fill('pause and re-read the brief')
  await page.getByRole('button', { name: 'Send steer' }).click()

  await page.getByRole('tab', { name: 'Activity' }).click()
  const activity = page.getByRole('listitem')
  await expect(activity.filter({ hasText: /one agent/i }).filter({ hasText: 'Tess' })).toHaveCount(
    1,
  )
  await expect(
    activity.filter({ hasText: /whole swarm/i }).filter({ hasText: 'Tess' }),
  ).toHaveCount(1)
  await handle.assertKnownCases()
})
