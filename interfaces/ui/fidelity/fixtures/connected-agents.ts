import type { Body, Scenario } from './index'
import type { components } from '../../../dashboard/frontend/src/api/generated/control-plane/schema'

// T2005: the Connected-agents tab's state (v14 §8.5; FR-GW-002, FR-GW-008,
// FR-GW-015..017; FR-X-018). Three sessions — live, waiting, revoked — the
// live one's claims counter, and the people directory for the behalf names.

type DataBody<
  Path extends
    keyof import('../../../dashboard/frontend/src/api/generated/data-plane/schema').paths,
> = import('../../../dashboard/frontend/src/api/generated/data-plane/schema').paths[Path] extends {
  get: { responses: { 200: { content: { 'application/json': infer B } } } }
}
  ? B
  : never

type AgentConnection = components['schemas']['AgentConnection']
type Connections = Body<'/agent-connections'>
type People = Body<'/people'>
type Usage = DataBody<'/quotas/usage'>

const sessions: AgentConnection[] = [
  {
    id: 'ses_live_01',
    client: 'claude_code',
    internal: true,
    on_behalf_of: 'usr_ann_01',
    project: { id: 'prj_billing_01', name: 'Billing' },
    created_at: '2026-01-15T09:30:00Z',
    role: 'builder',
    model_family: 'claude',
    family_verified: true,
    tools: ['board.read', 'brain.read', 'repo.write (own branch)', 'tests.run', 'sandbox.run'],
    state: 'live',
  },
  {
    id: 'ses_wait_01',
    client: 'codex_cli',
    internal: false,
    on_behalf_of: 'prj_billing_01',
    project: { id: 'prj_billing_01', name: 'Billing' },
    created_at: '2026-01-14T16:45:00Z',
    role: 'researcher',
    model_family: 'gpt',
    family_verified: false,
    tools: ['board.read', 'brain.read', 'board.claim', 'sandbox.run'],
    state: 'waiting_for_first_call',
  },
  {
    id: 'ses_off_01',
    client: 'cursor',
    internal: true,
    on_behalf_of: 'usr_ann_01',
    project: { id: 'prj_billing_01', name: 'Billing' },
    created_at: '2026-01-10T10:00:00Z',
    role: 'auditor',
    model_family: 'cursor',
    family_verified: false,
    tools: ['board.read', 'metrics.read'],
    state: 'revoked',
    revoked_at: '2026-01-14T18:00:00Z',
  },
]

const connections: Connections = {
  items: sessions,
  page: { next_cursor: null },
}

const usage: Usage = {
  project: 'prj_billing_01',
  items: [
    {
      scope: 'session',
      scope_id: 'ses_live_01',
      counter: 'claims_open',
      window: '2026-01-15T00:00:00Z',
      used: 2,
      limit: 5,
    },
  ],
}

const people: People = {
  items: [
    {
      id: 'usr_ann_01',
      email: 'ann@kroker.io',
      display_name: 'Ann',
      title: 'Engineering manager',
      projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'tech_lead' }],
    },
  ],
  next_cursor: null,
}

/** T2005 connected-agents state: sessions, the claims counter, people. */
export const connectedAgents: Record<'ok', Scenario> = {
  ok: {
    'GET /agent-connections': { status: 200, body: connections },
    'GET /quotas/usage': { status: 200, body: usage },
    'GET /people': { status: 200, body: people },
  },
}

// T2202: the consistency sweep's connectedAgents state variants.
export const connectedAgentsEmpty: Scenario = {
  ...connectedAgents.ok,
  'GET /agent-connections': { status: 200, body: { items: [], page: { next_cursor: null } } },
}
export const connectedAgentsError: Scenario = {
  ...connectedAgents.ok,
  'GET /agent-connections': {
    status: 500,
    body: { detail: 'down for the sweep', title: 'internal' },
  },
}
