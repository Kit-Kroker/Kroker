import { beforeEach, describe, expect, it } from 'vitest'
import { createPinia, setActivePinia } from 'pinia'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import ChatDecisionCard from './ChatDecisionCard.vue'

// T1504 RED: the thread's decision card (v14 §2.2; P:789-799, view-model
// P:4617-4620). Chat-local: props decision, canJudge, busy?, error?; emits
// answer with the Inbox card's payload. No outcome lines, lead, chat
// button or technical details here. is-for-me needs the signed-in
// principal, so the auth store is seeded.

type Decision = components['schemas']['Decision']
type AnswerRecord = components['schemas']['AnswerRecord']

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const DANA = { id: 'usr_dana_01', kind: 'person' as const, display_name: 'Dana Reed' }

function makeDecision(kind: Decision['kind'], overrides: Partial<Decision> = {}): Decision {
  const answers: Decision['answers'] =
    kind === 'clarify'
      ? [{ id: 'send_answer', label: 'Send answer', requires_text: true }]
      : kind === 'budget'
        ? [
            { id: 'add_10', label: 'Add $10', requires_text: false },
            { id: 'stop', label: 'Stop the run', requires_text: false },
          ]
        : [
            { id: 'approve', label: 'Approve', requires_text: false },
            { id: 'revise', label: 'Revise with guidance', requires_text: true },
            { id: 'reject', label: 'Reject', requires_text: false },
          ]
  return {
    id: `dec_${kind.replace('.', '_')}`,
    version: 1,
    kind,
    label:
      kind === 'clarify' ? 'Question' : kind === 'budget' ? 'Over budget' : 'Tests still failing',
    run_id: 'run_cards_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    work_item: null,
    routed_role: 'tech_lead',
    waiting_on: [ANN, DANA],
    title: 'Fix tax rounding test failures',
    lead: 'Unit tests failed after maximum fix attempts.',
    facts: [
      { zone: 'system', text: 'Tests: 2 failed in tax.spec.ts' },
      { zone: 'agent', text: 'Attempt: rounding half-up tried' },
      { zone: 'system', text: 'Agent: claude-sonnet-4-5' },
    ],
    answers,
    chat: null,
    also_sent_to: [],
    technical: {
      type: 'decision.opened',
      run: 'run_cards_01',
      node: kind,
      schema: 'EventHint',
      raw: {},
      policy_text: 'Tech lead decides',
    },
    state: 'open',
    opened_at: '2026-01-15T09:07:00Z',
    no_answer_deadline: null,
    answered: null,
    ...overrides,
  }
}

const ANSWERED: AnswerRecord = {
  principal: ANN,
  channel: 'chat_confirm',
  outcome: 'add_10',
  text: null,
  at: '2026-01-15T09:04:00Z',
}

const mounted: Array<{ unmount(): void }> = []
beforeEach(() => {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: ANN,
    projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'tech_lead' }],
    preferences: { theme: 'dark', pinned_threads: [] },
  } as typeof auth.me
})

const mountDecision = (decision: Decision, props: Record<string, unknown> = {}) => {
  const wrapper = mount(ChatDecisionCard, {
    props: { decision, canJudge: true, ...props },
    global: { plugins: [] },
  })
  mounted.push(wrapper)
  return wrapper
}

describe('ChatDecisionCard', () => {
  it('renders the head, title and at most the first two facts as key/value rows', () => {
    const w = mountDecision(makeDecision('gate.task'))
    expect(w.find('[data-testid="chat-decision-card"]').classes()).toContain('is-open')
    expect(w.get('[data-testid="chat-decision-kicker"]').text()).toBe('Tests still failing')
    expect(w.get('[data-testid="chat-decision-for"]').text()).toBe(
      'for tech_lead · Ann Martin, Dana Reed',
    )
    expect(w.get('[data-testid="chat-decision-title"]').text()).toBe(
      'Fix tax rounding test failures',
    )
    // three wire facts, two rows: the cap is provable
    const rows = w.findAll('[data-testid="chat-decision-row"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].text()).toContain('Tests')
    expect(rows[0].text()).toContain('2 failed in tax.spec.ts')
    expect(rows[1].text()).toContain('Attempt')
    // the third fact never renders
    expect(w.text()).not.toContain('claude-sonnet-4-5')
    // no Inbox-card furniture in the thread card
    expect(w.find('[data-testid="card-outcome"]').exists()).toBe(false)
    expect(w.find('[data-testid="decision-open-chat"]').exists()).toBe(false)
    expect(w.find('[data-testid="decision-technical"]').exists()).toBe(false)
    w.unmount()
  })

  it('the for line names the role alone when nobody holds it', () => {
    const w = mountDecision(makeDecision('gate.task', { waiting_on: [] }))
    expect(w.get('[data-testid="chat-decision-for"]').text()).toBe('No one holds tech_lead')
    expect(w.get('[data-testid="chat-decision-for"]').classes()).not.toContain('is-for-me')
    w.unmount()
  })

  it('the for line marks the signed-in principal as for me', () => {
    const w = mountDecision(makeDecision('gate.task'))
    expect(w.get('[data-testid="chat-decision-for"]').classes()).toContain('is-for-me')
    w.unmount()
  })

  it('the open footer carries the guidance input, labelled per kind', () => {
    const task = mountDecision(makeDecision('gate.task'))
    const input = task.get('[data-testid="decision-guidance-input"]')
    expect(input.attributes('aria-label')).toBe('Guidance')
    expect(input.attributes('placeholder')).toBe('Answer in plain words')
    task.unmount()

    const clarify = mountDecision(makeDecision('clarify'))
    expect(clarify.get('[data-testid="decision-guidance-input"]').attributes('aria-label')).toBe(
      'Your answer',
    )
    clarify.unmount()

    const budget = mountDecision(makeDecision('budget'))
    expect(budget.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    budget.unmount()
  })

  it('the thaw switch renders only for gate.task', () => {
    const task = mountDecision(makeDecision('gate.task'))
    const sw = task.get('[data-testid="decision-thaw-checkbox"]')
    expect(sw.attributes('role')).toBe('switch')
    expect(task.get('[data-testid="card-toggle"]').text()).toContain(
      'Let the agent edit the locked tests',
    )
    task.unmount()

    const clarify = mountDecision(makeDecision('clarify'))
    expect(clarify.find('[data-testid="decision-thaw-checkbox"]').exists()).toBe(false)
    clarify.unmount()
  })

  it('the answers render in wire order with the three looks', () => {
    const w = mountDecision(makeDecision('gate.task'))
    const actions = w.findAll('[data-testid^="decision-answer-"]')
    expect(actions.map((a) => a.text())).toEqual(['Approve', 'Revise with guidance', 'Reject'])
    expect(actions[0].classes()).toContain('action-primary')
    expect(actions[1].classes()).toContain('action-default')
    expect(actions[2].classes()).toContain('action-danger')
    // needs-text gates on the typed guidance
    expect((actions[1].element as HTMLButtonElement).disabled).toBe(true)
    w.unmount()
  })

  it('busy disables every answer', async () => {
    const w = mountDecision(makeDecision('gate.task'), { busy: true })
    for (const a of w.findAll('[data-testid^="decision-answer-"]')) {
      expect((a.element as HTMLButtonElement).disabled).toBe(true)
    }
    await w.findAll('[data-testid^="decision-answer-"]')[0].trigger('click')
    expect(w.emitted('answer')).toBeUndefined()
    w.unmount()
  })

  it('an answer emits the inbox payload; blank needs-text emits nothing', async () => {
    const w = mountDecision(makeDecision('gate.task'))
    await w.get('[data-testid="decision-guidance-input"]').setValue('Use banker rounding')
    await w.get('[data-testid="decision-thaw-checkbox"]').trigger('click')
    await w.get('[data-testid="decision-answer-revise"]').trigger('click')
    expect(w.emitted('answer')).toEqual([
      [
        {
          decisionId: 'dec_gate_task',
          version: 1,
          outcome: 'revise',
          text: 'Use banker rounding',
          thawTests: true,
        },
      ],
    ])

    await w.get('[data-testid="decision-answer-approve"]').trigger('click')
    // the draft survives an emit — a failed request must not lose it
    expect(w.emitted('answer')?.[1]).toEqual([
      {
        decisionId: 'dec_gate_task',
        version: 1,
        outcome: 'approve',
        text: 'Use banker rounding',
        thawTests: true,
      },
    ])
    w.unmount()

    const blank = mountDecision(makeDecision('clarify'))
    await blank.get('[data-testid="decision-answer-send_answer"]').trigger('click')
    expect(blank.emitted('answer')).toBeUndefined()
    blank.unmount()
  })

  it('an error renders inside the footer as ✕ and the message', () => {
    const w = mountDecision(makeDecision('gate.task'), { error: 'Could not record decision.' })
    expect(w.get('[data-testid="decision-error-banner"]').text()).toBe(
      '✕ Could not record decision.',
    )
    w.unmount()
  })

  it('a closed decision reads the decided strip and drops the footer controls', () => {
    const w = mountDecision(makeDecision('budget', { state: 'closed', answered: ANSWERED }))
    expect(w.find('[data-testid="chat-decision-card"]').classes()).toContain('is-closed')
    const at = new Date('2026-01-15T09:04:00Z')
    const hh = String(at.getHours()).padStart(2, '0')
    const mm = String(at.getMinutes()).padStart(2, '0')
    expect(w.get('[data-testid="chat-decision-decided"]').text()).toBe(
      `✓ Ann Martin decided · Add $10 · ${hh}:${mm}`,
    )
    expect(w.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    expect(w.findAll('[data-testid^="decision-answer-"]')).toHaveLength(0)
    w.unmount()
  })

  it('a closed decision falls back to the raw outcome id when no answer matches', () => {
    const w = mountDecision(
      makeDecision('budget', {
        state: 'closed',
        answered: { ...ANSWERED, outcome: 'add_10_x' },
      }),
    )
    expect(w.get('[data-testid="chat-decision-decided"]').text()).toContain(
      'Ann Martin decided · add_10_x',
    )
    w.unmount()
  })

  it('a non-judging principal sees head, title and rows only', () => {
    const w = mountDecision(makeDecision('gate.task'), { canJudge: false })
    expect(w.get('[data-testid="chat-decision-kicker"]').exists()).toBe(true)
    expect(w.get('[data-testid="chat-decision-title"]').exists()).toBe(true)
    expect(w.findAll('[data-testid="chat-decision-row"]').length).toBeGreaterThan(0)
    expect(w.find('[data-testid="chat-decision-footer"]').exists()).toBe(false)
    w.unmount()
  })
})
