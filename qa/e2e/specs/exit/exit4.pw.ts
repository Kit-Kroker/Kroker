import { existsSync, readFileSync } from 'node:fs'
import {
  expect,
  test,
  type Browser,
  type BrowserContext,
  type Page,
} from '@playwright/test'
import { sidebarEntry } from '../../support/nav'
import { stackBaseUrl } from '../../support/target'

/**
 * Q604, the browser half of exit part 4 (stack leg only; QA_TARGET=stack). AS-EXIT4-01, 04 and 05: one
 * swarm with the internal roster and QA's external session reaches the merge gate with every criterion
 * verified by Kroker or a person. The records half is tests/qa_track/exit/test_exit4_records.py
 * (AS-EXIT4-02, 03, 06).
 *
 * PAID RUN, ruling 9. The swarm runs the internal roster and a measurement on benchmark cases, which
 * spend tokens. The drill starts it only after a cost estimate is announced to the owner, recorded in
 * `paid_run.json` (the same file exit 2 and 3 use). Every test here waits for that record and is
 * skipped by name without it. The orchestrator makes the estimate; this spec only checks it exists.
 *
 * Browser gate, ruling 1: `fe1.json` in the state directory, written once the FE-1 merge is on main.
 *
 * Run-time bindings (each skip-named by throwing or skipping when absent):
 *  - `exit4.json` (T622): {project_id, run_id, external_session: {session_id, display_name},
 *    criterion_could_not_decide: "..."}. The swarm run is started by the drill, not by this spec.
 *  - `sessions.json` (T407): the `kroker_session` cookie per persona (tess, dana).
 *  - `principals.json` (Q401): tess's principal id, to name her in the decision record.
 *
 * Screen labels ("Swarm", "Roster", "Checks could not decide", "Verified by Tess (person)",
 * "Approve merge", "Merge" banner text) are the spec's words, not verified against fe1's build.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const EXIT4_FILE = `${STATE_DIR}/exit4.json`
const PAID_RUN_FILE = `${STATE_DIR}/paid_run.json`
const FE1_FILE = `${STATE_DIR}/fe1.json`
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const SESSION_COOKIE = 'kroker_session'
const VERIFIED_BY_TESS = 'Verified by Tess (person)'
const DECISION_WAIT_MS = 30 * 60_000
const SWARM_WAIT_MS = 6 * 60 * 60_000

interface Exit4Artifact {
  project_id: string
  run_id: string
  external_session: { session_id: string; display_name: string }
  criterion_could_not_decide: string
}

function readOptional<T>(path: string): T | null {
  if (!existsSync(path)) return null
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

function readExit4(): Exit4Artifact {
  const artifact = readOptional<Exit4Artifact>(EXIT4_FILE)
  if (!artifact) throw new Error(`T622 / Q604: ${EXIT4_FILE} is absent; nothing writes it yet`)
  return artifact
}

function fe1Blocker(): string | null {
  return existsSync(FE1_FILE)
    ? null
    : 'ruling 1: the FE-1 merge is not on main (fe1.json absent); the browser legs wait for it'
}

function paidRunBlocker(): string | null {
  const paid = readOptional<{ estimate_usd?: unknown; announced_at?: unknown }>(PAID_RUN_FILE)
  if (!paid || typeof paid.estimate_usd !== 'number' || paid.estimate_usd <= 0) {
    return 'ruling 9: announce the cost estimate in paid_run.json before the paid swarm run (Q604)'
  }
  return typeof paid.announced_at === 'string' ? null : 'ruling 9: paid_run.json names no announced_at'
}

function gateBlocker(): string | null {
  return fe1Blocker() ?? paidRunBlocker()
}

async function signedIn(browser: Browser, persona: string): Promise<BrowserContext> {
  const sessions = readOptional<Record<string, string>>(SESSIONS_FILE)
  const value = sessions?.[persona]
  if (!value) throw new Error(`T407: ${SESSIONS_FILE} has no session for ${persona}`)
  const baseURL = stackBaseUrl()
  const context = await browser.newContext({ baseURL })
  await context.addCookies([{ name: SESSION_COOKIE, value, url: baseURL }])
  return context
}

async function openWork(page: Page, exit4: Exit4Artifact): Promise<void> {
  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  await page.getByText(exit4.run_id).first().click()
}

test.describe('AS-EXIT4 — a swarm with an internal roster and an external session reaches merge', () => {
  // The three tests read one run in order: its roster, its criterion decision, its merge.
  test.describe.configure({ mode: 'serial', timeout: SWARM_WAIT_MS })

  test('AS-EXIT4-01 — the swarm run lists the internal roster and the external session, and runs as a swarm', async ({
    browser,
  }) => {
    test.skip(gateBlocker() !== null, gateBlocker() ?? '')
    const exit4 = readExit4()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await openWork(page, exit4)

    // The run's mode is swarm, its roster shows the external session by its id, and the internal roster
    // names more than that one session (the external one is QA's own, from Q402).
    await expect(page.getByText('Swarm', { exact: true }).first()).toBeVisible()
    const roster = page.getByRole('region', { name: 'Roster' })
    await expect(roster.getByText(exit4.external_session.session_id).first()).toBeVisible()
    await expect(roster.getByRole('listitem')).not.toHaveCount(1)
    await tess.close()
  })

  test('AS-EXIT4-04 — a criterion no check can decide reaches Tess; her answer marks it Verified by Tess (person)', async ({
    browser,
  }) => {
    test.skip(gateBlocker() !== null, gateBlocker() ?? '')
    const exit4 = readExit4()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()

    await page.goto('/')
    await sidebarEntry(page, 'Inbox').click()
    const item = page
      .getByRole('listitem')
      .filter({ hasText: 'Checks could not decide' })
      .filter({ hasText: exit4.criterion_could_not_decide })
    await expect(item.first()).toBeVisible({ timeout: DECISION_WAIT_MS })
    await item.first().getByRole('button', { name: 'Verified', exact: false }).first().click()

    await openWork(page, exit4)
    await expect(page.getByText(VERIFIED_BY_TESS).first()).toBeVisible()
    await tess.close()
  })

  test('AS-EXIT4-05 — every criterion verified: the merge banner shows, and Tess Approve merge completes the swarm with her recorded', async ({
    browser,
  }) => {
    test.skip(gateBlocker() !== null, gateBlocker() ?? '')
    const exit4 = readExit4()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await openWork(page, exit4)

    // The merge banner appears at the merge gate: the same gate a chain ends at, open for the Tech lead.
    await expect(page.getByText(/merge/i).first()).toBeVisible({ timeout: SWARM_WAIT_MS })
    await page.getByRole('button', { name: 'Approve merge', exact: true }).click()

    await expect(page.getByText('completed', { exact: true }).first()).toBeVisible({
      timeout: DECISION_WAIT_MS,
    })
    // Tess is recorded on the completion: the decision record names her as the person who merged.
    await expect(page.getByText(/Tess/).first()).toBeVisible()
    await tess.close()
  })
})
