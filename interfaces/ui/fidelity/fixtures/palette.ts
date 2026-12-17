import type { Body, Scenario } from './index'

// T1404 palette state (v14 §1.2). The scenario override serves one static
// body per endpoint, so the swarm query and the recent-runs query cannot
// differ: the live swarm alone goes in `GET /runs` (the shell's swarm
// reader must find exactly one swarm), and the chain run reaches the shell
// through its chat thread's `GET /runs/{run_id}` lookup instead — it is
// the run "Open run board" hints. The newest-vs-older and done-run decoys
// live in P7Shell.test.ts, whose handler can read the query.

type Run = Body<'/runs'>['items'][number]
type Thread = Body<'/chat/threads'>['items'][number]
type Shipped = Body<'/graphs/shipped'>

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }

/** `minutes` before the harness's frozen clock. */
const ago = (minutes: number) =>
  new Date(Date.parse('2026-01-15T12:00:00Z') - minutes * 60_000).toISOString()

function chainRun(id: string, started: number): Run {
  return {
    id,
    project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: 'LIN-418',
    title: 'Retry Linear webhooks on a 5xx',
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: ANN,
    started_at: ago(started),
    ended_at: null,
    elapsed_s: 120.0,
    cost_usd: 0.1,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
  }
}

function swarmRun(id: string, started: number): Run {
  return {
    id,
    project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
    mode: 'swarm',
    source: 'chat',
    outcome: 'running',
    external_reference: null,
    title: 'Sweep the docs for stale links',
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: ANN,
    started_at: ago(started),
    ended_at: null,
    elapsed_s: 90.0,
    cost_usd: 0.2,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    criteria_verified: 1,
    criteria_total: 3,
    claims_used: 2,
    claims_max: 5,
    agents_active: 2,
  }
}

function thread(id: string, runId: string | null, minutes: number): Thread {
  return {
    id,
    project_id: 'prj_billing_01',
    title: 'Rate-limit the public API',
    visibility: 'project',
    pinned: false,
    participants: [],
    run_id: runId,
    created_at: ago(minutes + 30),
    last_message_at: ago(minutes),
  }
}

const shipped: Shipped = {
  graphs: [
    { name: 'Intake Triage', sha: 'sha_intake', nodes: 6, gates: 2, edges: 7 },
    { name: 'Docs Rollout', sha: 'sha_docs', nodes: 4, gates: 1, edges: 5 },
  ],
  checks: [],
  sections: [],
}

/**
 * T1404 palette state: the tenant is Acme, one live swarm and one running
 * chain run feed the palette, and two shipped graphs feed the design rows.
 */
export const palette: Scenario = {
  'GET /me': {
    status: 200,
    body: {
      principal: ANN,
      projects: [
        {
          project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
          description: 'Invoices, dunning and gateway',
          role: 'owner',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    },
  },
  'GET /company': {
    status: 200,
    body: { id: 'cmp_acme', name: 'Acme' },
  },
  'GET /runs': {
    status: 200,
    body: {
      items: [swarmRun('swm_live', 120)],
      next_cursor: null,
    },
  },
  'GET /runs/{run_id}': {
    status: 200,
    body: chainRun('run_board', 60),
  },
  'GET /graphs/shipped': {
    status: 200,
    body: shipped,
  },
  'GET /agent-connections': {
    status: 200,
    body: {
      items: [
        {
          id: 'ses_bld_01',
          avatar: 'CC',
          client: 'claude_code',
          internal: false,
          on_behalf_of: 'usr_ann_01',
          project: { id: 'prj_billing_01', name: 'Billing' },
          created_at: ago(600),
          role: 'builder',
          model_family: 'claude',
          family_verified: false,
          tools: ['board.read'],
          state: 'live',
        },
        {
          id: 'ses_rev_01',
          avatar: 'CX',
          client: 'codex_cli',
          internal: false,
          on_behalf_of: 'usr_dana',
          project: { id: 'prj_billing_01', name: 'Billing' },
          created_at: ago(600),
          role: 'reviewer',
          model_family: 'glm',
          family_verified: false,
          tools: ['board.read'],
          state: 'live',
        },
      ],
      page: { next_cursor: null },
    },
  },
  'GET /chat/threads': {
    status: 200,
    body: {
      items: [thread('t_board', 'run_board', 30), thread('t_plain', null, 90)],
      page_info: { next_cursor: null },
    },
  },
}
