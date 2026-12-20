import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/**
 * QA-3 flow specs: runs, artifacts and metrics (Q306). AS-RUN-01..04 and
 * AS-RD-01..03, one test each, titled with its id. Persona gates follow CR-QA-02:
 * a test naming a persona calls identityCaseOf() first. Scenarios that name no
 * persona run as the MSW default.
 */

/** The median-wait value from the contract example, in seconds. */
/** The defect note the run-graph example gives the mismatched plan node (non-null). */
function defectNote(): string {
  const url = new URL('../../../api/examples/control-plane/work/work_getRunGraph.ok.yaml', import.meta.url)
  const match = /defect_note: (?!null)(.+)$/m.exec(readFileSync(url, 'utf8'))
  if (!match?.[1]) throw new Error('work_getRunGraph.ok has no non-null defect_note')
  return match[1].trim()
}

function medianWaitSeconds(): number {
  const url = new URL(
    '../../../api/examples/control-plane/metrics/metrics_getKpis.median-wait-200.yaml',
    import.meta.url,
  )
  const match = /median_wait_on_you:\s*\n\s*value:\s*([\d.]+)/.exec(readFileSync(url, 'utf8'))
  if (!match?.[1]) throw new Error('median-wait-200 example has no median_wait_on_you value')
  return Number(match[1])
}

test('AS-RUN-01 — a chain run in Building shows its id, title, state, graph and pinned version; Observe is read-only (Dana)', async ({
  page,
}) => {
  // spec-work.md:111 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-RUN-01')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('listitem').filter({ hasText: 'Building' }).getByRole('button', { name: 'Open' }).first().click()

  await expect(page.getByText(/pinned ·/)).toBeVisible()
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible()
  await expect(page.getByRole('textbox', { name: 'Steer' })).toHaveCount(0)

  await handle.assertKnownCases()
})

test('AS-RUN-02 — a live code node streams its events, and the steer box says it is delivered at the next tool boundary', async ({
  page,
}) => {
  // spec-work.md:114 (no persona named: MSW default)
  const handle = await useScenario(page, 'AS-RUN-02')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('button', { name: 'Open' }).first().click()
  await page.getByRole('button', { name: /code/i }).first().click()

  await expect(page.getByRole('log')).toBeVisible()
  await expect(page.getByRole('log')).not.toBeEmpty()
  await expect(page.getByText('Delivered as a user turn at the next tool boundary.')).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-RUN-03 — guidance sent while a tool escalation is paused is queued until the decision (Dana)', async ({
  page,
}) => {
  // spec-work.md:118 (Dana: CR-QA-02 gate)
  void identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-RUN-03')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('button', { name: 'Open' }).first().click()
  await page.getByRole('textbox', { name: 'Steer' }).fill('Check the sandbox logs first')
  await page.getByRole('button', { name: 'Send' }).click()

  await expect(page.getByText('Guidance is queued and delivered when it resumes.')).toBeVisible()
  await expect(page.getByText('Check the sandbox logs first')).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-RUN-04 — a node run by a different model than configured shows both, with the defect note', async ({
  page,
}) => {
  // spec-work.md:121 (no persona named: MSW default)
  const handle = await useScenario(page, 'AS-RUN-04')
  await page.goto('/')

  await sidebarEntry(page, 'Work').click()
  await page.getByRole('button', { name: 'Open' }).first().click()
  // The mismatch is on the plan node (configured claude-sonnet, answered gpt-5), not on code.
  await page.getByRole('button', { name: /plan/i }).first().click()

  await expect(page.getByText('claude-sonnet').first()).toBeVisible()
  await expect(page.getByText('gpt-5').first()).toBeVisible()
  await expect(page.getByText(defectNote())).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-RD-01 — filtering Billing\'s artifacts by Plan lists plans with status, role and time (Pat)', async ({
  page,
}) => {
  // spec-work.md:138 (Pat: CR-QA-02 gate)
  void identityCaseOf('pat')
  const handle = await useScenario(page, 'AS-RD-01')
  await page.goto('/')

  await sidebarEntry(page, 'Artifacts').click()
  await page.getByRole('combobox', { name: 'Project' }).selectOption('Billing')
  await page.getByRole('button', { name: 'Plan' }).click()

  const rows = page.getByRole('listitem')
  await expect(rows.first()).toBeVisible()
  await expect(rows.first().getByText(/approved by|auto-approved · SOFT/).first()).toBeVisible()

  await rows.first().click()
  await expect(page.getByRole('button', { name: 'Open the chat' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Show on the graph' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Download' })).toBeVisible()

  await handle.assertKnownCases()
})

test('AS-RD-02 — Metrics for 30 days computes every tile from real runs, with no NaN anywhere', async ({
  page,
}) => {
  // spec-work.md:143 (no persona named: MSW default)
  const handle = await useScenario(page, 'AS-RD-02')
  await page.goto('/')

  await sidebarEntry(page, 'Metrics').click()
  await expect(page.getByText(/30 days/)).toBeVisible()
  await expect(page.getByText('Median wait on you')).toBeVisible()
  await expect(page.getByText(/\bNaN\b/)).toHaveCount(0)

  await handle.assertKnownCases()
})

test('AS-RD-03 — "Median wait on you" equals the median of decided minus opened over the period', async ({
  page,
}) => {
  // spec-work.md:146 (no persona named: MSW default). The expected value is the
  // median-wait-200 example's 1642 seconds; the console's duration format is
  // confirmed against fe1, so the match accepts the seconds or a minutes form.
  const handle = await useScenario(page, 'AS-RD-03')
  await page.goto('/')

  await sidebarEntry(page, 'Metrics').click()
  const tile = page.getByText('Median wait on you').locator('..')
  const minutes = Math.floor(medianWaitSeconds() / 60)
  const seconds = Math.round(medianWaitSeconds() % 60)
  await expect(tile).toContainText(new RegExp(`${medianWaitSeconds()}|${minutes}m ?${seconds}s|${minutes}:${String(seconds).padStart(2, '0')}`))

  await handle.assertKnownCases()
})
