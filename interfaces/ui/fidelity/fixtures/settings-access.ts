import type { Body, Scenario } from './index'

// T1907: the agent access and quotas state (v14 §13.1; FR-CON-005,
// FR-BRN-014, FR-GW-020/021; FR-X-018). The tool matrix over two roles, the
// Brain spaces with the protected Lab rules, the nine-count quota set down
// to four rows, and the session counters.

type AgentAccess = Body<'/projects/{project_id}/agent-access'>
type Quotas = Body<'/projects/{project_id}/quotas'>
type BrainSpaces = Body<'/brain/spaces'>

const access: AgentAccess = {
  items: [
    { agent_role: 'builder', tool: 'github', level: 'write' },
    { agent_role: 'builder', tool: 'stripe', level: 'none' },
    { agent_role: 'builder', tool: 'slack', level: 'comment' },
    { agent_role: 'reviewer', tool: 'github', level: 'read' },
    { agent_role: 'reviewer', tool: 'linear', level: 'none' },
  ],
  etag: '"access-1"',
}

const spaces: BrainSpaces = {
  items: [
    {
      id: 'spc_specs',
      project: { id: 'prj_billing_01', name: 'Billing' },
      name: 'Specs',
      protected: false,
      cap_mb: 200,
      role_permissions: {
        researcher: { read: true, write: false },
        builder: { read: true, write: true },
        reviewer: { read: true, write: false },
        auditor: { read: true, write: false },
        coordinator: { read: true, write: true },
      },
      etag: '"spc-1"',
    },
    {
      id: 'spc_lab_rules',
      project: { id: 'prj_billing_01', name: 'Billing' },
      name: 'Lab rules',
      protected: true,
      cap_mb: null,
      role_permissions: {
        researcher: { read: true, write: false },
        builder: { read: true, write: false },
        reviewer: { read: true, write: false },
        auditor: { read: true, write: false },
        coordinator: { read: true, write: false },
      },
      etag: '"spc-lab"',
    },
  ],
  page: { next_cursor: null },
}

const quotas: Quotas = {
  items: [
    { scope: 'agent_session.claims_open', limit: 5, value: 3 },
    { scope: 'agent_session.tokens_per_day', limit: 6000000, value: 5000000 },
    { scope: 'swarm.budget_usd', limit: 80, value: 40 },
    { scope: 'project_day.brain_storage_mb', limit: 1000, value: 500 },
  ],
  etag: '"quotas-1"',
}

/** T1907 access/quotas state: the matrices and the quota table. */
export const settingsAccess: Record<'ok', Scenario> = {
  ok: {
    'GET /projects/{project_id}/agent-access': { status: 200, body: access },
    'GET /brain/spaces': { status: 200, body: spaces },
    'GET /projects/{project_id}/quotas': { status: 200, body: quotas },
    'GET /quotas/usage': {
      status: 200,
      body: {
        project: 'prj_billing_01',
        items: [
          { scope: 'session', scope_id: 'ses_1', counter: 'claims_open', used: 2, limit: 3 },
          {
            scope: 'session',
            scope_id: 'ses_2',
            counter: 'tokens_per_day',
            used: 3200000,
            limit: 5000000,
          },
        ],
      },
    },
  },
}
