import { readFileSync } from 'node:fs'
import {
  expect,
  request as playwrightRequest,
  test,
  type APIRequestContext,
  type Browser,
  type BrowserContext,
  type Page,
} from '@playwright/test'
import { sidebarEntry } from '../../support/nav'
import { stackBaseUrl } from '../../support/target'

/**
 * Q508, the browser half of the timing runs (stack leg only; QA_TARGET=stack). AS-RT-01 and
 * AS-RT-02 (NFR-P7-03, SC-004). The API-side timings are tests/qa_track/operations/test_timing.py.
 *
 * Run-time bindings, skip-named by throwing when absent (no MSW steering on this leg):
 *  - `/var/tmp/kroker-qa/sessions.json`: `{"tess": "<kroker_session cookie value>", ...}`, the
 *    cookie the bundled identity provider's sign-in sets. Nothing in the tree writes it yet (T407).
 *  - `principals.json` (Q401): Pat's bearer, who starts the runs through the API.
 *  - `timing.json`: `{"start_body": {"goal": "... {trial} ..."}, "decision": {"id", "version",
 *    "title"}, "olga_bearer": "..."}`. `goal` holds `{trial}`, replaced per run so each is findable.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const PRINCIPALS_FILE = `${STATE_DIR}/principals.json`
const TIMING_FILE = `${STATE_DIR}/timing.json`
const SESSION_COOKIE = 'kroker_session'
const TRIALS = 40
const RT01_BUDGET_MS = 2000
const RT01_WAIT_MS = 10_000
const DROP_MS = 60_000
const RECONNECT_WAIT_MS = 30_000
const CHANGE_PERCENTILE = 0.95

interface TimingArtifact {
  start_body: { goal: string } & Record<string, unknown>
  decision: { id: string; version: number; title: string }
  olga_bearer: string
}

function readJson<T>(path: string, unblock: string): T {
  try {
    return JSON.parse(readFileSync(path, 'utf8')) as T
  } catch {
    throw new Error(`${unblock}: ${path} is absent or unreadable; nothing writes it yet`)
  }
}

function bearerOf(key: string): string {
  const principals = readJson<Record<string, { token: string }>>(PRINCIPALS_FILE, 'T410 / Q401')
  const entry = principals[key]
  if (!entry) throw new Error(`T410 / Q401: ${PRINCIPALS_FILE} has no ${key}`)
  return entry.token
}

/** Nearest rank, as the API leg's p95: the value at ceil(p * n) - 1 of the sorted samples. */
export function percentile(samples: readonly number[], p: number): number {
  if (samples.length === 0) throw new Error('percentile of no samples')
  const ordered = [...samples].sort((a, b) => a - b)
  const value = ordered[Math.ceil(p * ordered.length) - 1]
  if (value === undefined) throw new Error('percentile index out of range')
  return value
}

async function signedIn(browser: Browser, persona: string): Promise<BrowserContext> {
  const sessions = readJson<Record<string, string>>(SESSIONS_FILE, 'T407')
  const value = sessions[persona]
  if (!value) throw new Error(`T407: ${SESSIONS_FILE} has no session for ${persona}`)
  const baseURL = stackBaseUrl()
  const context = await browser.newContext({ baseURL })
  await context.addCookies([{ name: SESSION_COOKIE, value, url: baseURL }])
  return context
}

async function startRun(
  api: APIRequestContext,
  body: TimingArtifact['start_body'],
  trial: string,
): Promise<void> {
  const payload = { ...body, goal: body.goal.replace('{trial}', trial) }
  const answer = await api.post('/api/v1/runs', {
    data: payload,
    headers: { 'Idempotency-Key': `qa-rt-${trial}-${Date.now()}` },
  })
  expect(answer.status(), `starting run ${trial}`).toBeLessThan(300)
}

/** Pat's API context: the runs are started as Pat, through the API, not through the browser. */
async function patApi(baseURL: string): Promise<APIRequestContext> {
  return playwrightRequest.newContext({
    baseURL,
    extraHTTPHeaders: { Authorization: `Bearer ${bearerOf('pat')}` },
  })
}

test("AS-RT-01 — a run Pat starts shows in Tess's Work within 2 s at p95 over 40 trials", async ({
  browser,
}) => {
  const timing = readJson<TimingArtifact>(TIMING_FILE, 'T502 / T504')
  const tess = await signedIn(browser, 'tess')
  const page: Page = await tess.newPage()
  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  const pat = await patApi(stackBaseUrl())

  const elapsed: number[] = []
  for (let trial = 0; trial < TRIALS; trial += 1) {
    const label = `${trial}-${Date.now()}`
    const goal = timing.start_body.goal.replace('{trial}', label)
    const started = Date.now()
    await startRun(pat, timing.start_body, label)
    // Tess does not reload: the run must arrive on the open page.
    // Exact: a substring match would also find an earlier run whose goal contains this one.
    await page.getByText(goal, { exact: true }).waitFor({ timeout: RT01_WAIT_MS })
    elapsed.push(Date.now() - started)
  }
  const p95 = percentile(elapsed, CHANGE_PERCENTILE)
  expect(p95, `p95 of ${TRIALS} trials, in ms`).toBeLessThan(RT01_BUDGET_MS)
  await pat.dispose()
  await tess.close()
})

test('AS-RT-02 — a dropped stream while a decision closes leaves no stale Inbox item and no doubled notice', async ({
  browser,
}) => {
  const timing = readJson<TimingArtifact>(TIMING_FILE, 'T502 / T504')
  const tess = await signedIn(browser, 'tess')
  const page = await tess.newPage()
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  const title = timing.decision.title
  await expect(page.getByText(title)).toBeVisible()

  // Every row the Inbox shows before the drop: after the reconnect, the same rows minus the closed
  // decision must be there, each once. A lost row or a doubled row fails the comparison.
  const rowsBefore = await page.getByRole('listitem').allInnerTexts()

  // Drop the event stream: refuse new connections and go offline for the existing one. The drop is
  // recorded, so a stream that never went down cannot pass as a dropped one.
  const failedStreams: string[] = []
  page.on('requestfailed', (request) => {
    if (new URL(request.url()).pathname.endsWith('/events')) failedStreams.push(request.url())
  })
  await page.route('**/events**', (route) => route.abort())
  await tess.setOffline(true)

  // While the stream is down, the decision closes: Olga answers it through the API.
  const olga = await browser.newContext({
    baseURL: stackBaseUrl(),
    extraHTTPHeaders: { Authorization: `Bearer ${timing.olga_bearer}` },
  })
  const answered = await olga.request.post(`/api/v1/decisions/${timing.decision.id}/answer`, {
    data: { decision_version: timing.decision.version, outcome: 'approve' },
    headers: { 'Idempotency-Key': `qa-rt02-${Date.now()}` },
  })
  expect(answered.status()).toBeLessThan(300)
  await olga.close()

  await page.waitForTimeout(DROP_MS)
  expect(failedStreams.length, 'the event stream never went down, so nothing was dropped').toBeGreaterThan(0)

  // Reconnect: the stream comes back, resumed from the last event Tess's tab saw.
  await page.unroute('**/events**')
  await tess.setOffline(false)

  await expect(page.getByText(title, { exact: true })).toHaveCount(0, { timeout: RECONNECT_WAIT_MS })
  // No update lost or doubled: the rows left are exactly the rows before, minus the closed decision.
  const rowsAfter = await page.getByRole('listitem').allInnerTexts()
  const keep = (rows: string[]) => rows.filter((row) => !row.includes(title)).sort()
  expect(keep(rowsAfter), 'rows lost or doubled across the dropped stream').toEqual(keep(rowsBefore))
  // A closed decision is announced once, not once per reconnect attempt.
  const notices = page.getByRole('status').filter({ hasText: title })
  expect(await notices.count()).toBeLessThanOrEqual(1)
  await tess.close()
})
