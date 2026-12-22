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

const graph: RunGraph = {
  run_id: RUN_ID,
  graph_sha: SHA,
  graph_name: 'standard',
  nodes: [
    {
      id: 'intake',
      type: 'intake',
      kind: 'kroker',
      status: 'done',
      purpose: 'Read the task and pick the stage',
      activations: { attempts: 1, durations_s: [4] },
      model: { configured: 'glm', answered: 'glm', defect_note: null },
      artifacts: [],
      ports: [],
    },
    {
      id: 'code',
      type: 'code',
      kind: 'harness',
      status: 'active',
      purpose: 'Write the export endpoint',
      activations: { attempts: 2, durations_s: [30, 45] },
      model: { configured: 'glm', answered: 'glm', defect_note: null },
      artifacts: [],
      ports: [],
    },
    {
      id: 'merge',
      type: 'merge',
      kind: 'kroker',
      status: 'pending',
      activations: { attempts: 0, durations_s: [] },
      model: { configured: 'glm', answered: 'glm', defect_note: null },
      artifacts: [],
      ports: [],
    },
  ],
  edges: [
    { from: 'intake', to: 'code', kind: 'stage', traversed: true },
    { from: 'code', to: 'merge', kind: 'stage', traversed: false },
  ],
  outcome_sinks: ['completed', 'rejected', 'failed', 'escalated'],
  active_path: ['intake', 'code'],
  execution_closed: false,
  close_status: null,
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

const reads = (body: Run, decisions: Decision[]): Scenario => ({
  'GET /runs/{run_id}': { status: 200, body },
  'GET /runs/{run_id}/graph': { status: 200, body: graph },
  'GET /runs/{run_id}/decisions': {
    status: 200,
    body: { items: decisions, page_info: { next_cursor: null } },
  },
  'GET /agent-connections': { status: 200, body: { items: [], page_info: { next_cursor: null } } },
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

/** T1801 run states: the running frame, the waiting frame, the completed frame. */
export const run: Record<'running' | 'waiting' | 'completed', Scenario> = {
  running: reads(runningFrame, []),
  waiting: reads(waitingFrame, [toolDecision]),
  completed: reads(completedFrame, []),
}
