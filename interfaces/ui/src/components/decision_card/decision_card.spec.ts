import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DecisionCard from './DecisionCard.vue'

// T1602 RED: the v14 decision detail anatomy (v14 §3, P:2053-2107). The
// card is presentational: literal props in, `act`/`openChat` out. Variant
// classes action-primary / action-default / action-danger are the stable
// hooks for the three looks.

const baseProps = {
  kicker: 'Review',
  schema: 'gate.plan',
  title: 'Approve the retry plan',
  where: 'Billing · WI-42',
  waiting: 'Waiting on Ann Martin, Dana Reed',
  deadline: 'No-answer deadline: 2026-12-20T09:00:00Z',
  lead: 'The export failed twice; this plan retries it once the gate opens.',
  fields: [
    { k: 'Round', v: 'r1' },
    { k: 'Cost', v: '$1.87', mono: true },
    { k: 'Node', v: 'gate.plan', zone: 'system' as const },
    { k: 'Note', v: 'tried rounding half-up', zone: 'agent' as const },
  ],
  actions: [
    { id: 'approve', label: 'Approve', title: 'the run goes on', variant: 'primary' as const },
    {
      id: 'revise',
      label: 'Revise with guidance',
      title: 'the step is redone with your text',
      variant: 'default' as const,
      needsText: true,
    },
    {
      id: 'reject',
      label: 'Reject',
      title: 'the run stops at this gate',
      variant: 'danger' as const,
    },
  ],
  chat: 'cht_01',
  alsoSent: 'Also sent to Ann Martin, Dana Reed',
  details: [
    { k: 'type', v: 'decision.opened' },
    { k: 'run', v: 'run_billing_01' },
  ],
  foot: 'decided by policy (soft)',
}

const mountCard = (overrides: Record<string, unknown> = {}) =>
  mount(DecisionCard, { props: { ...baseProps, ...overrides } })

describe('DecisionCard', () => {
  it('renders the head: kicker pill, schema, title, where, waiting, deadline', () => {
    // clause: DECISION_CARD-1
    // clause: DECISION_CARD-2
    const w = mountCard()
    expect(w.find('[data-testid="decision-card"]').exists()).toBe(true)
    expect(w.get('[data-testid="card-kicker"]').text()).toBe('Review')
    expect(w.get('[data-testid="card-schema"]').text()).toBe('gate.plan')
    expect(w.get('[data-testid="card-title"]').text()).toBe('Approve the retry plan')
    expect(w.get('[data-testid="card-where"]').text()).toBe('Billing · WI-42')
    expect(w.get('[data-testid="card-waiting"]').text()).toBe('Waiting on Ann Martin, Dana Reed')
    expect(w.get('[data-testid="card-deadline"]').text()).toBe(
      'No-answer deadline: 2026-12-20T09:00:00Z',
    )
    w.unmount()
  })

  it('waiting, deadline and lead render nothing when the props are absent', () => {
    // clause: DECISION_CARD-2
    const w = mountCard({ waiting: undefined, deadline: undefined, lead: undefined })
    expect(w.find('[data-testid="card-waiting"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-deadline"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-lead"]').exists()).toBe(false)
    w.unmount()
  })

  it('the lead renders when given', () => {
    // clause: DECISION_CARD-3
    const w = mountCard()
    expect(w.get('[data-testid="card-lead"]').text()).toBe(
      'The export failed twice; this plan retries it once the gate opens.',
    )
    w.unmount()
  })

  it('renders one field row per fact, grouping zoned facts in trust frames', () => {
    // clause: DECISION_CARD-4
    const w = mountCard()
    // the DS card's default hook for the facts container is card-fields
    expect(w.find('[data-testid="card-fields"]').exists()).toBe(true)
    const fields = w.findAll('[data-testid="card-field"]')
    expect(fields).toHaveLength(4)
    expect(fields[0].text()).toContain('Round')
    expect(fields[0].text()).toContain('r1')
    // one trust frame per zone present, in zone order
    const zones = w.findAll('.cmp-trust-zone')
    expect(zones).toHaveLength(2)
    expect(zones[0].classes()).toContain('cmp-trust-zone-system')
    expect(zones[1].classes()).toContain('cmp-trust-zone-agent')
    w.unmount()

    // a caller's hooks prop replaces the default hook
    const overridden = mountCard({ hooks: { fields: 'x-facts' } })
    expect(overridden.find('[data-testid="x-facts"]').exists()).toBe(true)
    expect(overridden.find('[data-testid="card-fields"]').exists()).toBe(false)
    overridden.unmount()
  })

  it('a field with pre renders its value with the line breaks kept', () => {
    // clause: DECISION_CARD-4
    const w = mountCard({
      fields: [
        {
          k: 'Proposed',
          v: 'First paragraph.\n\nSecond paragraph.',
          pre: true,
        },
      ],
    })
    const value = w.get('[data-testid="card-field"] .v')
    expect(value.classes()).toContain('is-pre')
    // the line breaks survive in the text
    expect(value.text()).toContain('\n')
    w.unmount()

    // plain fields stay without the class
    const plain = mountCard({ fields: [{ k: 'Round', v: 'r1' }] })
    expect(plain.get('[data-testid="card-field"] .v').classes()).not.toContain('is-pre')
    plain.unmount()
  })

  it('renders the text block only when text is given, with the required marker', () => {
    // clause: DECISION_CARD-5
    const withText = mountCard({
      text: { label: 'Guidance', hint: 'Answer in plain words', value: '', required: true },
    })
    expect(withText.get('[data-testid="card-text"]').text()).toContain('Guidance')
    expect(withText.get('[data-testid="card-text"]').text()).toContain('required')
    withText.unmount()

    const without = mountCard()
    expect(without.find('[data-testid="card-text"]').exists()).toBe(false)
    without.unmount()
  })

  it('renders the toggle only when toggle is given, with its label', () => {
    // clause: DECISION_CARD-6
    const withToggle = mountCard({
      toggle: { label: 'Let the agent edit the locked tests', value: false },
    })
    expect(withToggle.get('[data-testid="card-toggle"]').text()).toContain(
      'Let the agent edit the locked tests',
    )
    withToggle.unmount()

    const without = mountCard()
    expect(without.find('[data-testid="card-toggle"]').exists()).toBe(false)
    without.unmount()
  })

  it('the toggle label is one control with the switch and flips it once', async () => {
    // clause: DECISION_CARD-6
    const w = mountCard({
      toggle: { label: 'Let the agent edit the locked tests', value: false },
    })
    const label = w.get('[data-testid="card-toggle-label"]')
    expect(label.text()).toContain('Let the agent edit the locked tests')
    expect(w.get('[role="switch"]').attributes('aria-checked')).toBe('false')
    await label.trigger('click')
    expect(w.get('[role="switch"]').attributes('aria-checked')).toBe('true')
    // clicking the switch itself flips exactly once — no double flip through
    // the wrapper
    await w.get('[role="switch"]').trigger('click')
    expect(w.get('[role="switch"]').attributes('aria-checked')).toBe('false')
    w.unmount()
  })

  it('a busy toggle ignores label clicks', async () => {
    const w = mountCard({
      toggle: { label: 'Let the agent edit the locked tests', value: false },
      busy: true,
    })
    await w.get('[data-testid="card-toggle-label"]').trigger('click')
    expect(w.get('[role="switch"]').attributes('aria-checked')).toBe('false')
    w.unmount()
  })

  it('renders the action variants, and needs-text actions disable on blank text', async () => {
    // clause: DECISION_CARD-7
    const w = mountCard({
      text: { label: 'Guidance', hint: 'Answer in plain words', value: '', required: true },
    })
    const actions = w.findAll('[data-testid="card-action"]')
    expect(actions).toHaveLength(3)
    expect(actions[0].classes()).toContain('action-primary')
    expect(actions[1].classes()).toContain('action-default')
    expect(actions[2].classes()).toContain('action-danger')
    expect(actions[0].attributes('title')).toBe('the run goes on')

    // needs-text gates on the typed text
    expect((actions[1].element as HTMLButtonElement).disabled).toBe(true)
    await w.get('[data-testid="card-text"] textarea').setValue('Use banker rounding')
    expect(
      (w.findAll('[data-testid="card-action"]')[1].element as HTMLButtonElement).disabled,
    ).toBe(false)
    w.unmount()
  })

  it('a click emits act with the id, the text and the toggle; busy and disabled emit nothing', async () => {
    // clause: DECISION_CARD-8
    const w = mountCard({
      text: { label: 'Guidance', hint: 'Answer in plain words', value: '', required: true },
      toggle: { label: 'Let the agent edit the locked tests', value: false },
    })
    await w.get('[data-testid="card-text"] textarea').setValue('Use banker rounding')
    await w.get('[data-testid="card-toggle"] button').trigger('click')
    await w.findAll('[data-testid="card-action"]')[1].trigger('click')
    expect(w.emitted('act')).toEqual([['revise', 'Use banker rounding', true]])

    // busy gates every action
    await w.setProps({ busy: true })
    await w.findAll('[data-testid="card-action"]')[0].trigger('click')
    expect(w.emitted('act')).toHaveLength(1)
    w.unmount()
  })

  it('outcomes list one line per titled action, the note under them', () => {
    // clause: DECISION_CARD-9
    const w = mountCard({ note: 'No answer = Deny.' })
    const outcomes = w.findAll('[data-testid="card-outcome"]')
    expect(outcomes).toHaveLength(3)
    expect(outcomes[0].text()).toBe('Approve — the run goes on')
    expect(outcomes[1].text()).toBe('Revise with guidance — the step is redone with your text')
    expect(outcomes[2].text()).toBe('Reject — the run stops at this gate')
    expect(w.get('[data-testid="card-note"]').text()).toBe('No answer = Deny.')
    w.unmount()
  })

  it('an action without a title shows no outcome line and no title attribute', () => {
    // clause: DECISION_CARD-9
    const w = mountCard({
      actions: [
        { id: 'approve', label: 'Approve', title: 'the run goes on', variant: 'primary' as const },
        { id: 'hold', label: 'Hold', title: '', variant: 'default' as const },
      ],
    })
    expect(w.findAll('[data-testid="card-outcome"]')).toHaveLength(1)
    expect(w.findAll('[data-testid="card-action"]')[1].attributes('title')).toBeUndefined()
    w.unmount()
  })

  it('the chat row renders only when chat is set', async () => {
    // clause: DECISION_CARD-10
    const w = mountCard()
    await w.get('[data-testid="card-open-chat"]').trigger('click')
    expect(w.emitted('openChat')).toEqual([[]])
    expect(w.get('[data-testid="card-also-sent"]').text()).toBe(
      'Also sent to Ann Martin, Dana Reed',
    )
    w.unmount()

    const without = mountCard({ chat: undefined, alsoSent: undefined })
    expect(without.find('[data-testid="card-open-chat"]').exists()).toBe(false)
    expect(without.find('[data-testid="card-also-sent"]').exists()).toBe(false)
    without.unmount()
  })

  it('the details toggle flips the arrow and reveals the rows and the foot', async () => {
    // clause: DECISION_CARD-11
    const w = mountCard()
    const toggle = w.get('[data-testid="card-details-toggle"]')
    expect(toggle.text()).toContain('Technical details')
    expect(toggle.text()).toContain('▾')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(w.find('[data-testid="card-details"]').exists()).toBe(false)

    await toggle.trigger('click')
    expect(w.get('[data-testid="card-details-toggle"]').attributes('aria-expanded')).toBe('true')
    expect(w.get('[data-testid="card-details-toggle"]').text()).toContain('▴')
    const details = w.get('[data-testid="card-details"]').text()
    expect(details).toContain('type · decision.opened')
    expect(details).toContain('run · run_billing_01')
    expect(w.get('[data-testid="card-foot"]').text()).toBe('decided by policy (soft)')

    await w.get('[data-testid="card-details-toggle"]').trigger('click')
    expect(w.get('[data-testid="card-details-toggle"]').attributes('aria-expanded')).toBe('false')
    expect(w.find('[data-testid="card-details"]').exists()).toBe(false)
    w.unmount()
  })

  it('an answered card drops the controls and shows who decided', () => {
    // clause: DECISION_CARD-12
    const w = mountCard({ answered: 'Ann Martin decided · approve' })
    expect(w.get('[data-testid="card-answered"]').text()).toBe('Ann Martin decided · approve')
    expect(w.find('[data-testid="card-action"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-text"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-toggle"]').exists()).toBe(false)
    w.unmount()
  })

  it('an error renders above the actions', () => {
    // clause: DECISION_CARD-12
    const w = mountCard({ error: 'Could not record decision.' })
    const errorEl = w.get('[data-testid="card-error"]')
    expect(errorEl.text()).toBe('Could not record decision.')
    // the error precedes the first action in document order
    const first = w.findAll('[data-testid="card-action"]')[0].element
    expect(errorEl.element.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
    w.unmount()
  })
})
