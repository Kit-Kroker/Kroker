import { mount } from '@vue/test-utils'
import { describe, expect, it } from 'vitest'
import type { components } from '../api/generated/control-plane/schema'
import P7DecisionCard from './P7DecisionCard.vue'

type Decision = components['schemas']['Decision']

function makeDecision(overrides: Partial<Decision> = {}): Decision {
  return {
    id: 'dec_01',
    version: 3,
    kind: 'gate.task',
    label: 'Tests still failing',
    run_id: 'run_billing_01',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    work_item: 'WI-42',
    routed_role: 'tech_lead',
    waiting_on: [{ id: 'usr_tess', kind: 'person', display_name: 'Tess' }],
    title: 'Fix tax rounding test failures',
    lead: 'Unit tests failed after maximum fix attempts.',
    facts: [
      { zone: 'system', text: '2 tests failed in tax.spec.ts' },
      { zone: 'agent', text: 'Agent note: tried rounding half-up' },
    ],
    answers: [
      { id: 'approve', label: 'Approve', requires_text: false },
      { id: 'revise', label: 'Revise with guidance', requires_text: true },
      { id: 'reject', label: 'Reject', requires_text: false },
    ],
    chat: 'cht_01',
    also_sent_to: [{ id: 'usr_pat', kind: 'person', display_name: 'Pat' }],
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

describe('P7DecisionCard', () => {
  it('renders system and agent facts inside TrustZoneFrame and shows metadata', () => {
    const wrapper = mount(P7DecisionCard, {
      props: { decision: makeDecision(), canJudge: true },
    })

    expect(wrapper.get('[data-testid="decision-kind-label"]').text()).toBe('Tests still failing')
    expect(wrapper.get('[data-testid="decision-title"]').text()).toBe(
      'Fix tax rounding test failures',
    )
    const zones = wrapper.findAll('.cmp-trust-zone')
    expect(zones).toHaveLength(2)
    expect(zones[0].classes()).toContain('cmp-trust-zone-system')
    expect(zones[1].classes()).toContain('cmp-trust-zone-agent')
    expect(wrapper.text()).toContain('Also sent to Pat')
  })

  it('hides all answer controls and textarea for non-judging principals (rule 15)', () => {
    const wrapper = mount(P7DecisionCard, {
      props: { decision: makeDecision(), canJudge: false },
    })

    expect(wrapper.find('[data-testid="decision-controls"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    expect(wrapper.findAll('.answer-btn')).toHaveLength(0)
  })

  it('requires guidance text when requires_text is true before emitting answer', async () => {
    const wrapper = mount(P7DecisionCard, {
      props: { decision: makeDecision(), canJudge: true },
    })

    await wrapper.get('[data-testid="decision-answer-revise"]').trigger('click')
    expect(wrapper.get('[data-testid="decision-validation-error"]').text()).toContain(
      'Guidance text is required.',
    )
    expect(wrapper.emitted('answer')).toBeUndefined()

    await wrapper.get('[data-testid="decision-guidance-input"]').setValue('Use banker rounding')
    await wrapper.get('[data-testid="decision-thaw-checkbox"] input').setValue(true)
    await wrapper.get('[data-testid="decision-answer-revise"]').trigger('click')

    expect(wrapper.emitted('answer')).toEqual([
      [
        {
          decisionId: 'dec_01',
          version: 3,
          outcome: 'revise',
          text: 'Use banker rounding',
          thawTests: true,
        },
      ],
    ])
  })

  it('emits open-chat when chat link is clicked', async () => {
    const wrapper = mount(P7DecisionCard, {
      props: { decision: makeDecision(), canJudge: true },
    })
    await wrapper.get('[data-testid="decision-open-chat"]').trigger('click')
    expect(wrapper.emitted('open-chat')).toEqual([['cht_01']])
  })
})
