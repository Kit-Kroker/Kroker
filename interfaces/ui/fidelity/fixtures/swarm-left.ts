import type { Body, Scenario } from './index'

// T2001: the swarm run's state (v14 §5.5; FR-SWM-030..032; FR-X-018). One
// swarm at its merge gate with a warned budget, five criteria in every
// verification, and a roster of four slots — internal, external, on
// behalf of someone, and one revoked.

type SwarmRun = Body<'/runs/{run_id}'>

const run: SwarmRun = {
  id: 'feature-search-dark-launch',
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
  mode: 'swarm',
  source: 'console',
  outcome: 'running',
  external_reference: null,
  title: 'Launch dark mode behind a flag',
  where: [],
  graph_sha: null,
  graph_name: null,
  started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
  started_at: '2026-12-01T09:12:00Z',
  ended_at: null,
  elapsed_s: 1200,
  cost_usd: 3.5,
  budget_usd: 20,
  needs_me: false,
  waiting_on: null,
  rerun_of: null,
  state: 'at_merge_gate',
  progress: { done: 5, total: 6 },
  criteria_verified: 2,
  criteria_total: 5,
  claims_used: 2,
  claims_max: 20,
  agents_active: 3,
  criteria: [
    {
      text: 'Every public endpoint answers within 200 ms',
      agent_says: 'done',
      verification: 'verified_by_person',
      verified_by: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
    },
    {
      text: 'Load test holds 500 requests a second',
      agent_says: 'done',
      verification: 'verified_by_kroker',
    },
    {
      text: 'No PII in the logs',
      agent_says: 'working',
      verification: 'not_verified',
    },
    {
      text: 'The flag ships off by default',
      agent_says: 'done',
      verification: 'undecided',
    },
    {
      text: 'The rollback script runs clean',
      agent_says: null,
      verification: 'check_failed',
    },
  ],
  roster: [
    {
      session_id: 'sess_01',
      agent: 'agt_builder_01',
      kind: 'internal',
      harness: 'opencode',
      role: 'builder',
      locked: true,
      family: 'anthropic',
      model: 'claude-sonnet',
      active: true,
      claim: 'the load test',
      spend_usd: 1.25,
    },
    {
      session_id: 'sess_02',
      agent: 'agt_reviewer_01',
      kind: 'external',
      harness: 'claude-code',
      role: 'reviewer',
      locked: false,
      family: 'zai',
      model: 'glm-5.3',
      active: true,
      claim: null,
      spend_usd: null,
    },
    {
      session_id: 'sess_03',
      agent: 'agt_builder_02',
      kind: 'internal',
      harness: 'opencode',
      role: 'builder',
      locked: false,
      family: 'zai',
      model: 'glm-5.3-air',
      active: true,
      claim: 'the export migration',
      spend_usd: 0.4,
      on_behalf_of: { id: 'usr_olga', kind: 'person', display_name: 'Olga' },
    },
    {
      session_id: 'sess_04',
      agent: 'agt_auditor_01',
      kind: 'internal',
      harness: 'cursor',
      role: 'auditor',
      locked: false,
      family: 'anthropic',
      model: 'claude-sonnet',
      active: false,
      claim: null,
      spend_usd: 0.1,
    },
  ],
  bounds: {
    budget_usd: 20,
    budget_used_usd: 18.2,
    max_claims: 20,
    claims_used: 2,
    wall_clock_h: 2,
    wall_clock_used_h: 0.4,
  },
  rejection: null,
  merge: { gate_open: true, pr_number: 4711, merged: false },
}

/** T2001 swarm-left state: the header, the criteria and the roster. */
export const swarmLeft: Record<'ok', Scenario> = {
  ok: {
    'GET /runs/{run_id}': { status: 200, body: run },
  },
}
