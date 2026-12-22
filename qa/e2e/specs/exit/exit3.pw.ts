import { existsSync, readFileSync } from 'node:fs'
import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Browser,
  type BrowserContext,
} from '@playwright/test'
import { sidebarEntry } from '../../support/nav'
import { stackBaseUrl } from '../../support/target'

/**
 * Q603, the browser half of exit part 3 (stack leg only; QA_TARGET=stack). AS-EXIT3-01 (the
 * automation is listed in Yours in shadow, with its trigger, action, run-as and budget owner) and
 * AS-EXIT3-03 (Tess makes it live; the next labelled issue starts a live run that shows the issue's
 * reference in Work, opens a decision routed by role, and the audit names Tess for "go live").
 * The records half is tests/qa_track/exit/test_exit3_records.py (AS-EXIT3-02: shadow records).
 *
 * Order: the records half's shadow check (EXIT3-02) must run before Go live. It is not serial with
 * this file; run it first.
 *
 * The tracker is the QA fake (tests/qa_track/stack/tracker_fake.py) that the drill already runs on the
 * non-vendor origin the connection names (ruling 2). This spec does not start one. It adds the
 * labelled issue through the fake's test-only surface, POST /__qa/issues, which answers the issue's
 * identifier.
 *
 * PAID RUN, ruling 9. The live run (EXIT3-03) runs the pipeline and spends tokens; it waits for a
 * cost estimate announced in `paid_run.json`, the same file exit 2 uses. Without it the test is
 * skipped by name. AS-EXIT3-01 spends nothing.
 *
 * Browser gate, ruling 1: `fe1.json` in the state directory, written once the FE-1 merge is on main.
 *
 * Run-time bindings (each skip-named by throwing or skipping):
 *  - `exit3.json` (T711 / T714): {project_id, project_name, label, trigger_tracker, run_as,
 *    budget_owner, tracker: {api_key, origin} or {api_key, host, port}}. The origin is the fake's
 *    http://host:port; this file derives it when only host and port are written. The api_key is never
 *    sent by this spec.
 *  - `sessions.json` (T407): tess's `kroker_session` cookie.
 *  - `principals.json` (Q401): tess's bearer and principal id, to read the run and the audit.
 *
 * Screen labels ("New automation", "Go live", "Yours", "Shadow", "Live") are the spec's words, not
 * verified against fe1's build.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const EXIT3_FILE = `${STATE_DIR}/exit3.json`
const PAID_RUN_FILE = `${STATE_DIR}/paid_run.json`
const FE1_FILE = `${STATE_DIR}/fe1.json`
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const PRINCIPALS_FILE = `${STATE_DIR}/principals.json`
const SESSION_COOKIE = 'kroker_session'
const AUTOMATION_NAME = 'issues labelled kroker → triage picks the graph'
const LIVE_RUN_WAIT_MS = 15 * 60_000

interface Exit3Artifact {
  project_id: string
  project_name: string
  label: string
  trigger_tracker: string
  run_as: string
  budget_owner: string
  tracker: { origin?: string; host?: string; port?: number; api_key: string }
}

interface RunRow {
  id: string
  source?: string
  external_reference?: string
}

interface Decision {
  routed_role: string | null
}

interface AuditRow {
  action: string
  principal: { id: string; kind?: string }
}

function readOptional<T>(path: string): T | null {
  if (!existsSync(path)) return null
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

function readExit3(): Exit3Artifact {
  const artifact = readOptional<Exit3Artifact>(EXIT3_FILE)
  if (!artifact) throw new Error(`T711 / T714: ${EXIT3_FILE} is absent; nothing writes it yet`)
  return artifact
}

/** The tracker fake's origin: the origin the connection names, or the host and port it was given. */
function trackerOriginOf(tracker: Exit3Artifact['tracker']): string {
  if (tracker.origin) return tracker.origin
  if (tracker.port === undefined) throw new Error('T711 / T714: exit3.json names no tracker origin or port')
  return `http://${tracker.host ?? '127.0.0.1'}:${tracker.port}`
}

function fe1Blocker(): string | null {
  return existsSync(FE1_FILE)
    ? null
    : 'ruling 1: the FE-1 merge is not on main (fe1.json absent); the browser legs wait for it'
}

function paidRunBlocker(): string | null {
  const paid = readOptional<{ estimate_usd?: unknown; announced_at?: unknown }>(PAID_RUN_FILE)
  if (!paid || typeof paid.estimate_usd !== 'number' || paid.estimate_usd <= 0) {
    return 'ruling 9: announce the cost estimate in paid_run.json before the paid run (T716 / T724)'
  }
  return typeof paid.announced_at === 'string' ? null : 'ruling 9: paid_run.json names no announced_at'
}

function principalOf(key: string): { token: string; principal_id: string } {
  const principals = readOptional<Record<string, { token: string; principal_id: string }>>(
    PRINCIPALS_FILE,
  )
  const entry = principals?.[key]
  if (!entry) throw new Error(`T117 / Q401: ${PRINCIPALS_FILE} holds no entry for ${key}`)
  return entry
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

async function apiAs(key: string): Promise<APIRequestContext> {
  return playwrightRequest.newContext({
    baseURL: stackBaseUrl(),
    extraHTTPHeaders: { Authorization: `Bearer ${principalOf(key).token}` },
  })
}

test.describe('AS-EXIT3 — an automation from a tracker goes shadow → live', () => {
  test.describe.configure({ mode: 'serial' })

  test('AS-EXIT3-01 — Tess creates the automation; it is listed in Yours, in shadow, with its trigger, action, run-as and budget owner', async ({
    browser,
  }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    const exit3 = readExit3()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await page.goto('/')
    await sidebarEntry(page, 'Automations').click()

    await page.getByRole('button', { name: 'New automation' }).click()
    await page.getByLabel('Name').fill(AUTOMATION_NAME)
    await page.getByLabel('Trigger').selectOption(exit3.trigger_tracker)
    await page.getByLabel('Label').fill(exit3.label)
    await page.getByLabel('Run as').selectOption(exit3.run_as)
    await page.getByLabel('Budget owner').selectOption(exit3.budget_owner)
    await page.getByRole('button', { name: 'Create' }).click()

    const yours = page.getByRole('region', { name: 'Yours' })
    const row = yours.getByRole('listitem').filter({ hasText: AUTOMATION_NAME })
    await expect(row).toBeVisible()
    await expect(row.getByText('Shadow', { exact: true })).toBeVisible()
    await expect(row.getByText(exit3.trigger_tracker, { exact: false })).toBeVisible()
    await expect(row.getByText(exit3.run_as, { exact: false })).toBeVisible()
    await expect(row.getByText(exit3.budget_owner, { exact: false })).toBeVisible()
    await tess.close()
  })

  test('AS-EXIT3-03 — Tess makes it live; the next labelled issue starts a live run that shows in Work, opens a decision by role, and the audit names Tess', async ({
    browser,
  }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    test.skip(paidRunBlocker() !== null, paidRunBlocker() ?? '')
    const exit3 = readExit3()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await page.goto('/')
    await sidebarEntry(page, 'Automations').click()

    const row = page.getByRole('listitem').filter({ hasText: AUTOMATION_NAME })
    await row.getByRole('button', { name: 'Go live' }).click()
    await page.getByRole('button', { name: 'Confirm go live' }).click()
    await expect(row.getByText('Live', { exact: true })).toBeVisible()

    // A labelled issue arrives at the tracker; the poll starts the live run. The fake's test-only route
    // takes no credentials, so the tracker's API key stays out of this call.
    const tracker = await playwrightRequest.newContext()
    const posted = await tracker.post(`${trackerOriginOf(exit3.tracker)}/__qa/issues`, {
      data: { title: `QA exit 3 live ${Date.now()}`, labels: [exit3.label] },
    })
    expect(posted.status()).toBe(201)
    const issue = (await posted.json()) as { identifier: string }
    await tracker.dispose()

    // The identifier is matched exactly: QA-1 must not match QA-12 on another run's page.
    await page.goto('/')
    await sidebarEntry(page, 'Work').click()
    await expect(page.getByText(issue.identifier, { exact: true }).first()).toBeVisible({
      timeout: LIVE_RUN_WAIT_MS,
    })

    const api = await apiAs('tess')
    // Bind to the run the issue started, not to any decision in the project.
    const listed = (await (await api.get('/api/v1/runs')).json()) as { items: RunRow[] }
    const run = listed.items.find(
      (candidate) =>
        candidate.source === 'tracker' && (candidate.external_reference ?? '').includes(issue.identifier),
    )
    if (!run) throw new Error(`no tracker run carries ${issue.identifier}`)
    const decisions = (await (await api.get(`/api/v1/runs/${run.id}/decisions`)).json()) as {
      items: Decision[]
    }
    expect(
      decisions.items.some((item) => item.routed_role !== null),
      `the live run for ${issue.identifier} opened no decision routed by role`,
    ).toBe(true)

    // The audit names Tess for go live.
    const audit = (await (
      await api.get(`/api/v1/audit?project=${exit3.project_id}`)
    ).json()) as { items: AuditRow[] }
    const tessId = principalOf('tess').principal_id
    expect(
      audit.items.some((entry) => /go.?live/i.test(entry.action) && entry.principal?.id === tessId),
      'the audit does not name Tess for go live',
    ).toBe(true)
    await api.dispose()
    await tess.close()
  })
})
