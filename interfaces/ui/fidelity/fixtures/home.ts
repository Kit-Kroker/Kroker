import type { Body, Scenario, State } from './index'

type Decision = Body<'/decisions'>['items'][number]
type Run = Body<'/runs'>['items'][number]
type Thread = Body<'/chat/threads'>['items'][number]
type Connection = Body<'/agent-connections'>['items'][number]

const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' }
const SEARCH = { id: 'prj_search_01', name: 'Search', colour: '#e0a526' }
const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }

/** `minutes` before the harness's frozen clock. */
const ago = (minutes: number) =>
  new Date(Date.parse('2026-01-15T12:00:00Z') - minutes * 60_000).toISOString()

function decision(
  n: number,
  kind: Decision['kind'],
  label: string,
  title: string,
  project: typeof BILLING,
  runId = `run_busy_${n}`,
): Decision {
  const run = runId
  return {
    id: `dec_busy_${n}.${kind}`,
    version: 1,
    kind,
    label,
    run_id: run,
    project,
    work_item: null,
    routed_role: 'tech_lead',
    waiting_on: [ANN],
    title,
    lead: 'Kroker is waiting for a person before it goes on.',
    facts: [{ zone: 'system', text: 'All required checks have reported.' }],
    answers: [{ id: 'approve', label: 'Approve', requires_text: false }],
    chat: null,
    also_sent_to: [],
    technical: { type: kind, run, node: kind, schema: 'decision/v1', raw: {}, policy_text: '' },
    state: 'open',
    opened_at: ago(n * 17),
    no_answer_deadline: null,
    answered: null,
  }
}

function card(id: string, title: string, project: typeof BILLING, minutes: number) {
  return {
    id,
    project,
    source: 'console' as const,
    outcome: 'running' as const,
    external_reference: null,
    title,
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: ANN,
    started_at: ago(minutes),
    ended_at: null,
    elapsed_s: minutes * 60,
    cost_usd: null,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
  }
}

const runs: Run[] = [
  {
    ...card('run_board_a', 'CSV export for billing reports', BILLING, 42),
    mode: 'chain',
    source: 'linear',
    external_reference: 'LIN-418',
    where: ['build'],
  },
  {
    ...card('run_swm', 'Sweep the nightly invoice jobs', BILLING, 96),
    mode: 'swarm',
    criteria_verified: 2,
    criteria_total: 5,
    claims_used: 7,
    claims_max: 20,
    agents_active: 3,
  },
  {
    ...card('run_b', 'Typo-tolerant search over runs', SEARCH, 300),
    mode: 'chain',
    where: ['docs'],
  },
]

const thread = (n: number, title: string, run: string | null): Thread => ({
  id: `thr_busy_${n}`,
  project_id: BILLING.id,
  title,
  visibility: 'project',
  pinned: n === 1,
  participants: [{ thread_id: `thr_busy_${n}`, person: ANN }],
  run_id: run,
  created_at: ago(n * 600),
  last_message_at: ago(n * 45),
})

const connection = (n: number, role: Connection['role']): Connection => ({
  id: `ses_busy_${n}`,
  client: 'claude_code',
  internal: false,
  on_behalf_of: ANN.id,
  project: BILLING,
  created_at: ago(120),
  role,
  model_family: 'claude',
  family_verified: true,
  tools: ['board.read'],
  state: 'live',
})

const counters = (needsMe: number, inProgress: number): Body<'/runs/counters'> => ({
  all: needsMe + inProgress,
  needs_me: needsMe,
  in_progress: inProgress,
  closed: 0,
  by_outcome: { running: inProgress },
  by_mode: { chain: inProgress, swarm: 0 },
  by_source: { console: inProgress },
  board: [],
})

function screen(data: {
  decisions: Decision[]
  runs: Run[]
  threads: Thread[]
  connections: Connection[]
}): Scenario {
  const decisions: Body<'/decisions'> = { items: data.decisions, next_cursor: null }
  const list: Body<'/runs'> = { items: data.runs, next_cursor: null }
  const threads: Body<'/chat/threads'> = {
    items: data.threads,
    page_info: { next_cursor: null },
  }
  const connections: Body<'/agent-connections'> = {
    items: data.connections,
    page: { next_cursor: null },
  }
  return {
    'GET /decisions': { body: decisions },
    'GET /runs': { body: list },
    'GET /runs/counters': { body: counters(data.decisions.length, data.runs.length) },
    'GET /chat/threads': { body: threads },
    'GET /agent-connections': { body: connections },
  }
}

const failure = {
  status: 500,
  body: { type: 'about:blank', title: 'Server error', status: 500, code: 'internal' },
}

// T1502: a deterministic thread creation so the composer's Enter-send can
// assert the route it lands on.
const threadCreated = {
  thread: {
    id: 'cht_home_01',
    project: BILLING,
    title: 'Ship the dark mode toggle',
    visibility: 'project',
    pinned: false,
    participants: [],
    run_id: null,
    created_at: ago(1),
    last_message_at: ago(1),
  },
  message: {
    id: 'msg_home_01',
    thread_id: 'cht_home_01',
    kind: 'person',
    principal: ANN,
    body: 'Ship the dark mode toggle',
    created_at: ago(1),
    card: null,
    decision: null,
    links: [],
  },
  card: {
    id: 'crd_home_01',
    kind: 'queue_work',
    state: 'proposed',
    rows: [],
    warning: null,
    confirmed_by: null,
    confirmed_at: null,
    result: null,
  },
}

export const home: Record<State, Scenario> = {
  // T1501 home state: the principal is Ann (greeting 'Hi Ann'), two visible
  // projects (no single one selected → the promise names 'your projects'),
  // two waiting decisions — one whose run the shell holds (mode lookup) and
  // one whose run is missing ('chain' fallback) — and three running runs:
  // two chain (one with a chat thread, one without) and one swarm.
  ok: {
    ...screen({
      decisions: [
        decision(
          1,
          'gate.plan',
          'Plan approval',
          'Approve the plan for CSV export',
          BILLING,
          'run_board_a',
        ),
        decision(
          2,
          'clarify',
          'Question',
          'Which currency do credit notes use?',
          BILLING,
          'run_gone',
        ),
      ],
      runs,
      threads: [
        thread(1, 'CSV export for billing reports', 'run_board_a'),
        thread(3, 'Why did the nightly job retry?', 'run_swm'),
      ],
      connections: [connection(1, 'builder'), connection(2, 'reviewer')],
    }),
    'GET /me': {
      status: 200,
      body: {
        principal: ANN,
        projects: [
          {
            project: BILLING,
            description: 'Invoices, dunning and gateway',
            role: 'owner',
          },
          {
            project: SEARCH,
            description: 'Search over runs, chats and Brain',
            role: 'developer',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      },
    },
    'POST /chat/threads': { status: 200, body: threadCreated },
  },
  empty: screen({ decisions: [], runs: [], threads: [], connections: [] }),
  error: { 'GET /decisions': failure, 'GET /runs': failure },
  busy: screen({
    decisions: [
      decision(1, 'gate.plan', 'Plan approval', 'Approve the plan for CSV export', BILLING),
      decision(2, 'clarify', 'Question', 'Which currency do credit notes use?', BILLING),
      decision(3, 'gate.merge', 'Merge approval', 'Merge the search ranking change', SEARCH),
    ],
    runs,
    threads: [
      thread(1, 'CSV export for billing reports', 'run_busy_1'),
      thread(2, 'Rate limits for the public API', null),
      thread(3, 'Why did the nightly job retry?', 'run_busy_2'),
    ],
    connections: [connection(1, 'builder'), connection(2, 'reviewer')],
  }),
}
