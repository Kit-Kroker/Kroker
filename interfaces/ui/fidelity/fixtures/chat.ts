import type { Body, Scenario, State } from './index'

// T1503 chat state (v14 §2.2; FR-CHT-001). One Billing thread, 'Retry
// Linear webhooks', three participants (Ann, Dana and Kroker), and five
// messages in order: a two-line person message, a Kroker message holding a
// queue_work card, an agent message (dev agent · opencode · T-04), a system
// line, and a long unbroken word that must never widen the thread.

type Thread = Body<'/chat/threads/{thread_id}'>
type MessageList = Body<'/chat/threads/{thread_id}/messages'>
type Message = MessageList['items'][number]

const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' }
const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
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

const threadOk: Scenario = {
  'GET /chat/threads/{thread_id}': { status: 200, body: thread },
  'GET /chat/threads/{thread_id}/messages': {
    status: 200,
    body: { items: messages, page_info: { next_cursor: null } },
  },
  'POST /chat/threads/{thread_id}/messages': { status: 200, body: sentMessage },
}

const threadEmpty: Scenario = {
  'GET /chat/threads/{thread_id}': { status: 200, body: thread },
  'GET /chat/threads/{thread_id}/messages': {
    status: 200,
    body: { items: [], page_info: { next_cursor: null } },
  },
}

/** T1503 chat states: the populated thread and the empty thread column. */
export const chat: Record<State, Scenario> = {
  ok: threadOk,
  empty: threadEmpty,
  error: threadOk,
  busy: threadOk,
}
