import type { Body, Scenario } from './index'

// T2002: the swarm centre and right columns' state (v14 §5.5; FR-SWM-033..036;
// FR-X-018). One swarm at its merge gate with all criteria verified, five
// board tasks across the five statuses, three activity rows and the merge
// decision waiting on the Tech lead — plus the paused-on-Brain variant.

type SwarmRun = Body<'/runs/{run_id}'>
type DecisionList = Body<'/runs/{run_id}/decisions'>

type DataBody<
  Path extends
    keyof import('../../../dashboard/frontend/src/api/generated/data-plane/schema').paths,
> = import('../../../dashboard/frontend/src/api/generated/data-plane/schema').paths[Path] extends {
  get: { responses: { 200: { content: { 'application/json': infer B } } } }
}
  ? B
  : never

type TaskList = DataBody<'/runs/{run_id}/board/tasks'>
type ActivityList = DataBody<'/runs/{run_id}/activity'>

const RUN_ID = 'feature-search-dark-launch'

const base: SwarmRun = {
  id: RUN_ID,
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
  criteria_total: 2,
  claims_used: 2,
  claims_max: 20,
  agents_active: 3,
  criteria: [
    {
      text: 'Every public endpoint answers within 200 ms',
      agent_says: 'done',
      verification: 'verified_by_person',
      verified_by: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann' },
    },
    {
      text: 'Load test holds 500 requests a second',
      agent_says: 'done',
      verification: 'verified_by_kroker',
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

const paused: SwarmRun = {
  ...base,
  state: 'paused_on_brain_edit',
  merge: null,
  rejection: 'builder-2 read flagged v7 in the Brain notes',
}

const decisions: DecisionList = {
  items: [
    {
      id: 'dec_merge_1',
      version: 1,
      kind: 'gate.merge',
      label: 'Merge gate',
      run_id: RUN_ID,
      project: { id: 'prj_billing_01', name: 'Billing' },
      work_item: null,
      routed_role: 'tech_lead',
      waiting_on: [{ id: 'usr_ann_01', kind: 'person', display_name: 'Ann' }],
      also_sent_to: [],
      title: 'Approve merge?',
      chat: null,
      no_answer_deadline: null,
      answered: null,
      lead: 'All criteria verified',
      facts: [{ zone: 'system', text: '2 of 2 criteria verified' }],
      answers: [
        { id: 'approve', label: 'Approve merge', requires_text: false },
        { id: 'reject', label: 'Reject', requires_text: true },
      ],
      technical: {
        type: 'gate.merge',
        run: RUN_ID,
        node: 'review',
        schema: 'MergeGate',
        raw: {},
        policy_text: 'The Tech lead decides the merge.',
      },
      state: 'open',
      opened_at: '2026-12-01T10:00:00Z',
    },
  ],
  next_cursor: null,
}

const tasks: TaskList = {
  items: [
    {
      id: 'T-01',
      title: 'Write the export endpoint',
      status: 'open',
      claim: null,
      diverged: false,
      etag: '"t-1"',
    },
    {
      id: 'T-02',
      title: 'Wire the CSV writer',
      status: 'claimed',
      claim: {
        id: 'clm_1',
        claimer: 'ses_01',
        fencing_value: 1,
        lease_expires_at: '2026-12-01T11:30:00Z',
        released_at: null,
      },
      diverged: false,
      etag: '"t-2"',
    },
    {
      id: 'T-03',
      title: 'Post the export evidence',
      status: 'evidence_posted',
      claim: null,
      diverged: false,
      etag: '"t-3"',
    },
    {
      id: 'T-04',
      title: 'Verify the export output',
      status: 'verified',
      claim: null,
      diverged: true,
      etag: '"t-4"',
    },
    {
      id: 'T-05',
      title: 'Fix the flaky rollback test',
      status: 'rejected',
      claim: null,
      diverged: false,
      etag: '"t-5"',
    },
  ],
  page: { next_cursor: null },
}

const activity: ActivityList = {
  items: [
    {
      time: '2026-12-01T10:00:00Z',
      principal: 'kroker',
      glyph: '■',
      text: 'T-04 moved to Verified',
    },
    {
      time: '2026-12-01T10:05:00Z',
      principal: 'usr_ann_01',
      glyph: '✕',
      text: 'The export failed on row 9',
    },
    {
      time: '2026-12-01T10:09:00Z',
      principal: 'ses_01',
      glyph: '✎',
      text: 'claimed T-02',
    },
  ],
}

/** T2002 swarm-board states: the gate, and the paused-on-Brain variant. */
export const swarmBoard: Record<'ok' | 'paused', Scenario> = {
  ok: {
    'GET /runs/{run_id}': { status: 200, body: base },
    'GET /runs/{run_id}/decisions': { status: 200, body: decisions },
    'GET /runs/{run_id}/board/tasks': { status: 200, body: tasks },
    'GET /runs/{run_id}/activity': { status: 200, body: activity },
  },
  paused: {
    'GET /runs/{run_id}': { status: 200, body: paused },
    'GET /runs/{run_id}/decisions': { status: 200, body: decisions },
    'GET /runs/{run_id}/board/tasks': { status: 200, body: tasks },
    'GET /runs/{run_id}/activity': { status: 200, body: activity },
  },
}
