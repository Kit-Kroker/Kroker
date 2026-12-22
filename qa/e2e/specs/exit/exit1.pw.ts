import { spawn, type ChildProcess } from 'node:child_process'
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
 * Q601, the browser half of exit part 1 (stack leg only; QA_TARGET=stack). AS-EXIT1-01 to 06: a work
 * item started from chat reaches merge, with every decision routed by role and recorded with a real
 * principal. The records half is tests/qa_track/exit/test_exit1_records.py (EXIT1-07, 08).
 *
 * The six tests are one flow, in order (serial): Pat queues work from chat; the run starts; it
 * reaches gate.plan, where Tess approves in Inbox while a second Tech lead's answer arrives through
 * the bound Slack channel; it reaches the clarify step, where Pat answers; it reaches the merge gate,
 * where Tess approves, and the run ends completed.
 *
 * The Slack answer is delivered by the Q406 fake (tests/qa_track/stack/slack_fake.py), imported by a
 * child Python process this spec starts. It is not reimplemented here. The child connects the fake to
 * the stack's Slack connection (ruling 2: the fake's non-vendor API origin), waits for one line on its
 * stdin, sends the button press, and exits 0 once the stack acknowledges it.
 *
 * Run-time bindings, skip-named by throwing when absent (no MSW steering on this leg):
 *  - `/var/tmp/kroker-qa/exit1.json` (T522): `{"project_id": "prj_...", "project_name": "Billing"}`.
 *  - `/var/tmp/kroker-qa/sessions.json` (T407): one kroker_session cookie value per persona.
 *  - `/var/tmp/kroker-qa/principals.json` (Q401): each persona's bearer and principal id.
 *  - `/var/tmp/kroker-qa/slack.json` (T507): the Q406 fake's config, plus `repo_root`, the directory
 *    the child imports tests/qa_track/stack from. Its `mapped` names Tess's Slack user.
 *
 * Selectors are the console's accessible names as the chat, decisions and realtime specs use them,
 * several not yet seen on the stack; each is flagged where it is first used.
 */

const STATE_DIR = '/var/tmp/kroker-qa'
const EXIT1_FILE = `${STATE_DIR}/exit1.json`
const SESSIONS_FILE = `${STATE_DIR}/sessions.json`
const PRINCIPALS_FILE = `${STATE_DIR}/principals.json`
const SLACK_FILE = `${STATE_DIR}/slack.json`
const SESSION_COOKIE = 'kroker_session'
const GOAL = 'Add CSV export to billing'
const DECISION_WAIT_MS = 15 * 60_000
const RUN_WAIT_MS = 60 * 60_000
const SLACK_CHILD_WAIT_MS = 60_000
const SLACK_ACTION_ID = 'decision_answer'
const SLACK_MESSAGE_TS = '1700000000.000100'
const FLOW_TIMEOUT_MS = 90 * 60_000

interface Exit1Artifact {
  project_id: string
  project_name: string
}

interface SlackArtifact {
  repo_root: string
  mapped: Record<string, string>
  channel_id: string
}

interface Principal {
  token: string
  principal_id: string
}

/** The flow's state, carried from one test to the next (the tests run in order). */
const flow: { runId?: string; decisionId?: string; decisionVersion?: number; slack?: SlackChild } =
  {}

function readJson<T>(path: string, unblock: string): T {
  try {
    return JSON.parse(readFileSync(path, 'utf8')) as T
  } catch {
    throw new Error(`${unblock}: ${path} is absent or unreadable; nothing writes it yet`)
  }
}

function principalOf(persona: string): Principal {
  const principals = readJson<Record<string, Principal>>(PRINCIPALS_FILE, 'T410 / Q401')
  const entry = principals[persona]
  if (!entry) throw new Error(`T410 / Q401: ${PRINCIPALS_FILE} has no ${persona}`)
  return entry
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

/** A persona's API context: the browser's own work is done in the browser; the API reads records. */
async function apiAs(persona: string): Promise<APIRequestContext> {
  return playwrightRequest.newContext({
    baseURL: stackBaseUrl(),
    extraHTTPHeaders: { Authorization: `Bearer ${principalOf(persona).token}` },
  })
}

interface RunRow {
  id: string
  title: string
  source?: string
  state?: string
  outcome?: string | null
}

async function runsNamed(api: APIRequestContext, title: string): Promise<RunRow[]> {
  const answer = await api.get('/api/v1/runs')
  expect(answer.status(), 'GET the runs').toBeLessThan(300)
  const body = (await answer.json()) as { items: RunRow[] }
  return body.items.filter((run) => run.title.includes(title))
}

async function openWork(page: Page): Promise<void> {
  await page.goto('/')
  await sidebarEntry(page, 'Work').click()
  await expect(page.getByRole('list', { name: 'Runs' })).toBeVisible()
}

async function openInbox(page: Page): Promise<void> {
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
}

/**
 * Starts the Q406 Slack fake in a child process. It resolves once the stack has connected to it, and
 * the child then waits for one JSON line on stdin: {user_id, value} for the button press.
 */
interface SlackChild {
  child: ChildProcess
  output: string
  exited: Promise<number | null>
}

async function startSlackAnswerDriver(): Promise<SlackChild> {
  const config = readJson<SlackArtifact>(SLACK_FILE, 'T507')
  const script = [
    'import json, sys',
    'from tests.qa_track.stack.slack_fake import FakeUser, SlackFake',
    'c = json.load(open(sys.argv[1]))',
    'users = {u: FakeUser(u, n, f"{n}@qa.kroker.test") for u, n in c.get("users", {}).items()}',
    'fake = SlackFake(app_token=c["app_token"], bot_token=c["bot_token"], users=users,',
    '    channels={c["channel_id"]}, host=c["listen_host"], port=c["listen_port"]).start()',
    'if not fake.state.connected.wait(60):',
    '    print("never-connected", flush=True); sys.exit(2)',
    'print("connected", flush=True)',
    'd = json.loads(sys.stdin.readline())',
    'envelope = fake.deliver_interactive(user_id=d["user_id"], channel_id=c["channel_id"],',
    `    action_id="${SLACK_ACTION_ID}", value=d["value"], message_ts="${SLACK_MESSAGE_TS}")`,
    'acked = fake.wait_for_ack(envelope, 60)',
    'print("acked" if acked else "unacked", flush=True)',
    'fake.close()',
    'sys.exit(0 if acked else 1)',
  ].join('\n')
  const child = spawn('python3', ['-c', script, SLACK_FILE], {
    cwd: config.repo_root,
    env: { ...process.env, PYTHONPATH: config.repo_root },
    stdio: ['pipe', 'pipe', 'pipe'],
  })
  let output = ''
  child.stdout?.on('data', (chunk: Buffer) => {
    output += chunk.toString('utf8')
  })
  child.stderr?.on('data', (chunk: Buffer) => {
    output += chunk.toString('utf8')
  })
  const exited = new Promise<number | null>((resolve) => child.on('exit', (code) => resolve(code)))
  const deadline = Date.now() + SLACK_CHILD_WAIT_MS
  while (!output.includes('connected')) {
    if (output.includes('never-connected') || Date.now() > deadline) {
      child.kill()
      throw new Error(`the stack never connected to the Slack fake: ${output.slice(-300)}`)
    }
    await new Promise((resolve) => setTimeout(resolve, 250))
  }
  return { child, output, exited }
}

/** The Slack user the stack maps to Tess, and the button value that names the decision. */
function slackPressFor(
  decisionId: string,
  version: number,
  outcome: string,
  userId: string,
): string {
  return JSON.stringify({
    user_id: userId,
    value: JSON.stringify({ decision_id: decisionId, version, outcome }),
  })
}

test.describe.configure({ mode: 'serial', timeout: FLOW_TIMEOUT_MS })

test.afterAll(async () => {
  flow.slack?.child.kill()
})

test('AS-EXIT1-01 — Pat sends the chat message and a Queue work card appears with no run yet', async ({
  browser,
}) => {
  const pat = await signedIn(browser, 'pat')
  const page = await pat.newPage()
  await page.goto('/')
  await page.getByRole('navigation', { name: /chats/i }).getByRole('link').first().click()

  // The composer is the thread's only textbox (flagged: the accessible name is not yet seen).
  await page.getByRole('textbox').last().fill(GOAL)
  await page.keyboard.press('Enter')

  const card = page.getByText('Queue work').first()
  await expect(card).toBeVisible()
  for (const row of ['work', 'graph', 'mode', 'budget']) {
    await expect(page.getByText(row, { exact: true }).first()).toBeVisible()
  }
  // No run exists yet: the card is a proposal, not a start.
  const api = await apiAs('pat')
  expect(await runsNamed(api, GOAL), 'a run exists before the card is confirmed').toEqual([])
  await api.dispose()
  await pat.close()
})

test('AS-EXIT1-02 — Pat confirms; a chat-sourced run starts, Pat is its principal in the audit log', async ({
  browser,
}) => {
  const exit = readJson<Exit1Artifact>(EXIT1_FILE, 'T522')
  const pat = await signedIn(browser, 'pat')
  const page = await pat.newPage()
  await page.goto('/')
  await page.getByRole('navigation', { name: /chats/i }).getByRole('link').first().click()
  await page.getByRole('button', { name: 'Confirm' }).click()

  await expect(page.getByText('Pat queued work').first()).toBeVisible()
  await openWork(page)
  await expect(page.getByRole('list', { name: 'Runs' }).getByText(GOAL)).toBeVisible()

  const api = await apiAs('pat')
  const runs = await runsNamed(api, GOAL)
  expect(runs.length, 'the confirmed card started no run').toBeGreaterThan(0)
  const [firstRun] = runs
  if (!firstRun) throw new Error('the confirmed card started no run')
  flow.runId = firstRun.id
  expect(firstRun.source, 'the run was not started from chat').toBe('chat')

  const audit = await api.get(`/api/v1/audit?project=${exit.project_id}`)
  expect(audit.status()).toBeLessThan(300)
  const entries = ((await audit.json()) as { items: Array<Record<string, unknown>> }).items
  const startedBy = entries.filter((entry) => JSON.stringify(entry).includes(flow.runId as string))
  expect(
    startedBy.some(
      (entry) =>
        (entry.principal as { id?: string } | undefined)?.id === principalOf('pat').principal_id,
    ),
    'the audit log names no start of the run by Pat',
  ).toBe(true)
  await api.dispose()
  await pat.close()
})

test("AS-EXIT1-03 — at gate.plan the decision is in Tess's Inbox, not Dana's or Vic's, and waiting on Tess shows in every My projects", async ({
  browser,
}) => {
  expect(flow.runId, 'AS-EXIT1-02 did not start the run').toBeTruthy()
  const tess = await signedIn(browser, 'tess')
  const dana = await signedIn(browser, 'dana')
  const vic = await signedIn(browser, 'vic')
  const tessPage = await tess.newPage()
  const danaPage = await dana.newPage()
  const vicPage = await vic.newPage()

  await openInbox(tessPage)
  await expect(tessPage.getByText(GOAL).first()).toBeVisible({ timeout: DECISION_WAIT_MS })
  await openInbox(danaPage)
  await openInbox(vicPage)
  await expect(danaPage.getByText(GOAL)).toHaveCount(0)
  await expect(vicPage.getByText(GOAL)).toHaveCount(0)

  for (const page of [tessPage, danaPage, vicPage]) {
    // Flagged: the My projects tab's accessible name is not yet seen on the stack.
    await page.getByRole('tab', { name: 'My projects' }).click()
    await expect(page.getByText('waiting on Tess').first()).toBeVisible()
  }

  const api = await apiAs('tess')
  const open = await api.get(`/api/v1/runs/${flow.runId}/decisions`)
  const items = (
    (await open.json()) as { items: Array<{ id: string; version: number; state: string }> }
  ).items
  const decision = items.find((item) => item.state === 'open')
  expect(decision, 'the run has no open decision at gate.plan').toBeTruthy()
  flow.decisionId = decision?.id
  flow.decisionVersion = decision?.version
  await api.dispose()
  await tess.close()
  await dana.close()
  await vic.close()
})

test("AS-EXIT1-04 — Tess approves in Inbox; a second Tech lead's Slack reject arrives late; every surface says decided by Tess", async ({
  browser,
}) => {
  expect(flow.decisionId, 'AS-EXIT1-03 named no open decision').toBeTruthy()
  const slack = readJson<SlackArtifact>(SLACK_FILE, 'T507')
  const tessSlackUser = Object.keys(slack.mapped).find((user) => slack.mapped[user] === 'tess')
  if (!tessSlackUser) throw new Error('T507: slack.json maps no Slack user to Tess')

  flow.slack = await startSlackAnswerDriver()
  const tess = await signedIn(browser, 'tess')
  const pat = await signedIn(browser, 'pat')
  const tessPage = await tess.newPage()
  await openInbox(tessPage)
  await tessPage.getByRole('button', { name: 'Approve', exact: true }).first().click()
  await expect(tessPage.getByText('decided by Tess · approve').first()).toBeVisible()

  // The second Tech lead's answer, "reject", through the bound Slack channel, seconds later.
  flow.slack.child.stdin?.write(
    `${slackPressFor(flow.decisionId as string, flow.decisionVersion as number, 'reject', tessSlackUser)}\n`,
  )
  const code = await flow.slack.exited
  expect(code, `the Slack answer was not acknowledged: ${flow.slack.output.slice(-300)}`).toBe(0)

  // The second answer is recorded as late: the card says so (a whole word, not any "late" text), and
  // the decision is still Tess's approve in the record: the late answer did not take effect.
  await tessPage.reload()
  await expect(tessPage.getByText(/\blate\b/i).first()).toBeVisible()
  await expect(tessPage.getByText('decided by Tess · approve').first()).toBeVisible()
  const api = await apiAs('tess')
  const decided = (await (await api.get(`/api/v1/decisions/${flow.decisionId}`)).json()) as {
    answered?: { outcome?: string; principal?: { id?: string } } | null
  }
  expect(decided.answered?.outcome, 'the late reject took effect').toBe('approve')
  expect(decided.answered?.principal?.id, 'the winning answer is not Tess\'s').toBe(
    principalOf('tess').principal_id,
  )
  await api.dispose()

  const patPage = await pat.newPage()
  await openWork(patPage)
  await expect(patPage.getByText('decided by Tess · approve').first()).toBeVisible({
    timeout: RUN_WAIT_MS,
  })

  await tess.close()
  await pat.close()
})

test("AS-EXIT1-05 — the clarify question reaches Pat only, and Pat's answer is delivered to the run", async ({
  browser,
}) => {
  const pat = await signedIn(browser, 'pat')
  const tess = await signedIn(browser, 'tess')
  const patPage = await pat.newPage()
  const tessPage = await tess.newPage()

  await openInbox(patPage)
  await expect(patPage.getByText(/clarify/i).first()).toBeVisible({ timeout: DECISION_WAIT_MS })
  await openInbox(tessPage)
  await expect(tessPage.getByText(/clarify/i)).toHaveCount(0)

  await patPage.getByRole('textbox').last().fill('CSV export of the billing invoices, UTF-8')
  await patPage.getByRole('button', { name: 'Send', exact: true }).click()
  await expect(patPage.getByText('Answered by Pat').first()).toBeVisible()

  // The clarify decision names Pat as the answering principal in the record, and it is closed.
  const api = await apiAs('pat')
  const page = (await (await api.get(`/api/v1/runs/${flow.runId}/decisions`)).json()) as {
    items: Array<{ id: string; kind: string; state: string; answered?: { principal?: { id?: string } } | null }>
  }
  const clarify = page.items.find((item) => /clarif/i.test(item.kind))
  expect(clarify, 'the run opened no clarify decision').toBeTruthy()
  expect(clarify?.state, 'the clarify decision is still open after Pat answered').toBe('closed')
  expect(clarify?.answered?.principal?.id).toBe(principalOf('pat').principal_id)
  await api.dispose()

  await pat.close()
  await tess.close()
})

test('AS-EXIT1-06 — Tess approves merge; the run ends completed with a merged pull request and a decision record', async ({
  browser,
}) => {
  expect(flow.runId, 'the run was never started').toBeTruthy()
  const tess = await signedIn(browser, 'tess')
  const tessPage = await tess.newPage()
  await openInbox(tessPage)
  await tessPage.getByRole('button', { name: 'Approve merge', exact: true }).click()

  await openWork(tessPage)
  await expect(tessPage.getByText(/merged/i).first()).toBeVisible({ timeout: RUN_WAIT_MS })

  // The run itself: completed as its record says, not as a word on the page.
  const api = await apiAs('tess')
  await expect
    .poll(
      async () => {
        const run = (await (await api.get(`/api/v1/runs/${flow.runId}`)).json()) as {
          state?: string
          outcome?: string | null
        }
        return `${run.state}/${run.outcome}`
      },
      { timeout: RUN_WAIT_MS },
    )
    .toBe('completed/completed')

  // The decision record: each decision's kind, routed role, answering person and time. Every
  // answering principal is one of the seeded people, not any id that happens to be non-empty.
  const seeded = new Set(
    Object.values(readJson<Record<string, Principal>>(PRINCIPALS_FILE, 'T410 / Q401')).map(
      (person) => person.principal_id,
    ),
  )
  const page = await api.get(`/api/v1/runs/${flow.runId}/decisions`)
  const items = (
    (await page.json()) as {
      items: Array<{
        kind: string
        routed_role: string
        answered?: { principal?: { id?: string }; at?: string } | null
      }>
    }
  ).items
  expect(items.length, 'the run recorded no decisions').toBeGreaterThan(0)
  for (const item of items) {
    expect(item.routed_role, `a decision of kind ${item.kind} was routed to no role`).toBeTruthy()
    expect(
      seeded.has(item.answered?.principal?.id ?? ''),
      `a decision of kind ${item.kind} was answered by no seeded principal`,
    ).toBe(true)
    expect(item.answered?.at, `a decision of kind ${item.kind} has no answer time`).toBeTruthy()
  }
  await api.dispose()
  await tess.close()
})
