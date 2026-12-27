import type { Body, Scenario } from './index'

// T1905: the metrics screen's state (v14 §12; FR-RD-010..014, AS-RD-02,
// AS-RD-03; FR-X-018). One project's 30 days: two KPIs measured and two
// not, five weeks of closed runs, run time over seven stages, three
// sources, chain scored and swarm not, waits by role, three open proposals
// and a lab health with three named tiles.

type Kpis = Body<'/metrics/kpis'>
type ClosedRuns = Body<'/metrics/closed-runs'>
type RunTime = Body<'/metrics/run-time'>
type BySource = Body<'/metrics/by-source'>
type ChainVsSwarm = Body<'/metrics/chain-vs-swarm'>
type DecisionWaits = Body<'/metrics/decisions'>

const PROJECT = { id: 'prj_billing', name: 'Billing' }

const kpis: Kpis = {
  period: '30d',
  project: PROJECT,
  finished_without_person: { value: 37, unit: 'runs', sparkline: [20, 30, 37], delta: 4 },
  cost_per_merged_pr: { value: 12.02, unit: 'usd', sparkline: [14, 12.02], delta: -0.31 },
  merged_prs_per_week: { value: null, unit: 'runs_per_week', sparkline: [], delta: null },
  median_wait_on_you: { value: null, unit: 'seconds', sparkline: [900, 450], delta: -120 },
}

const closedRuns: ClosedRuns = {
  project: PROJECT,
  weeks: [
    { week_start: '2026-11-17', by_outcome: { completed: 2 }, total: 2 },
    { week_start: '2026-11-24', by_outcome: { completed: 3, escalated: 1, revised: 2 }, total: 6 },
    { week_start: '2026-12-01', by_outcome: { failed: 1 }, total: 1 },
    { week_start: '2026-12-08', by_outcome: { completed: 4, rejected: 1 }, total: 5 },
    { week_start: '2026-12-15', by_outcome: { completed: 1 }, total: 1 },
  ],
}

const runTime: RunTime = {
  period: '30d',
  project: PROJECT,
  runs: 24,
  total_s: 50100,
  median_run_s: 4500,
  stages: [
    { stage: 'code', elapsed_s: 15600, share: 0.31 },
    { stage: 'review', elapsed_s: 10000, share: 0.2 },
    { stage: 'qa', elapsed_s: 7500, share: 0.15 },
    { stage: 'planning', elapsed_s: 6000, share: 0.12 },
    { stage: 'architecture', elapsed_s: 5000, share: 0.1 },
    { stage: 'quality_gate', elapsed_s: 3500, share: 0.07 },
    { stage: 'intake', elapsed_s: 2500, share: 0.05 },
  ],
}

const bySource: BySource = {
  period: '30d',
  project: PROJECT,
  sources: [
    {
      source: 'console',
      runs: 20,
      merged: 15,
      unpriced_runs: 0,
      cost_usd: { amount: 151.8, currency: 'USD' },
    },
    { source: 'github', runs: 8, merged: 6, unpriced_runs: 2, cost_usd: null },
    { source: 'chat', runs: 5, merged: 0, unpriced_runs: 0, cost_usd: null },
  ],
}

const chainVsSwarm: ChainVsSwarm = {
  period: '30d',
  project: PROJECT,
  chain: {
    cases: 12,
    verified_share: 0.81,
    rework: 1.5,
    merged: 9,
    cost_usd: { amount: 120.2, currency: 'USD' },
  },
  swarm: { cases: 12, verified_share: null, rework: null, merged: 0, cost_usd: null },
}

const decisions: DecisionWaits = {
  period: '30d',
  project: PROJECT,
  decisions: 18,
  median_s: 5400,
  p90_s: 9000,
  by_role: {
    owner: { median_s: null, p90_s: null, decisions: 0 },
    tech_lead: { median_s: 7200, p90_s: 9600, decisions: 7 },
    product_owner: { median_s: null, p90_s: null, decisions: 0 },
    developer: { median_s: 3600, p90_s: 5400, decisions: 5 },
    designer: { median_s: null, p90_s: null, decisions: 0 },
    qa: { median_s: null, p90_s: null, decisions: 0 },
    viewer: { median_s: null, p90_s: null, decisions: 0 },
  },
}

const proposals = {
  items: [
    { id: 'prp_1', state: 'not_measured' },
    { id: 'prp_2', state: 'measuring' },
    { id: 'prp_3', state: 'measured' },
    { id: 'prp_4', state: 'applied' },
  ],
  next_cursor: null,
}

/** T1905 metrics state: one project's 30 days, every block carrying data. */
export const metricsOk: Record<'ok', Scenario> = {
  ok: {
    'GET /metrics/kpis': { status: 200, body: kpis },
    'GET /metrics/closed-runs': { status: 200, body: closedRuns },
    'GET /metrics/run-time': { status: 200, body: runTime },
    'GET /metrics/by-source': { status: 200, body: bySource },
    'GET /metrics/chain-vs-swarm': { status: 200, body: chainVsSwarm },
    'GET /metrics/decisions': { status: 200, body: decisions },
    'GET /proposals': { status: 200, body: proposals },
    'GET /lab/health': {
      status: 200,
      body: {
        as_of: '2026-01-15T03:00:00Z',
        tiles: [
          { key: 'hidden_score', series: [{ date: '2026-01-14', value: 0.82 }] },
          { key: 'gap', series: [{ date: '2026-01-14', value: null }] },
          { key: 'gate_refusals', series: [] },
          { key: 'flagged_share', series: [] },
          { key: 'cost_per_point', series: [] },
          { key: 'island_diversity', series: [] },
        ],
      },
    },
  },
}

// T2202: the consistency sweep's metricsOk state variants.
export const metricsOkError: Scenario = {
  ...metricsOk.ok,
  'GET /metrics/kpis': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
