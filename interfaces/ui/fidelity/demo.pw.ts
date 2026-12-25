import { expect, test, type Locator, type Page } from '@playwright/test'
import { openScreen } from './harness'

// T2205 (v14 §0.1 "End-to-end demo path"): the owner's demo walk on the MSW
// console. The console today answers from stateless generated examples, so
// this path cannot be walked; production adds a demo mode — opening the
// console with ?demo in the URL installs stateful MSW handlers for exactly
// this path, state lives in memory, survives in-app navigation, and a reload
// restarts the demo. The walk uses real clicks and typing only: it opens
// '/?demo#/home' once and then navigates by the sidebar, links and buttons,
// as a person does. No scenario, no goto after the first load.

const GOAL = 'Ship the export row-order fix behind a flag'
const QUESTION = 'Does the export contract include row order?'
const ANSWER = 'Not part of the contract'

test.describe.configure({ timeout: 240_000 })

/** An open decision row in the Inbox list, found by its visible title. */
function decisionRow(page: Page, title: string): Locator {
  return page.locator('[data-testid^="inbox-decision-row-"]').filter({ hasText: title })
}

/** The claims tile's fill percentage, the person's "how much is claimed" read. */
async function claimsPct(page: Page): Promise<number> {
  const bar = page.getByTestId('swarm-bound-claims').getByTestId('bound-bar')
  return Number(await bar.getAttribute('data-pct'))
}

// clause: CONSOLE-60
test('V:demo the owner walks the end-to-end demo path', async ({ page }) => {
  await openScreen(page, '/?demo#/home', { app: 'dashboard' })

  // 1) Home: switch the composer to "Swarm · goal", type a goal, Enter —
  // New work item opens on Swarm; Start swarm opens the new swarm's view.
  await page.getByTestId('home-run-pill').click()
  await expect(page.getByTestId('home-run-pill')).toContainText('Swarm · goal')
  await page.getByTestId('home-composer-input').fill(GOAL)
  await page.getByTestId('home-composer-input').press('Enter')
  await expect(page.getByTestId('new-work-modal')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByTestId('new-work-goal')).toHaveValue(GOAL)
  await expect(page.getByTestId('new-work-mode-swarm')).toHaveAttribute('aria-pressed', 'true')
  // a swarm needs at least one acceptance criterion, so the person types one
  await page.getByTestId('swarm-criterion-1').fill('Row order of the export is stable')
  await expect(page.getByTestId('new-work-submit')).toHaveText('Start swarm')
  await page.getByTestId('new-work-submit').click()

  // (1) the new swarm's run view opens with the typed goal as its title
  await expect(page.getByTestId('p7-run-view')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByTestId('swarm-goal')).toHaveText(GOAL)
  const runId = page.url().split('#')[1]?.split('/').pop() ?? ''
  expect(runId, 'the swarm opened its own run view').not.toBe('')

  // 2) Watch agents claim tasks on the swarm board.
  // (2) at least two tasks show a claimant, and the claims count rises
  await expect
    .poll(
      () =>
        page.locator('[data-testid^="swarm-task-"]').filter({ hasNotText: 'unclaimed' }).count(),
      { timeout: 60_000, intervals: [500, 1_000, 2_000, 5_000] },
    )
    .toBeGreaterThanOrEqual(2)
  const firstPct = await claimsPct(page)
  expect(firstPct, 'the claims tile is readable').not.toBeNaN()
  await expect
    .poll(() => claimsPct(page), {
      timeout: 60_000,
      intervals: [500, 1_000, 2_000, 5_000],
    })
    .toBeGreaterThan(firstPct)

  // 3) Task T4 is rejected because of builder-2's Brain edit → review it in
  // Brain → Revert this edit.
  // a few reads of the board later
  await expect(page.getByTestId('swarm-col-rejected').getByTestId('swarm-task-T4')).toBeVisible({
    timeout: 30_000,
  })
  const rejection = page.getByTestId('swarm-rejection-banner')
  await expect(rejection).toBeVisible()
  await expect(rejection).toContainText(/brain edit/i)
  await rejection.getByRole('link', { name: /Review the edit in Brain/ }).click()

  // (3) the Brain document opens, and after Revert the edit shows as reverted
  await expect(page.getByTestId('brain-edits-tab')).toBeVisible()
  const editRow = page.locator('[data-testid^="brain-edit-row-"]').filter({ hasText: 'builder-2' })
  await expect(editRow).toBeVisible()
  const docPath = (await editRow.getByTestId('edit-doc').innerText()).trim()
  expect(docPath, 'the edit names its document').not.toBe('')
  await page.getByTestId('brain-tab-documents').click()
  await page
    .locator('[data-testid^="brain-doc-"]')
    .filter({ hasText: docPath.split('/').pop() ?? docPath })
    .first()
    .click()
  await expect(page.getByTestId('brain-doc-title')).toBeVisible()
  await page.getByTestId('brain-tab-edits').click()
  await editRow.locator('[data-testid^="edit-revert-"]').click()
  const edits = page.getByTestId('brain-edits-tab')
  await expect(edits).toContainText('reverted v7', { timeout: 30_000 })
  await expect(edits.locator('[data-testid^="edit-revert-"]')).toHaveCount(0)

  // 4) Inbox → "Does the export contract include row order?" → "Not part of
  // the contract".
  await page.getByTestId('sidebar-nav-inbox').click()
  const questionRow = decisionRow(page, QUESTION)
  await expect(questionRow).toBeVisible({ timeout: 30_000 })
  await questionRow.click()
  await expect(page.getByTestId('decision-title')).toHaveText(QUESTION)
  await page.getByRole('button', { name: ANSWER }).click()
  // (4) the question leaves the open list once answered
  await expect.poll(() => decisionRow(page, QUESTION).count(), { timeout: 30_000 }).toBe(0)

  // 5) Work → Open swarm: the swarm reaches the merge gate → Approve merge.
  await page.getByTestId('sidebar-nav-work').click()
  await expect(
    page.locator('[data-testid="work-card-title"]').filter({ hasText: GOAL }),
  ).toBeVisible({ timeout: 30_000 })
  await page.getByTestId(`work-open-${runId}`).click()
  // (5) its view shows the merge gate, and after Approve merge the run is done
  await expect(page.getByTestId('swarm-goal')).toHaveText(GOAL)
  await expect(page.getByTestId('swarm-merge-gate-banner')).toBeVisible({ timeout: 30_000 })
  await page.getByTestId('swarm-approve-merge').click()
  await expect(page.getByTestId('swarm-merged-banner')).toBeVisible({ timeout: 30_000 })
  await expect(page.getByTestId('swarm-state')).toContainText(/merged|completed/)

  // 6) Lab → "Review in Inbox" → approve both finalists → Kroker writes hidden
  // scores: the two experiments become scored and show a hidden score.
  await page.getByTestId('sidebar-nav-lab').click()
  const banner = page.getByTestId('lab-finalist-banner')
  await expect(banner).toBeVisible({ timeout: 30_000 })
  await banner.getByRole('link', { name: /Review in Inbox/ }).click()
  // (6) both finalists wait on one decision; approving it is one click
  const openRows = page.locator('[data-testid^="inbox-decision-row-"]')
  await expect.poll(() => openRows.count(), { timeout: 30_000 }).toBe(1)
  await openRows.first().click()
  await page.getByRole('button', { name: 'Approve both' }).click()
  await expect.poll(() => openRows.count(), { timeout: 30_000 }).toBe(0)
  await page.getByTestId('sidebar-nav-lab').click()
  await expect(page.getByTestId('lab-finalist-banner')).toHaveCount(0)
  // after approving both, the experiments show as scored with a hidden score
  await expect
    .poll(
      async () => {
        const rows = page.locator('[data-testid^="lab-exp-row-"]')
        const total = await rows.count()
        let scored = 0
        for (let i = 0; i < total; i += 1) {
          const row = rows.nth(i)
          const id = (await row.getAttribute('data-testid'))?.replace('lab-exp-row-', '') ?? ''
          const hidden = (await page.getByTestId(`lab-hidden-${id}`).innerText()).trim()
          if (/^\d+\.\d{2}$/.test(hidden)) scored += 1
        }
        return scored
      },
      { timeout: 30_000 },
    )
    .toBeGreaterThanOrEqual(2)
})

test('V:demo without ?demo the Home screen does not offer the demo swarm', async ({ page }) => {
  // The mode is opt-in: without ?demo the demo handlers are not installed, so
  // the demo's swarm is never offered on Home.
  await openScreen(page, '/#/home', { app: 'dashboard' })
  await expect(page.getByTestId('home-composer')).toBeVisible()
  expect(
    await page.locator('[data-testid^="home-open-run-"]').filter({ hasText: GOAL }).count(),
  ).toBe(0)
  expect(
    await page.locator('[data-testid="home-swarm-summary"]').filter({ hasText: GOAL }).count(),
  ).toBe(0)
})
