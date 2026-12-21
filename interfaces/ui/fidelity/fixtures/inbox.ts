import type { Body, Scenario, State } from './index'

// T1602 decision states (v14 §3, both decision tables; FR-DEC-*). One OPEN
// decision per catalogue kind with its exact label and answers, one
// answered decision, and one unknown kind ('x.future') that must render
// without invented outcomes. The labels are the catalogue's fixed words;
// the answer ids are workflow strings (the fixture's own choice).

type Decision = Body<'/decisions'>['items'][number]
type Answer = Decision['answers'][number]

const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' }
const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana Reed' }

const answers = (specs: Array<[string, string, boolean]>): Answer[] =>
  specs.map(([id, label, requires_text]) => ({ id, label, requires_text }))

interface Spec {
  id: string
  kind: Decision['kind']
  label: string
  title: string
  lead: string
  answers: Answer[]
  extras?: Partial<Decision>
}

const SPECS: Spec[] = [
  {
    id: 'dec_tool_01',
    kind: 'tool.escalation',
    label: 'Needs permission',
    title: 'Allow the production shell step?',
    lead: 'The deploy step calls the shell outside its allow-list.',
    answers: answers([
      ['allow_once', 'Allow once', false],
      ['deny', 'Deny', false],
    ]),
    extras: {
      waiting_on: [],
      no_answer_deadline: '2026-12-20T09:00:00Z',
      facts: [
        { zone: 'system', text: 'Rule: shell steps need one approval' },
        { zone: 'agent', text: 'Command: pytest -q deploy/' },
      ],
    },
  },
  {
    id: 'dec_gate_task_01',
    kind: 'gate.task',
    label: 'Tests still failing',
    title: 'Fix tax rounding test failures',
    lead: 'Unit tests failed after maximum fix attempts.',
    answers: answers([
      ['approve', 'Approve', false],
      ['revise', 'Revise with guidance', true],
      ['reject', 'Reject', false],
    ]),
    extras: {
      facts: [
        { zone: 'system', text: 'Tests: 2 failed in tax.spec.ts' },
        { zone: 'agent', text: 'Attempt: rounding half-up tried' },
      ],
    },
  },
  {
    id: 'dec_budget_01',
    kind: 'budget',
    label: 'Over budget',
    title: 'Retry the Linear export',
    lead: 'The run crossed its ceiling during the export.',
    answers: answers([
      ['add_10', 'Add $10', false],
      ['stop', 'Stop the run', false],
    ]),
    extras: {
      facts: [{ zone: 'system', text: 'Spend: $22.40 of $20.00' }],
    },
  },
  {
    id: 'dec_gate_plan_01',
    kind: 'gate.plan',
    label: 'Review',
    title: 'Approve the retry plan',
    lead: 'The export failed twice; this plan retries it once the gate opens.',
    answers: answers([
      ['approve', 'Approve', false],
      ['revise', 'Revise with guidance', true],
      ['reject', 'Reject', false],
    ]),
    extras: {
      chat: 'cht_retry_linear',
      also_sent_to: [ANN, DANA],
      waiting_on: [ANN, DANA],
      facts: [
        { zone: 'system', text: 'Steps: export → verify → notify' },
        { zone: 'agent', text: 'Draft: retry once, then page' },
      ],
    },
  },
  {
    id: 'dec_clarify_01',
    kind: 'clarify',
    label: 'Question',
    title: 'Which currency do credit notes use?',
    lead: 'The invoices mix EUR and USD today.',
    answers: answers([['send_answer', 'Send answer', true]]),
    extras: {
      facts: [{ zone: 'agent', text: 'Found: 4 credit notes, 2 currencies' }],
    },
  },
  {
    id: 'dec_finalists_01',
    kind: 'lab.finalists',
    label: 'Approve finalists',
    title: 'Two finalists passed the hidden set',
    lead: 'Both stayed inside the error budget.',
    answers: answers([
      ['approve_both', 'Approve both', false],
      ['approve_one', 'Approve x-118 only', false],
      ['hold', 'Hold', false],
    ]),
    extras: {
      facts: [{ zone: 'system', text: 'Arms: x-118, x-119' }],
    },
  },
  {
    id: 'dec_checks_01',
    kind: 'swarm.checks_undecided',
    label: 'Checks could not decide',
    title: 'The load-test criterion is unverified',
    lead: 'The checks stayed inconclusive after three rounds.',
    answers: answers([
      ['not_contract', 'Not part of the contract', false],
      ['keep_order', 'Keep the old order', false],
    ]),
    extras: {
      facts: [{ zone: 'system', text: 'Criterion: 500 req/s at the p95' }],
    },
  },
  {
    id: 'dec_risky_01',
    kind: 'agent.risky_action',
    label: 'Agent asks for a risky action',
    title: 'Allow the schema drop?',
    lead: 'The migration drops a table the agent cannot restore.',
    answers: answers([
      ['allow_once', 'Allow once', false],
      ['deny', 'Deny', false],
    ]),
    extras: {
      facts: [{ zone: 'agent', text: 'Statement: DROP TABLE tmp_metrics' }],
    },
  },
  {
    id: 'dec_revert_01',
    kind: 'brain.revert_protected',
    label: 'Revert request',
    title: 'Revert the pricing page edit',
    lead: 'A protected page was edited; the requester asks to revert.',
    answers: answers([
      ['revert', 'Revert', false],
      ['keep_edit', 'Keep the edit', false],
    ]),
    extras: {
      facts: [{ zone: 'system', text: 'Page: pricing · version 12 → 13' }],
    },
  },
  {
    id: 'dec_answered_01',
    kind: 'budget',
    label: 'Over budget',
    title: 'Raise the ceiling for the export run',
    lead: 'Answered in the last review.',
    answers: answers([
      ['add_10', 'Add $10', false],
      ['stop', 'Stop the run', false],
    ]),
    extras: {
      state: 'closed' as const,
      waiting_on: [ANN, DANA],
      no_answer_deadline: '2026-12-20T09:00:00Z',
      answered: {
        principal: ANN,
        channel: 'chat_confirm',
        outcome: 'add_10',
        text: null,
        at: '2026-01-15T09:30:00Z',
      },
      facts: [{ zone: 'system', text: 'Spend: $22.40 of $20.00' }],
    },
  },
  {
    id: 'dec_unknown_01',
    kind: 'x.future' as Decision['kind'],
    label: 'Unknown ask',
    title: 'A kind this build does not know',
    lead: 'Rendered from the wire, never invented.',
    answers: answers([['approve', 'Approve', false]]),
    extras: {
      facts: [{ zone: 'system', text: 'Kind: x.future' }],
    },
  },
]

function decision(spec: Spec): Decision {
  return {
    id: spec.id,
    version: 1,
    kind: spec.kind,
    label: spec.label,
    run_id: 'run_billing_01',
    project: BILLING,
    work_item: 'WI-42',
    routed_role: 'tech_lead',
    waiting_on: [],
    title: spec.title,
    lead: spec.lead,
    facts: [{ zone: 'system', text: 'Opened from the Linear export' }],
    answers: spec.answers,
    chat: null,
    also_sent_to: [],
    technical: {
      type: 'decision.opened',
      run: 'run_billing_01',
      node: spec.kind,
      schema: 'EventHint',
      raw: { attempt: 2 },
      policy_text: 'Tech lead decides this kind',
    },
    state: 'open',
    opened_at: '2026-01-15T08:00:00Z',
    no_answer_deadline: null,
    answered: null,
    ...spec.extras,
  }
}

// T1601: one open proposal so the Proposals group renders with its note
// and a row (P:2042-2046).
const inboxProposal = {
  id: 'prp_inbox_01',
  project: BILLING,
  definition_change: 'chg_inbox_01',
  now: 'The reviewer approves every change itself.',
  proposed: 'Route the review to an independent checker before merge.',
  why: 'Removes the self-approval bias the retro pass found.',
  state: 'not_measured',
  verdict: null,
  metrics: [],
  measurement_run_id: null,
  applied_version: null,
  dismissed_by: null,
}

const decisions: Decision[] = SPECS.map(decision)

// T1603: the proposal detail opens each of these — one per state family:
// unmeasured, measured+helped (two metrics), measured+no_observed_effect
// (one metric whose after side is null), and measuring (no buttons).
const proposalsForDetail = [
  inboxProposal,
  {
    id: 'prp_helped_01',
    project: BILLING,
    definition_change: 'chg_helped_01',
    now: 'The planner skips the dependency check.',
    proposed: 'Add a dependency check before the task split.',
    why: 'It reduces rework on multi-file tasks.',
    state: 'measured',
    verdict: 'helped',
    metrics: [
      { metric: 'pass_rate', before: 0.61, after: 0.72 },
      { metric: 'latency_ms', before: 210, after: 180 },
    ],
    measurement_run_id: 'run_measure_01',
    applied_version: null,
    dismissed_by: null,
  },
  {
    id: 'prp_flat_01',
    project: BILLING,
    definition_change: 'chg_flat_01',
    now: 'The export retries forever on a 4xx.',
    proposed: 'Stop retrying client errors after three attempts.',
    why: 'A 4xx will never succeed on retry.',
    state: 'measured',
    verdict: 'no_observed_effect',
    metrics: [{ metric: 'error_rate', before: 0.05, after: null }],
    measurement_run_id: 'run_measure_02',
    applied_version: null,
    dismissed_by: null,
  },
  {
    id: 'prp_measuring_01',
    project: BILLING,
    definition_change: 'chg_measuring_01',
    now: 'The summaries repeat the ticket title.',
    proposed: 'Summaries cite the decision and the evidence links.',
    why: 'Readers follow the reasoning instead of guessing.',
    state: 'measuring',
    verdict: null,
    metrics: [],
    measurement_run_id: 'run_measure_03',
    applied_version: null,
    dismissed_by: null,
  },
]

const inboxOk: Scenario = {
  'GET /decisions': { status: 200, body: { items: decisions, next_cursor: null } },
  // T1601: one open proposal feeds the Proposals group; T1603: the detail
  // opens each of the four
  'GET /proposals': {
    status: 200,
    body: { items: proposalsForDetail, page_info: { next_cursor: null } },
  },
}

const inboxEmptyList: Scenario = {
  'GET /decisions': { status: 200, body: { items: [], next_cursor: null } },
}

/** T1602 inbox states: the eleven decisions, and the empty list. */
export const inbox: Record<State, Scenario> = {
  ok: inboxOk,
  empty: inboxEmptyList,
  error: inboxOk,
  busy: inboxOk,
}
