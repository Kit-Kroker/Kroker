import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../api/generated/control-plane/schema'
import P7DecisionCard from './P7DecisionCard.vue'

// T1602 RED: P7DecisionCard maps the Decision wire type onto the v14
// DecisionCard. Old hooks stay (p7-decision-card, decision-kind-label,
// decision-title, decision-lead, decision-facts, decision-answered,
// decision-guidance-input, decision-thaw-checkbox, decision-answer-<id>,
// decision-open-chat, decision-technical, decision-error-banner,
// decision-late-notice); decision-routing is dropped.

type Decision = components['schemas']['Decision']
type Answer = Decision['answers'][number]

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana Reed' }

/** The nine catalogue kinds with their exact labels and answers (S6). */
const NINE: Array<{
  kind: Decision['kind']
  label: string
  title: string
  answers: Answer[]
}> = [
  {
    kind: 'tool.escalation',
    label: 'Needs permission',
    title: 'Allow the production shell step?',
    answers: [
      { id: 'allow_once', label: 'Allow once', requires_text: false },
      { id: 'deny', label: 'Deny', requires_text: false },
    ],
  },
  {
    kind: 'gate.task',
    label: 'Tests still failing',
    title: 'Fix tax rounding test failures',
    answers: [
      { id: 'approve', label: 'Approve', requires_text: false },
      { id: 'revise', label: 'Revise with guidance', requires_text: true },
      { id: 'reject', label: 'Reject', requires_text: false },
    ],
  },
  {
    kind: 'budget',
    label: 'Over budget',
    title: 'Retry the Linear export',
    answers: [
      { id: 'add_10', label: 'Add $10', requires_text: false },
      { id: 'stop', label: 'Stop the run', requires_text: false },
    ],
  },
  {
    kind: 'gate.plan',
    label: 'Review',
    title: 'Approve the retry plan',
    answers: [
      { id: 'approve', label: 'Approve', requires_text: false },
      { id: 'revise', label: 'Revise with guidance', requires_text: true },
      { id: 'reject', label: 'Reject', requires_text: false },
    ],
  },
  {
    kind: 'clarify',
    label: 'Question',
    title: 'Which currency do credit notes use?',
    answers: [{ id: 'send_answer', label: 'Send answer', requires_text: true }],
  },
  {
    kind: 'lab.finalists',
    label: 'Approve finalists',
    title: 'Two finalists passed the set',
    answers: [
      { id: 'approve_both', label: 'Approve both', requires_text: false },
      { id: 'approve_one', label: 'Approve x-118 only', requires_text: false },
      { id: 'hold', label: 'Hold', requires_text: false },
    ],
  },
  {
    kind: 'swarm.checks_undecided',
    label: 'Checks could not decide',
    title: 'The load-test criterion is unverified',
    answers: [
      { id: 'not_contract', label: 'Not part of the contract', requires_text: false },
      { id: 'keep_order', label: 'Keep the old order', requires_text: false },
    ],
  },
  {
    kind: 'agent.risky_action',
    label: 'Agent asks for a risky action',
    title: 'Allow the schema drop?',
    answers: [
      { id: 'allow_once', label: 'Allow once', requires_text: false },
      { id: 'deny', label: 'Deny', requires_text: false },
    ],
  },
  {
    kind: 'brain.revert_protected',
    label: 'Revert request',
    title: 'Revert the pricing page edit',
    answers: [
      { id: 'revert', label: 'Revert', requires_text: false },
      { id: 'keep_edit', label: 'Keep the edit', requires_text: false },
    ],
  },
]

/** The client outcome copy, keyed by kind and exact label (case-insensitive). */
const OUTCOMES: Record<string, Record<string, string>> = {
  'tool.escalation': {
    'allow once': 'the deferred call runs in the same session',
    deny: 'a refusal goes back to the agent',
  },
  'gate.task': {
    approve: 'accept the task',
    'revise with guidance': 'the agent tries again with your text',
    reject: 'the task is quarantined and the run fails',
  },
  budget: {
    'add $10': 'raises the ceiling by one increment',
    'stop the run': 'the run ends here',
  },
  'gate.architecture': {
    approve: 'the run goes on',
    'revise with guidance': 'the step is redone with your text',
    reject: 'the run stops at this gate',
  },
  'gate.plan': {
    approve: 'the run goes on',
    'revise with guidance': 'the step is redone with your text',
    reject: 'the run stops at this gate',
  },
  clarify: {
    'send answer': 'your answer goes back to the agent that asked',
  },
  'lab.finalists': {
    'approve both': 'Kroker runs the hidden set and writes scores',
    hold: 'nothing runs today',
  },
  'swarm.checks_undecided': {
    'not part of the contract': 'the criterion is verified by the person',
    'keep the old order': 'a task goes to the board',
  },
  'agent.risky_action': {
    'allow once': 'this call only',
    deny: 'the agent gets a refusal',
  },
  'brain.revert_protected': {
    revert: 'a new version restores the text',
    'keep the edit': 'the requester is told',
  },
}

const NOTES: Record<string, string> = {
  'tool.escalation': 'No answer = Deny.',
  'agent.risky_action': 'No answer = Deny.',
}

function makeDecision(kind: Decision['kind'], overrides: Partial<Decision> = {}): Decision {
  const spec = NINE.find((n) => n.kind === kind)
  return {
    id: `dec_${kind.replace('.', '_')}`,
    version: 3,
    kind,
    label: spec?.label ?? 'Unknown ask',
    run_id: 'run_billing_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    work_item: 'WI-42',
    routed_role: 'tech_lead',
    waiting_on: [ANN, DANA],
    title: spec?.title ?? 'A decision with no catalogue kind',
    lead: 'Unit tests failed after maximum fix attempts.',
    facts: [
      { zone: 'system', text: 'Tests: 2 failed in tax.spec.ts' },
      { zone: 'agent', text: 'Agent note: tried rounding half-up' },
    ],
    answers: spec?.answers ?? [{ id: 'approve', label: 'Approve', requires_text: false }],
    chat: 'cht_01',
    also_sent_to: [ANN, DANA],
    technical: {
      type: 'decision.opened',
      run: 'run_billing_01',
      node: 'code',
      schema: 'EventHint',
      raw: { attempt: 3 },
      policy_text: 'Tech lead decides gate.task',
    },
    state: 'open',
    opened_at: '2026-12-13T10:00:00Z',
    no_answer_deadline: null,
    answered: null,
    ...overrides,
  }
}

const mountCard = (decision: Decision, props: Record<string, unknown> = {}) =>
  mount(P7DecisionCard, { props: { decision, canJudge: true, ...props } })

describe('P7DecisionCard', () => {
  it('maps the wire onto the v14 anatomy and keeps the old hooks', () => {
    const w = mountCard(makeDecision('gate.task'))
    expect(w.find('[data-testid="p7-decision-card"]').exists()).toBe(true)
    expect(w.get('[data-testid="decision-kind-label"]').text()).toBe('Tests still failing')
    expect(w.get('[data-testid="card-schema"]').text()).toBe('EventHint')
    expect(w.get('[data-testid="decision-title"]').text()).toBe('Fix tax rounding test failures')
    expect(w.get('[data-testid="card-where"]').text()).toBe('Billing · WI-42')
    expect(w.get('[data-testid="card-waiting"]').text()).toBe('Waiting on Ann Martin, Dana Reed')
    expect(w.get('[data-testid="decision-lead"]').text()).toBe(
      'Unit tests failed after maximum fix attempts.',
    )
    expect(w.get('[data-testid="decision-facts"]').exists()).toBe(true)
    w.unmount()
  })

  it('waits on the holders, or names the empty role', () => {
    const w = mountCard(makeDecision('gate.plan'))
    expect(w.get('[data-testid="card-waiting"]').text()).toBe('Waiting on Ann Martin, Dana Reed')
    w.unmount()

    const empty = mountCard(makeDecision('gate.plan', { waiting_on: [] }))
    expect(empty.get('[data-testid="card-waiting"]').text()).toBe('No one holds tech_lead')
    empty.unmount()
  })

  it('shows the deadline only when the kind has one', () => {
    const w = mountCard(
      makeDecision('tool.escalation', { no_answer_deadline: '2026-12-20T09:00:00Z' }),
    )
    expect(w.get('[data-testid="card-deadline"]').text()).toBe(
      'No-answer deadline: 2026-12-20T09:00:00Z',
    )
    w.unmount()

    const none = mountCard(makeDecision('gate.plan'))
    expect(none.find('[data-testid="card-deadline"]').exists()).toBe(false)
    none.unmount()
  })

  it.each(NINE)('$kind keeps its label, answers and action variants', (spec) => {
    const w = mountCard(makeDecision(spec.kind))
    expect(w.get('[data-testid="decision-kind-label"]').text()).toBe(spec.label)
    const actions = w.findAll('[data-testid^="decision-answer-"]')
    expect(actions.map((a) => a.text())).toEqual(spec.answers.map((a) => a.label))
    // the first answer is primary; Reject/Deny/Stop answers are danger
    expect(actions[0].classes()).toContain(
      /^(Reject|Deny|Stop)/.test(spec.answers[0].label) ? 'action-danger' : 'action-primary',
    )
    actions.forEach((a, n) => {
      if (n === 0) return
      expect(a.classes()).toContain(
        /^(Reject|Deny|Stop)/.test(spec.answers[n].label) ? 'action-danger' : 'action-default',
      )
    })
    // the wire answer ids stay on the buttons
    spec.answers.forEach((a, n) => {
      expect(actions[n].attributes('data-testid')).toBe(`decision-answer-${a.id}`)
    })
    w.unmount()
  })

  it.each(NINE)('$kind shows the exact outcome copy', (spec) => {
    const w = mountCard(makeDecision(spec.kind))
    const outcomes = w.findAll('[data-testid="card-outcome"]')
    const table = OUTCOMES[spec.kind]
    const withCopy = spec.answers.filter((a) => table[a.label.toLowerCase()])
    expect(outcomes).toHaveLength(withCopy.length)
    withCopy.forEach((a) => {
      const effect = table[a.label.toLowerCase()]
      const line = outcomes.find((o) => o.text() === `${a.label} — ${effect}`)
      expect(line, `${a.label} — ${effect}`).toBeTruthy()
    })
    const note = NOTES[spec.kind]
    if (note) expect(w.get('[data-testid="card-note"]').text()).toBe(note)
    else expect(w.find('[data-testid="card-note"]').exists()).toBe(false)
    w.unmount()
  })

  it('an untabbed label shows no outcome line and no title (FR-X-018)', () => {
    const w = mountCard(makeDecision('lab.finalists'))
    const only = w.get('[data-testid="decision-answer-approve_one"]')
    expect(only.text()).toBe('Approve x-118 only')
    expect(only.attributes('title')).toBeUndefined()
    const outcomes = w.findAll('[data-testid="card-outcome"]').map((o) => o.text())
    expect(outcomes).toEqual([
      'Approve both — Kroker runs the hidden set and writes scores',
      'Hold — nothing runs today',
    ])
    w.unmount()
  })

  it('an unknown kind still renders, without inventing outcomes (FR-X-016)', () => {
    const w = mountCard(makeDecision('x.future' as Decision['kind']))
    expect(w.get('[data-testid="decision-kind-label"]').text()).toBe('Unknown ask')
    expect(w.get('[data-testid="decision-lead"]').exists()).toBe(true)
    expect(w.get('[data-testid="decision-facts"]').exists()).toBe(true)
    expect(w.findAll('[data-testid^="decision-answer-"]')).toHaveLength(1)
    expect(w.findAll('[data-testid="card-outcome"]')).toHaveLength(0)
    expect(w.get('[data-testid="decision-answer-approve"]').exists()).toBe(true)
    w.unmount()
  })

  it('the answer text renders only when an answer requires text, labelled per kind', () => {
    const clarify = mountCard(makeDecision('clarify'))
    expect(clarify.get('[data-testid="decision-guidance-input"]').exists()).toBe(true)
    expect(clarify.get('[data-testid="card-text"]').text()).toContain('Your answer')
    clarify.unmount()

    const gate = mountCard(makeDecision('gate.task'))
    expect(gate.get('[data-testid="decision-guidance-input"]').exists()).toBe(true)
    expect(gate.get('[data-testid="card-text"]').text()).toContain('Guidance')
    gate.unmount()

    const budget = mountCard(makeDecision('budget'))
    expect(budget.find('[data-testid="card-text"]').exists()).toBe(false)
    expect(budget.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    budget.unmount()
  })

  it('the locked-tests toggle renders only for gate.task', () => {
    const gate = mountCard(makeDecision('gate.task'))
    // decision-thaw-checkbox IS the ToggleSwitch button; the label lives in
    // the card-toggle wrapper
    const switchBtn = gate.get('[data-testid="decision-thaw-checkbox"]')
    expect(switchBtn.attributes('role')).toBe('switch')
    expect(switchBtn.attributes('aria-checked')).toBe('false')
    expect(gate.get('[data-testid="card-toggle"]').text()).toContain(
      'Let the agent edit the locked tests',
    )
    gate.unmount()

    const budget = mountCard(makeDecision('budget'))
    expect(budget.find('[data-testid="decision-thaw-checkbox"]').exists()).toBe(false)
    expect(budget.find('[data-testid="card-toggle"]').exists()).toBe(false)
    budget.unmount()
  })

  it('needs-text actions disable blank and send the text with the toggle state', async () => {
    const w = mountCard(makeDecision('gate.task'))
    const revise = w.get('[data-testid="decision-answer-revise"]')
    expect((revise.element as HTMLButtonElement).disabled).toBe(true)

    await w.get('[data-testid="decision-guidance-input"]').setValue('Use banker rounding')
    const thaw = w.get('[data-testid="decision-thaw-checkbox"]')
    await thaw.trigger('click')
    expect(thaw.attributes('aria-checked')).toBe('true')
    expect((revise.element as HTMLButtonElement).disabled).toBe(false)
    await revise.trigger('click')
    expect(w.emitted('answer')).toEqual([
      [
        {
          decisionId: 'dec_gate_task',
          version: 3,
          outcome: 'revise',
          text: 'Use banker rounding',
          thawTests: true,
        },
      ],
    ])
    w.unmount()

    // non-gate.task answers carry no thawTests key
    const budget = mountCard(makeDecision('budget'))
    await budget.get('[data-testid="decision-answer-add_10"]').trigger('click')
    expect(budget.emitted('answer')).toEqual([
      [{ decisionId: 'dec_budget', version: 3, outcome: 'add_10' }],
    ])
    budget.unmount()
  })

  it('the chat button and the also-sent line follow the wire', async () => {
    const w = mountCard(makeDecision('gate.task'))
    await w.get('[data-testid="decision-open-chat"]').trigger('click')
    expect(w.emitted('open-chat')).toEqual([['cht_01']])
    expect(w.get('[data-testid="card-also-sent"]').text()).toBe(
      'Also sent to Ann Martin, Dana Reed',
    )
    w.unmount()

    const none = mountCard(makeDecision('gate.task', { chat: null, also_sent_to: [] }))
    expect(none.find('[data-testid="decision-open-chat"]').exists()).toBe(false)
    expect(none.find('[data-testid="card-also-sent"]').exists()).toBe(false)
    none.unmount()
  })

  it('an answered decision drops the controls and names the decider by label', () => {
    const w = mountCard(
      makeDecision('gate.task', {
        state: 'closed',
        answered: { principal: ANN, channel: 'chat_confirm', outcome: 'approve', text: null },
      }),
    )
    // the decided line names the answer by its LABEL, not its id
    expect(w.get('[data-testid="decision-answered"]').text()).toBe('Ann Martin decided · Approve')
    expect(w.find('[data-testid="card-answered"]').exists()).toBe(true)
    expect(w.findAll('[data-testid^="decision-answer-"]')).toHaveLength(0)
    expect(w.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    expect(w.find('[data-testid="decision-thaw-checkbox"]').exists()).toBe(false)
    w.unmount()
  })

  it('a decided card waits on no one and has no deadline to miss', () => {
    const w = mountCard(
      makeDecision('gate.task', {
        state: 'closed',
        waiting_on: [ANN, DANA],
        no_answer_deadline: '2026-12-20T09:00:00Z',
        answered: { principal: ANN, channel: 'chat_confirm', outcome: 'approve', text: null },
      }),
    )
    expect(w.find('[data-testid="card-waiting"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-deadline"]').exists()).toBe(false)
    w.unmount()
  })

  it('an outcome id with no matching answer shows the raw id, never invented', () => {
    const w = mountCard(
      makeDecision('gate.task', {
        state: 'closed',
        answered: { principal: ANN, channel: 'chat_confirm', outcome: 'approve_x', text: null },
      }),
    )
    expect(w.get('[data-testid="decision-answered"]').text()).toBe('Ann Martin decided · approve_x')
    w.unmount()
  })

  it('a non-judging principal sees the card without any controls (rule 15)', () => {
    const w = mountCard(makeDecision('gate.task'), { canJudge: false })
    expect(w.findAll('[data-testid^="decision-answer-"]')).toHaveLength(0)
    expect(w.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    expect(w.find('[data-testid="decision-thaw-checkbox"]').exists()).toBe(false)
    // everything else stays
    expect(w.get('[data-testid="decision-kind-label"]').text()).toBe('Tests still failing')
    expect(w.get('[data-testid="decision-facts"]').exists()).toBe(true)
    w.unmount()
  })

  it('error and late notices render as banners above the card', () => {
    const w = mountCard(makeDecision('gate.task'), {
      error: 'Could not record decision.',
      lateNotice: 'The no-answer deadline passed.',
    })
    expect(w.get('[data-testid="decision-error-banner"]').text()).toBe('Could not record decision.')
    expect(w.get('[data-testid="decision-late-notice"]').text()).toBe(
      'The no-answer deadline passed.',
    )
    w.unmount()
  })

  it('the technical details carry type, run, node, schema, policy and raw fields', async () => {
    const w = mountCard(makeDecision('gate.task'))
    await w.get('[data-testid="decision-technical"]').trigger('click')
    const details = w.get('[data-testid="card-details"]').text()
    expect(details).toContain('type · decision.opened')
    expect(details).toContain('run · run_billing_01')
    expect(details).toContain('node · code')
    expect(details).toContain('schema · EventHint')
    expect(details).toContain('policy · Tech lead decides gate.task')
    expect(details).toContain('attempt · 3')
    w.unmount()
  })
})
