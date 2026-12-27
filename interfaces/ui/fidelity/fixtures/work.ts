import type { Body, Scenario, State } from './index'

// T1701 work board states (v14 §4.1; P:1755-1809). Seven runs: a waiting
// chain in Building (needs_me), a running chain in Planning, a queued chain
// in Triage, a chain in Reviewing, two closed chains (one failed), and a
// running swarm in Swarms carrying criteria 2/3, 1 agent, claims 1/2. The
// ok state answers GET /runs with the full list for every query; the empty
// state serves an empty list so the filtered-empty column is provable.

type Run = Body<'/runs'>['items'][number]
type RunCounters = Body<'/runs/counters'>

const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' }
const PAT = { id: 'usr_pat_01', kind: 'person' as const, display_name: 'Pat' }

function run(overrides: Record<string, unknown> & { id: string }): Run {
  return {
    project: BILLING,
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: null,
    title: 'Work item',
    where: [],
    graph_sha: null,
    graph_name: 'default',
    started_by: PAT,
    started_at: '2026-01-15T09:00:00Z',
    ended_at: null,
    elapsed_s: 600,
    cost_usd: 1.5,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    ...overrides,
  } as Run
}

const runs: Run[] = [
  run({
    id: 'run_swm_01',
    mode: 'swarm',
    source: 'console',
    title: 'Sweep the flaky specs',
    criteria_verified: 2,
    criteria_total: 3,
    claims_used: 1,
    claims_max: 2,
    agents_active: 1,
    elapsed_s: 300,
    cost_usd: 0.8,
  }),
  run({
    id: 'run_wait_01',
    title: 'Fix the payment webhook',
    where: ['code'],
    needs_me: true,
    waiting_on: 'Ann Martin',
    elapsed_s: 4200,
  }),
  run({ id: 'run_plan_01', title: 'Plan the migration', where: ['plan'], elapsed_s: 1800 }),
  run({
    id: 'run_que_01',
    outcome: 'queued',
    title: 'Queue the nightly export',
    elapsed_s: 0,
    cost_usd: null,
  }),
  run({ id: 'run_rev_01', title: 'Review the schema change', where: ['review'], elapsed_s: 2700 }),
  run({
    id: 'run_done_01',
    outcome: 'completed',
    title: 'Close the billing report',
    elapsed_s: 3600,
  }),
  run({
    id: 'run_fail_01',
    outcome: 'failed',
    title: 'Fail the webhook migration',
    elapsed_s: 7200,
  }),
]

const counters: RunCounters = {
  all: runs.length,
  needs_me: 1,
  in_progress: 5,
  closed: 2,
  by_outcome: { running: 4, queued: 1, completed: 1, failed: 1 },
  by_mode: { chain: 6, swarm: 1 },
  by_source: { linear: 6, console: 1 },
  board: [
    { column: 'swarms', count: 1, need_you: 0 },
    { column: 'triage', count: 1, need_you: 0 },
    { column: 'planning', count: 1, need_you: 0 },
    { column: 'building', count: 1, need_you: 1 },
    { column: 'reviewing', count: 1, need_you: 0 },
    { column: 'closed', count: 2, need_you: 0 },
  ],
}

const workOk: Scenario = {
  'GET /runs/counters': { status: 200, body: counters },
  'GET /runs': { status: 200, body: { items: runs, next_cursor: null } },
}

const countersEmpty: RunCounters = {
  all: 0,
  needs_me: 0,
  in_progress: 0,
  closed: 0,
  by_outcome: {},
  by_mode: { chain: 0, swarm: 0 },
  by_source: {},
  board: [],
}

const workEmptyList: Scenario = {
  'GET /runs/counters': { status: 200, body: countersEmpty },
  'GET /runs': { status: 200, body: { items: [], next_cursor: null } },
}

/** T1701 work states: the seven runs, and the empty board. */
export const work: Record<State, Scenario> = {
  ok: workOk,
  empty: workEmptyList,
  error: workOk,
  busy: workOk,
}
