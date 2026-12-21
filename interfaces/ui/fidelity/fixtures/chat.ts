import type { Body, Scenario, State } from './index'

// T1503 chat state (v14 §2.2; FR-CHT-001). One Billing thread, 'Retry
// Linear webhooks', three participants (Ann, Dana and Kroker), and five
// messages in order: a two-line person message, a Kroker message holding a
// queue_work card, an agent message (dev agent · opencode · T-04), a system
// line, and a long unbroken word that must never widen the thread.

type Thread = Body<'/chat/threads/{thread_id}'>
type MessageList = Body<'/chat/threads/{thread_id}/messages'>
type Message = MessageList['items'][number]
type Decision = Body<'/runs/{run_id}/decisions'>['items'][number]

const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' }
const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana Reed' }
const THREAD_ID = 'thr_retry_linear'

const thread: Thread = {
  id: THREAD_ID,
  project_id: BILLING.id,
  title: 'Retry Linear webhooks',
  visibility: 'project',
  pinned: false,
  participants: [
    { thread_id: THREAD_ID, person: ANN },
    {
      thread_id: THREAD_ID,
      person: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana Reed' },
    },
    { thread_id: THREAD_ID, person: { id: 'kroker', kind: 'kroker', display_name: 'Kroker' } },
  ],
  run_id: null,
  created_at: '2026-01-15T02:00:00Z',
  last_message_at: '2026-01-15T09:12:00Z',
}

const messages: Message[] = [
  {
    id: 'msg_chat_1',
    thread_id: THREAD_ID,
    kind: 'person',
    principal: ANN,
    text: 'The nightly export failed twice in a row.\nRetrying after the rate-limit window.',
    created_at: '2026-01-15T09:02:00Z',
  },
  {
    id: 'msg_chat_2',
    thread_id: THREAD_ID,
    kind: 'card',
    principal: { id: 'kroker', kind: 'kroker' },
    text: 'Here is the retry plan; nothing runs until you confirm.',
    created_at: '2026-01-15T09:04:00Z',
    card: {
      id: 'crd_retry_1',
      thread_id: THREAD_ID,
      kind: 'queue_work',
      title: 'Queue work: Retry the Linear export',
      rows: ['Graph: standard', 'Mode: chain'],
      action: { kind: 'queue_work', arguments: { graph: 'standard' } },
      state: 'proposed',
      confirmed_by: null,
      confirmed_at: null,
    },
  },
  {
    id: 'msg_chat_3',
    thread_id: THREAD_ID,
    kind: 'agent',
    principal: { id: 'ses_dev_01', kind: 'agent_session', display_name: 'dev agent' },
    text: 'Patch is up; the export tests stay green.',
    created_at: '2026-01-15T09:07:00Z',
    agent: { agent: 'dev agent', harness: 'opencode', task: 'T-04' },
  },
  {
    id: 'msg_chat_4',
    thread_id: THREAD_ID,
    kind: 'system',
    principal: null,
    text: 'Run r-4182 started from the confirmed card.',
    created_at: '2026-01-15T09:08:00Z',
  },
  {
    id: 'msg_chat_5',
    thread_id: THREAD_ID,
    kind: 'person',
    principal: ANN,
    text: `${'A'.repeat(300)} and a short tail.`,
    created_at: '2026-01-15T09:12:00Z',
  },
]

// T1502-style deterministic send: the composer's Enter lands a message.
const sentMessage: Message = {
  id: 'msg_chat_6',
  thread_id: THREAD_ID,
  kind: 'person',
  principal: ANN,
  text: 'Confirm the export plan',
  created_at: '2026-01-15T12:01:00Z',
}

// T1505: the people of the Billing project — GET /people. Their roles in
// the thread's project feed the panel's per-participant role read.
const people: Body<'/people'> = {
  items: [
    {
      id: ANN.id,
      email: 'ann@kroker.dev',
      display_name: 'Ann Martin',
      projects: [{ project: BILLING, role: 'tech_lead' }],
    },
    {
      id: 'usr_dana_01',
      email: 'dana@kroker.dev',
      display_name: 'Dana Reed',
      projects: [{ project: BILLING, role: 'developer' }],
    },
  ],
  next_cursor: null,
}

const peopleRead: Scenario = {
  'GET /people': { status: 200, body: people },
}

const threadOk: Scenario = {
  // T1506: thr_retry_linear first in the sidebar list — the dock shows the
  // first thread of the list
  'GET /chat/threads': {
    status: 200,
    body: { items: [thread], page_info: { next_cursor: null } },
  },
  'GET /chat/threads/{thread_id}': { status: 200, body: thread },
  'GET /chat/threads/{thread_id}/messages': {
    status: 200,
    body: { items: messages, page_info: { next_cursor: null } },
  },
  'POST /chat/threads/{thread_id}/messages': { status: 200, body: sentMessage },
  ...peopleRead,
}

const threadEmpty: Scenario = {
  'GET /chat/threads/{thread_id}': { status: 200, body: thread },
  'GET /chat/threads/{thread_id}/messages': {
    status: 200,
    body: { items: [], page_info: { next_cursor: null } },
  },
}

// ---- T1504: the cards thread (thr_cards) ------------------------------
// Six Kroker card messages (every wire kind, one per confirm label), the
// thread's run, and three decisions riding the thread: an open gate.task
// with THREE facts (the two-row cap is provable), an open clarify, and a
// closed budget whose answered record feeds the decided strip.

const CARDS_ID = 'thr_cards'

const cardsThread: Thread = {
  id: CARDS_ID,
  project_id: BILLING.id,
  title: 'Export cards run',
  visibility: 'project',
  pinned: false,
  participants: [
    { thread_id: CARDS_ID, person: ANN },
    {
      thread_id: CARDS_ID,
      person: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana Reed' },
    },
    { thread_id: CARDS_ID, person: { id: 'kroker', kind: 'kroker', display_name: 'Kroker' } },
  ],
  run_id: 'run_cards_01',
  created_at: '2026-01-15T08:55:00Z',
  last_message_at: '2026-01-15T09:13:00Z',
}

const cardsMessage = (
  id: string,
  _kind: NonNullable<Message['card']>['kind'],
  createdAt: string,
  card: NonNullable<Message['card']>,
): Message => ({
  id,
  thread_id: CARDS_ID,
  kind: 'card',
  principal: { id: 'kroker', kind: 'kroker' },
  text: 'Proposed: nothing runs until you confirm.',
  created_at: createdAt,
  card,
})

const cardMessages: Message[] = [
  cardsMessage('msg_cards_1', 'queue_work', '2026-01-15T09:00:00Z', {
    id: 'crd_cards_1',
    thread_id: CARDS_ID,
    kind: 'queue_work',
    title: 'Queue work: Retry the Linear export',
    rows: ['Work: Retry the Linear export', 'Graph: default', 'Mode: chain', 'Budget: $20'],
    action: { kind: 'queue_work', arguments: {} },
    state: 'proposed',
    confirmed_by: null,
    confirmed_at: null,
  }),
  cardsMessage('msg_cards_2', 'create_graph', '2026-01-15T09:03:00Z', {
    id: 'crd_cards_2',
    thread_id: CARDS_ID,
    kind: 'create_graph',
    title: null,
    rows: ['Name: intake-only', 'Start from: blank', 'Opens: Design · draft until Save version'],
    action: { kind: 'create_graph', arguments: {} },
    state: 'proposed',
    confirmed_by: null,
    confirmed_at: null,
  }),
  cardsMessage('msg_cards_3', 'save_version', '2026-01-15T09:06:00Z', {
    id: 'crd_cards_3',
    thread_id: CARDS_ID,
    kind: 'save_version',
    title: null,
    rows: ['Graph: hotfix', 'Changes: 3 unsaved', 'Errors: 0'],
    action: { kind: 'save_version', arguments: {} },
    state: 'confirmed',
    confirmed_by: ANN,
    confirmed_at: '2026-01-15T09:05:00Z',
  }),
  cardsMessage('msg_cards_4', 'approve_deny_tool', '2026-01-15T09:10:00Z', {
    id: 'crd_cards_4',
    thread_id: CARDS_ID,
    kind: 'approve_deny_tool',
    title: null,
    rows: [
      'Run: run_cards_01 · code · T-04',
      'Rule: no-out-of-worktree-write · HARD',
      'Call: Write ../shared/schema.graphql',
    ],
    action: { kind: 'approve_deny_tool', arguments: {} },
    state: 'proposed',
    confirmed_by: null,
    confirmed_at: null,
  }),
  cardsMessage('msg_cards_5', 'apply_proposal', '2026-01-15T09:11:00Z', {
    id: 'crd_cards_5',
    thread_id: CARDS_ID,
    kind: 'apply_proposal',
    title: null,
    rows: [
      'Change: Reviewer approves everything',
      '−: 21 of 21 approved',
      '+: an independent check before merge',
    ],
    action: { kind: 'apply_proposal', arguments: {} },
    state: 'proposed',
    confirmed_by: null,
    confirmed_at: null,
  }),
  cardsMessage('msg_cards_6', 'navigate', '2026-01-15T09:13:00Z', {
    id: 'crd_cards_6',
    thread_id: CARDS_ID,
    kind: 'navigate',
    title: null,
    rows: ['Screen: Work', 'Opens the Work screen'],
    action: { kind: 'navigate', arguments: {} },
    state: 'cancelled',
    confirmed_by: null,
    confirmed_at: null,
  }),
]

// GET /runs/{run_id} — the `ok` example body of the generated handler
// (src/api/generated/msw/handlers.ts, work_getRun).
const runOk: Body<'/runs/{run_id}'> = {
  id: 'run_cards_01',
  project: { id: 'prj_billing_01', name: 'Billing', colour: '#4C6FFF' },
  mode: 'chain',
  source: 'chat',
  outcome: 'running',
  external_reference: null,
  title: 'Rate-limit the public API',
  where: ['plan'],
  graph_sha: '3f7a1c9e2b8d4a6f0c1e2b3a4d5f6e7a8b9c0d1e',
  graph_name: 'standard',
  started_by: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
  started_at: '2026-12-01T09:12:00Z',
  ended_at: null,
  elapsed_s: 9050.0,
  cost_usd: 4.12,
  budget_usd: 20,
  needs_me: false,
  waiting_on: null,
  rerun_of: null,
  state: 'running',
  progress: { done: 2, total: 7 },
  pipeline: 'default',
  budget_threshold_usd: 16,
  budget_crossings: 1,
  dev_note: 'max_fix_attempts=2, max_tool_escalations=1',
}

const cardsDecision = (overrides: Partial<Decision>): Decision => ({
  id: 'dec_cards',
  version: 1,
  kind: 'gate.task',
  label: 'Tests still failing',
  run_id: 'run_cards_01',
  project: BILLING,
  work_item: null,
  routed_role: 'tech_lead',
  waiting_on: [],
  title: 'Fix tax rounding test failures',
  lead: 'Unit tests failed after maximum fix attempts.',
  facts: [],
  answers: [],
  chat: null,
  also_sent_to: [],
  technical: {
    type: 'decision.opened',
    run: 'run_cards_01',
    node: 'gate.task',
    schema: 'EventHint',
    raw: {},
    policy_text: 'Tech lead decides this kind',
  },
  state: 'open',
  opened_at: '2026-01-15T09:00:00Z',
  no_answer_deadline: null,
  answered: null,
  ...overrides,
})

const cardsDecisions: Decision[] = [
  cardsDecision({
    id: 'dec_cards_task',
    kind: 'gate.task',
    label: 'Tests still failing',
    opened_at: '2026-01-15T09:07:00Z',
    waiting_on: [ANN, DANA],
    facts: [
      { zone: 'system', text: 'Tests: 2 failed in tax.spec.ts' },
      { zone: 'agent', text: 'Attempt: rounding half-up tried' },
      { zone: 'system', text: 'Agent: claude-sonnet-4-5' },
    ],
    answers: [
      { id: 'approve', label: 'Approve', requires_text: false },
      { id: 'revise', label: 'Revise with guidance', requires_text: true },
      { id: 'reject', label: 'Reject', requires_text: false },
    ],
  }),
  cardsDecision({
    id: 'dec_cards_clarify',
    kind: 'clarify',
    label: 'Question',
    opened_at: '2026-01-15T09:12:00Z',
    title: 'Which currency do credit notes use?',
    lead: 'The invoices mix EUR and USD today.',
    waiting_on: [DANA],
    facts: [{ zone: 'agent', text: 'Found: 4 credit notes, 2 currencies' }],
    answers: [{ id: 'send_answer', label: 'Send answer', requires_text: true }],
  }),
  cardsDecision({
    id: 'dec_cards_done',
    kind: 'budget',
    label: 'Over budget',
    title: 'Raise the ceiling for the export run',
    lead: 'Answered in the last review.',
    opened_at: '2026-01-15T09:02:00Z',
    state: 'closed',
    answers: [
      { id: 'add_10', label: 'Add $10', requires_text: false },
      { id: 'stop', label: 'Stop the run', requires_text: false },
    ],
    answered: {
      principal: ANN,
      channel: 'chat_confirm',
      outcome: 'add_10',
      text: null,
      at: '2026-01-15T09:04:00Z',
    },
    facts: [{ zone: 'system', text: 'Spend: $22.40 of $20.00' }],
  }),
]

const cardsOk: Scenario = {
  'GET /chat/threads/{thread_id}': { status: 200, body: cardsThread },
  'GET /chat/threads/{thread_id}/messages': {
    status: 200,
    body: { items: cardMessages, page_info: { next_cursor: null } },
  },
  'GET /runs/{run_id}': { status: 200, body: runOk },
  'GET /runs/{run_id}/decisions': {
    status: 200,
    body: { items: cardsDecisions, page_info: { next_cursor: null } },
  },
  ...peopleRead,
}

/** T1504 cards states: the cards thread, and the empty thread column. */
export const chatCards: Record<State, Scenario> = {
  ok: cardsOk,
  empty: {
    'GET /chat/threads/{thread_id}': { status: 200, body: cardsThread },
    'GET /chat/threads/{thread_id}/messages': {
      status: 200,
      body: { items: [], page_info: { next_cursor: null } },
    },
  },
  error: cardsOk,
  busy: cardsOk,
}

/** T1503 chat states: the populated thread and the empty thread column. */
export const chat: Record<State, Scenario> = {
  ok: threadOk,
  empty: threadEmpty,
  error: threadOk,
  busy: threadOk,
}
