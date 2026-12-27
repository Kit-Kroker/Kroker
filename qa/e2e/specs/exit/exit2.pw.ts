import { existsSync, readFileSync } from 'node:fs'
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
 * Q602, the browser half of exit part 2 (stack leg only; QA_TARGET=stack). AS-EXIT2-01 to 04 and
 * 06: a draft with one unpublished change; measure, then publish with the run R1 pinned and R2 on
 * the new version; Dana refused; the Lab's finalist published as a new version through the same
 * draft-to-publish path. The records half is tests/qa_track/exit/test_exit2_records.py (AS-EXIT2-05).
 *
 * The order the Lab walks is gated, evaluated, finalist, approved, scored, then the publish. AS-06
 * asserts that order on the experiment's recorded transitions, and that the publish came after
 * scored; the screens alone are not the check.
 *
 * PAID RUN, ruling 9. Measure (EXIT2-02) and the runs R1 and R2 (EXIT2-03) spend tokens, and each
 * waits for a cost estimate announced in `paid_run.json` (T716 / T724) before it starts. Without one
 * the test is skipped by name, never run. The other tests spend nothing: AS-01 saves a draft, AS-04's
 * publish is refused, and AS-06 publishes an experiment already finalised.
 *
 * Browser gate, ruling 1: the browser legs wait for the FE-1 merge. `fe1.json` in the state
 * directory is written once it is on main; without it every test here is skipped by name.
 *
 * Run-time bindings (each skip-named by throwing or skipping when absent):
 *  - `exit2.json` (T716 / T724): {project_id, pipeline_id, pipeline_name, plan_stage,
 *    changed_gate_policy, live_content_sha, running_run_id, start_body (the body R2 starts with, as
 *    POST /runs takes it), measurement_id, agent_connection_id, agent_token, finalist_experiment_id,
 *    data_plane_origin}. `finalist_experiment_id` must be the experiment the records half reads.
 *  - `sessions.json` (T407): the `kroker_session` cookie per persona (tess, dana).
 *  - `principals.json` (Q401): each persona's bearer and principal id.
 *
 * The screen labels below ("Gate policy", "Measure", "Publish", "Publish as a new version (draft)",
 * "1 unpublished change", "Before", "After") are the spec's words; they are not verified against
 * fe1's build.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const EXIT2_FILE = `${STATE_DIR}/exit2.json`
const PAID_RUN_FILE = `${STATE_DIR}/paid_run.json`
const FE1_FILE = `${STATE_DIR}/fe1.json`
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const PRINCIPALS_FILE = `${STATE_DIR}/principals.json`
const SESSION_COOKIE = 'kroker_session'
const UNPUBLISHED = '1 unpublished change'
const LIFECYCLE = ['gated', 'evaluated', 'finalist', 'approved', 'scored'] as const

interface Exit2Artifact {
  project_id: string
  pipeline_id: string
  pipeline_name: string
  plan_stage: string
  changed_gate_policy: string
  live_content_sha: string
  running_run_id: string
  start_body: Record<string, unknown>
  measurement_id: string
  agent_connection_id: string
  agent_token: string
  finalist_experiment_id: string
  data_plane_origin: string
}

interface PipelineVersionRow {
  id: string
  content_sha: string
  created_at: string
  live?: boolean
}

interface LabTransitionRow {
  seq: number
  to_state: string
  writer: string
  at: string
}

function readOptional<T>(path: string): T | null {
  if (!existsSync(path)) return null
  return JSON.parse(readFileSync(path, 'utf8')) as T
}

function readExit2(): Exit2Artifact {
  const artifact = readOptional<Exit2Artifact>(EXIT2_FILE)
  if (!artifact) throw new Error(`T716 / T724: ${EXIT2_FILE} is absent; nothing writes it yet`)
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
    return 'ruling 9: announce the cost estimate in paid_run.json before the paid run (T716 / T724)'
  }
  return typeof paid.announced_at === 'string'
    ? null
    : 'ruling 9: paid_run.json names no announced_at'
}

function principalOf(key: string): { token: string; principal_id: string } {
  const principals =
    readOptional<Record<string, { token: string; principal_id: string }>>(PRINCIPALS_FILE)
  const entry = principals?.[key]
  if (!entry) throw new Error(`T117 / Q401: ${PRINCIPALS_FILE} holds no entry for ${key}`)
  return entry
}

function bearerOf(key: string): string {
  return principalOf(key).token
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
    extraHTTPHeaders: { Authorization: `Bearer ${bearerOf(key)}` },
  })
}

/** The pipeline's versions, as the control plane lists them (a list, or an object with items). */
async function versionsOf(
  api: APIRequestContext,
  pipelineId: string,
): Promise<PipelineVersionRow[]> {
  const answer = await api.get(`/api/v1/pipelines/${pipelineId}/versions`)
  expect(answer.status(), 'GET the pipeline versions').toBeLessThan(300)
  const body = (await answer.json()) as PipelineVersionRow[] | { items: PipelineVersionRow[] }
  return Array.isArray(body) ? body : body.items
}

function newestVersion(versions: PipelineVersionRow[]): PipelineVersionRow {
  const newest = [...versions].sort(
    (a, b) => Date.parse(b.created_at) - Date.parse(a.created_at),
  )[0]
  if (!newest) throw new Error('the pipeline has no versions')
  return newest
}

/** The finalist experiment's lifecycle, in the registry's order. Read from the data plane. */
async function labTransitions(exit2: Exit2Artifact): Promise<LabTransitionRow[]> {
  const api = await playwrightRequest.newContext({
    extraHTTPHeaders: { Authorization: `Bearer ${bearerOf('olga')}` },
  })
  try {
    const answer = await api.get(
      `${exit2.data_plane_origin}/data/v1/lab/experiments/${exit2.finalist_experiment_id}`,
    )
    expect(answer.status(), 'GET the experiment answered').toBeLessThan(300)
    const body = (await answer.json()) as { transitions?: LabTransitionRow[] }
    return [...(body.transitions ?? [])].sort((a, b) => a.seq - b.seq)
  } finally {
    await api.dispose()
  }
}

/** The lifecycle's order: each state present, and each one after the one before it. */
function inLifecycleOrder(states: string[]): boolean {
  const positions = LIFECYCLE.map((state) => states.indexOf(state))
  return positions.every(
    (position, i) => position >= 0 && (i === 0 || position > (positions[i - 1] ?? -1)),
  )
}

/** Opens the pipeline in Factory → Pipeline, where the draft and the versions live. */
async function openPipeline(page: Page, exit2: Exit2Artifact): Promise<void> {
  await page.goto('/')
  await sidebarEntry(page, 'Factory').click()
  await page.getByRole('link', { name: exit2.pipeline_name }).click()
}

test.describe('AS-EXIT2 — factory draft, measure, publish', () => {
  // The tests share the measurement, the live version and the finalist, so a failed step stops the rest.
  test.describe.configure({ mode: 'serial' })

  test('AS-EXIT2-01 — a draft with one unpublished change; the live version and running work are unchanged', async ({
    browser,
  }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    const exit2 = readExit2()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await openPipeline(page, exit2)

    await page
      .getByRole('region', { name: exit2.plan_stage })
      .getByLabel('Gate policy')
      .fill(exit2.changed_gate_policy)
    await expect(page.getByText(UNPUBLISHED)).toBeVisible()

    // The live version is what it was: the draft did not change it, and the running run is still
    // on its pinned version.
    const api = await apiAs('tess')
    const running = await api.get(`/api/v1/runs/${exit2.running_run_id}`)
    expect(running.status()).toBe(200)
    expect(((await running.json()) as { graph_sha: string | null }).graph_sha).toBe(
      exit2.live_content_sha,
    )
    await api.dispose()
    await tess.close()
  })

  test('AS-EXIT2-02 — Measure compares the draft with the live version; a decision carries before and after', async ({
    browser,
  }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    test.skip(paidRunBlocker() !== null, paidRunBlocker() ?? '')
    const exit2 = readExit2()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await openPipeline(page, exit2)

    await page.getByRole('button', { name: 'Measure' }).click()
    // The measurement is a paid benchmark run: wait for its decision, with before and after as the
    // decision's own labels (a standalone word, not a substring of other text).
    await expect(page.getByText(/^before$/i).first()).toBeVisible({ timeout: 30 * 60_000 })
    await expect(page.getByText(/^after$/i).first()).toBeVisible()
    await tess.close()
  })

  test('AS-EXIT2-03 — publish: R1 keeps its pinned version, R2 pins the new one, the audit names Tess', async ({
    browser,
  }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    test.skip(paidRunBlocker() !== null, paidRunBlocker() ?? '')
    const exit2 = readExit2()
    const api = await apiAs('tess')

    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    await openPipeline(page, exit2)
    await page.getByRole('button', { name: 'Publish', exact: true }).click()
    await expect(page.getByText(UNPUBLISHED)).toHaveCount(0)

    // R1 started on the live version and keeps it to the end.
    const r1 = (await (await api.get(`/api/v1/runs/${exit2.running_run_id}`)).json()) as {
      graph_sha: string | null
    }
    expect(r1.graph_sha).toBe(exit2.live_content_sha)

    // The version the publish made is the newest; R2 must pin its content, not merely a different sha.
    const newest = newestVersion(await versionsOf(api, exit2.pipeline_id))
    expect(newest.content_sha).not.toBe(exit2.live_content_sha)

    // R2, started after the publish, pins the new version.
    const started = await api.post('/api/v1/runs', {
      data: exit2.start_body,
      headers: { 'Idempotency-Key': `qa-exit2-r2-${Date.now()}` },
    })
    expect(started.status()).toBeLessThan(300)
    const r2 = (await started.json()) as { id: string }
    const r2Card = (await (await api.get(`/api/v1/runs/${r2.id}`)).json()) as {
      graph_sha: string | null
    }
    expect(r2Card.graph_sha, 'R2 did not pin the new version').toBe(newest.content_sha)

    // The audit names Tess for the publish: an entry for the pipeline, principal Tess.
    const audit = (await (await api.get(`/api/v1/audit?project=${exit2.project_id}`)).json()) as {
      items: { action: string; object: string; principal: { id: string } }[]
    }
    const tessId = principalOf('tess').principal_id
    expect(
      audit.items.some(
        (entry) =>
          /publish/i.test(entry.action) &&
          entry.object.includes(exit2.pipeline_id) &&
          entry.principal?.id === tessId,
      ),
      'the audit does not name Tess for the publish',
    ).toBe(true)

    await api.dispose()
    await tess.close()
  })

  test('AS-EXIT2-04 — Dana cannot publish: refused, and the draft stays', async ({ browser }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    const exit2 = readExit2()
    const dana = await signedIn(browser, 'dana')
    const page = await dana.newPage()
    await openPipeline(page, exit2)
    await expect(page.getByText(UNPUBLISHED)).toBeVisible()

    // The Publish control is absent or disabled for Dana; the API refuses her too.
    const publish = page.getByRole('button', { name: 'Publish', exact: true })
    if (await publish.count()) await expect(publish.first()).toBeDisabled()

    const api = await apiAs('dana')
    const refused = await api.post(`/api/v1/pipelines/${exit2.pipeline_id}/publish`, {
      data: { measurement_id: exit2.measurement_id },
      headers: { 'Idempotency-Key': `qa-exit2-dana-${Date.now()}` },
    })
    expect(refused.status()).toBe(403)
    await api.dispose()
    await dana.close()
  })

  test('AS-EXIT2-06 — the Lab finalist is published as a new version (draft) through the same path; the lifecycle runs in order before the publish; no agent publishes', async ({
    browser,
  }) => {
    test.skip(fe1Blocker() !== null, fe1Blocker() ?? '')
    const exit2 = readExit2()
    const tess = await signedIn(browser, 'tess')
    const page = await tess.newPage()
    const api = await apiAs('tess')
    const versionsBefore = (await versionsOf(api, exit2.pipeline_id)).length

    await page.goto('/')
    await sidebarEntry(page, 'Lab').click()
    await page.getByText(exit2.finalist_experiment_id).first().click()
    await page.getByRole('button', { name: 'Publish as a new version (draft)' }).click()
    await expect(page.getByText(UNPUBLISHED)).toBeVisible()
    await page.getByRole('button', { name: 'Publish', exact: true }).click()
    await expect(page.getByText(UNPUBLISHED)).toHaveCount(0)

    // The order, asserted on the records: gated, evaluated, finalist, approved, scored; then the publish.
    const transitions = await labTransitions(exit2)
    const states = transitions.map((row) => row.to_state)
    expect(inLifecycleOrder(states), `the lifecycle is out of order: ${states.join(' → ')}`).toBe(
      true,
    )
    const scored = transitions.find((row) => row.to_state === 'scored')
    expect(scored, 'the experiment was never scored').toBeDefined()
    const versions = await versionsOf(api, exit2.pipeline_id)
    expect(versions.length, 'the publish made no new version').toBe(versionsBefore + 1)
    expect(
      Date.parse(newestVersion(versions).created_at),
      'the publish is not after the experiment was scored',
    ).toBeGreaterThan(Date.parse(scored?.at ?? ''))

    // No agent principal may publish, approve or score. The agent's granted tools are read from its
    // session; none is a publish, approve or score tool, and the list is not empty (so the check binds).
    const olga = await apiAs('olga')
    const connection = await olga.get(`/api/v1/agent-connections/${exit2.agent_connection_id}`)
    expect(connection.status()).toBe(200)
    const session = (await connection.json()) as { tools: string[] }
    expect(session.tools.length, 'the agent session grants no tools to check').toBeGreaterThan(0)
    for (const tool of session.tools) {
      expect(tool, `the agent is granted ${tool}`).not.toMatch(/publish|approve|score/i)
    }
    await olga.dispose()

    // The agent's own token on the publish route. The control plane takes a session cookie or a
    // personal token, not a gateway token, so the refusal is 401 (unauthenticated) or 403 (role).
    // Either way no version is made.
    const agent = await playwrightRequest.newContext({
      baseURL: stackBaseUrl(),
      extraHTTPHeaders: { Authorization: `Bearer ${exit2.agent_token}` },
    })
    const agentPublish = await agent.post(`/api/v1/pipelines/${exit2.pipeline_id}/publish`, {
      data: { measurement_id: exit2.measurement_id },
      headers: { 'Idempotency-Key': `qa-exit2-agent-${Date.now()}` },
    })
    expect([401, 403], `the agent's publish answered ${agentPublish.status()}`).toContain(
      agentPublish.status(),
    )
    await agent.dispose()
    expect((await versionsOf(api, exit2.pipeline_id)).length, 'the agent made a version').toBe(
      versions.length,
    )
    await api.dispose()
    await tess.close()
  })
})
