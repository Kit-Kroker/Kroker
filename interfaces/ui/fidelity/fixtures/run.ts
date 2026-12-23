import type { Body, Scenario } from './index'

// T1801 run frame states (v14 §5.1; FR-RUN-001). One chain run, run_cards_01,
// in three states: running (2 of 7 nodes, $4.12, $20 limit, the standard
// graph), waiting on you (the tool-escalation decision, unpriced, no limit)
// and completed (7 of 7). Each state answers the run's four reads statically.

type Run = Body<'/runs/{run_id}'>
type RunGraph = Body<'/runs/{run_id}/graph'>
type DecisionList = Body<'/runs/{run_id}/decisions'>
type Decision = DecisionList['items'][number]

const RUN_ID = 'run_cards_01'
const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana' }
const SHA = '3f7a1c9e2b8d4a6f0c1e2b3a4d5f6e7a8b9c0d1e'

function runFrame(overrides: Record<string, unknown>): Run {
  return {
    id: RUN_ID,
    project: BILLING,
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: 'ENG-412',
    title: 'CSV export for billing reports',
    where: ['code'],
    graph_sha: SHA,
    graph_name: 'standard',
    started_by: DANA,
    started_at: '2026-01-15T09:00:00Z',
    ended_at: null,
    elapsed_s: 9050,
    cost_usd: 4.12,
    budget_usd: 20,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    state: 'running',
    progress: { done: 2, total: 7 },
    pipeline: 'default',
    budget_threshold_usd: null,
    budget_crossings: 0,
    dev_note: null,
    ...overrides,
  } as Run
}

function node(
  id: string,
  type: string,
  kind: string,
  status: RunGraph['nodes'][number]['status'],
  ports: string[] = [],
  purpose: string | null = null,
): RunGraph['nodes'][number] {
  return {
    id,
    type,
    kind,
    status,
    purpose,
    activations: { attempts: status === 'pending' ? 0 : 1, durations_s: [4] },
    model: { configured: 'glm', answered: 'glm', defect_note: null },
    artifacts: [],
    ports,
  } as RunGraph['nodes'][number]
}

// T1803: the code node carries the inspector's extras — a model defect
// (configured != answered), one emitted claim-check ref, two ports and two
// activations.
function codeNode(status: RunGraph['nodes'][number]['status']): RunGraph['nodes'][number] {
  return {
    id: 'code',
    type: 'code',
    kind: 'harness',
    status,
    purpose: 'Write the export endpoint',
    activations: { attempts: 2, durations_s: [30, 45] },
    model: { configured: 'glm', answered: 'claude', defect_note: null },
    artifacts: ['claim:plan.json'],
    ports: ['done', 'blocked'],
  } as RunGraph['nodes'][number]
}

// The whole canvas per state (v14 §5.1; the contract holds NODE IDS in
// outcome_sinks). A gate node, a revise edge back into code, a blocked node
// in the waiting state, a traversed stage edge into the active code node in
// the running state; the completed state closes the run into 'completed'.
function graphFor(state: 'running' | 'waiting' | 'completed'): RunGraph {
  const codeStatus = state === 'running' ? 'active' : state === 'waiting' ? 'blocked' : 'done'
  return {
    run_id: RUN_ID,
    graph_sha: SHA,
    graph_name: 'standard',
    nodes: [
      node('intake', 'intake', 'kroker', 'done', [], 'Read the task and pick the stage'),
      node('plan', 'plan', 'kroker', 'done', [], 'Draft the plan'),
      codeNode(codeStatus),
      node('gate.merge', 'gate.merge', 'gate', state === 'completed' ? 'done' : 'pending'),
      node('review', 'review', 'kroker', 'pending', ['done']),
    ],
    edges: [
      { from: 'intake', to: 'plan', kind: 'stage', traversed: true },
      { from: 'plan', to: 'code', kind: 'stage', traversed: true },
      { from: 'code', to: 'review', kind: 'stage', traversed: state === 'completed' },
      { from: 'code', to: 'gate.merge', kind: 'stage', traversed: state === 'completed' },
      { from: 'review', to: 'code', kind: 'revise', traversed: state === 'waiting' },
    ],
    outcome_sinks: ['review'],
    active_path: state === 'completed' ? [] : ['intake', 'plan', 'code'],
    execution_closed: state === 'completed',
    close_status: state === 'completed' ? 'completed' : null,
  } as RunGraph
}

const pinnedDoc = {
  sha: SHA,
  nodes: [
    { id: 'intake', type: 'trigger', ports: [] },
    { id: 'plan', type: 'trigger', ports: [] },
    { id: 'code', type: 'trigger', ports: [] },
    { id: 'gate.merge', type: 'gate', ports: [] },
    { id: 'review', type: 'terminal', ports: [] },
  ],
  edges: [
    { from: 'intake', to: 'plan' },
    { from: 'plan', to: 'code' },
    { from: 'code', to: 'gate.merge' },
    { from: 'review', to: 'code', max_traversals: 2 },
  ],
}

const toolDecision: Decision = {
  id: 'dec_run_tool_01',
  version: 3,
  kind: 'tool.escalation',
  label: 'Tool escalation',
  run_id: RUN_ID,
  project: BILLING,
  work_item: 'T-04',
  routed_role: 'tech_lead',
  waiting_on: [DANA],
  title: 'Tool escalation on code',
  lead: 'The code agent asked for a tool the run does not carry.',
  facts: [
    { zone: 'system', text: 'Tool: deploy.keys.read' },
    { zone: 'agent', text: 'Attempt: publish the export bundle' },
  ],
  answers: [
    { id: 'approve', label: 'Approve', requires_text: false },
    { id: 'deny', label: 'Deny', requires_text: true },
  ],
  chat: null,
  also_sent_to: [],
  technical: {
    type: 'decision.opened',
    run: RUN_ID,
    node: 'gate.tool_escalation',
    schema: 'EventHint',
    raw: {},
    policy_text: 'Tech lead decides this kind',
  },
  state: 'open',
  opened_at: '2026-01-15T09:07:00Z',
  no_answer_deadline: null,
  answered: null,
}

const reads = (
  body: Run,
  decisions: Decision[],
  state: 'running' | 'waiting' | 'completed',
): Scenario => ({
  'GET /runs/{run_id}': { status: 200, body },
  'GET /runs/{run_id}/graph': { status: 200, body: graphFor(state) },
  'GET /graphs/{sha}': { status: 200, body: pinnedDoc },
  'GET /runs/{run_id}/decisions': {
    status: 200,
    body: { items: decisions, page_info: { next_cursor: null } },
  },
  'GET /agent-connections': { status: 200, body: { items: [], page_info: { next_cursor: null } } },
  'GET /runs/{run_id}/board/tasks': {
    status: 200,
    body: {
      items: [
        {
          id: 'T-04',
          title: 'Write the export endpoint',
          status: 'claimed',
          claim: {
            id: 'clm_1',
            claimer: 'ses_live_01',
            fencing_value: 1,
            lease_expires_at: '2026-01-15T20:00:00Z',
            released_at: null,
          },
          diverged: false,
        },
        {
          id: 'T-05',
          title: 'Wire the CSV writer',
          status: 'open',
          claim: null,
          diverged: false,
        },
        {
          id: 'T-06',
          title: 'Post the export evidence',
          status: 'evidence_posted',
          claim: {
            id: 'clm_2',
            claimer: 'ses_other_02',
            fencing_value: 2,
            lease_expires_at: '2026-01-15T20:00:00Z',
            released_at: '2026-01-15T10:00:00Z',
          },
          diverged: true,
        },
        {
          id: 'T-07',
          title: 'Verify the export output',
          status: 'verified',
          claim: null,
          diverged: false,
        },
      ],
      page: { next_cursor: null },
    },
  },
  'GET /runs/{run_id}/sessions/{session_id}/events': {
    status: 200,
    body: {
      items: [
        {
          type: 'model_turn',
          at: '2026-01-15T09:00:00Z',
          turn: 1,
          payload: { text: 'Scaffolding the export endpoint.' },
        },
        {
          type: 'tool_call',
          at: '2026-01-15T09:01:00Z',
          turn: 1,
          payload: { tool: 'deploy.keys.read', target: 'vault' },
        },
        {
          type: 'tool_denied',
          at: '2026-01-15T09:02:00Z',
          turn: 1,
          payload: { rule: 'work.deploy' },
        },
        {
          type: 'file_write',
          at: '2026-01-15T09:03:00Z',
          turn: 2,
          payload: { path: 'src/export.ts' },
        },
      ],
    },
  },
})

const runningFrame = runFrame({})
const waitingFrame = runFrame({
  state: 'waiting_on_you',
  needs_me: true,
  waiting_on: 'Dana',
  cost_usd: null,
  budget_usd: null,
  waiting_decision: { id: 'dec_run_tool_01', version: 3 },
})
const completedFrame = runFrame({
  state: 'completed',
  outcome: 'completed',
  progress: { done: 7, total: 7 },
  ended_at: '2026-01-15T11:40:00Z',
})

/** T1801/T1802 run states: the whole canvas per state, the pinned document with it. */
export const run: Record<'running' | 'waiting' | 'completed', Scenario> = {
  running: reads(runningFrame, [], 'running'),
  waiting: reads(waitingFrame, [toolDecision], 'waiting'),
  completed: reads(completedFrame, [], 'completed'),
}
