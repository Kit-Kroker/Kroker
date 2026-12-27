import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import ProposalDetail from './ProposalDetail.vue'

// T1603 RED: the thread's proposal detail as a second mapper onto the
// design-system DecisionCard (v14 §3 Proposals; FR-DEC-040..043; the card
// anatomy is P:2053-2107). Props: proposal, canAct, busy?, error?; emits
// measure / apply / dismiss with the proposal's id. The DS card keeps its
// DEFAULT hooks (card-kicker, card-schema, card-title, card-where,
// card-field, card-action, card-details-toggle, card-details, card-foot);
// the measure action keeps proposal-measure-btn.

type Proposal = components['schemas']['Proposal']

const makeProposal = (overrides: Partial<Proposal> = {}): Proposal => ({
  id: 'prp_01',
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  definition_change: 'chg_01',
  now: 'The planner skips the dependency check.',
  proposed: 'Add a dependency check before the task split.',
  why: 'It reduces rework on multi-file tasks.',
  state: 'not_measured',
  verdict: null,
  metrics: [],
  measurement_run_id: null,
  applied_version: null,
  dismissed_by: null,
  ...overrides,
})

const mountDetail = (
  proposal: Proposal,
  props: { canAct?: boolean; busy?: boolean; error?: string | null } = {},
) => mount(ProposalDetail, { props: { proposal, canAct: true, ...props } })

describe('ProposalDetail', () => {
  it('the head for each of the five states: kicker, schema, title', () => {
    const states: Array<[Proposal['state'], string]> = [
      ['not_measured', 'Not measured yet'],
      ['measuring', 'Measuring…'],
      ['measured', 'Measured · done'],
      ['applied', 'Applied · new version'],
      ['dismissed', 'Dismissed'],
    ]
    for (const [state, schema] of states) {
      const w = mountDetail(makeProposal({ state }))
      expect(w.get('[data-testid="card-kicker"]').text()).toBe('Proposal')
      expect(w.get('[data-testid="card-schema"]').text()).toBe(schema)
      expect(w.get('[data-testid="card-title"]').text()).toBe(
        'Add a dependency check before the task split.',
      )
      w.unmount()
    }
  })

  it('the schema carries the verdict label for a measured proposal', () => {
    for (const [verdict, label] of [
      ['helped', 'Measured · helped'],
      ['hurt', 'Measured · hurt'],
      ['no_observed_effect', 'Measured · no observed effect'],
      ['confounded', 'Measured · confounded'],
    ] as const) {
      const w = mountDetail(makeProposal({ state: 'measured', verdict }))
      expect(w.get('[data-testid="card-schema"]').text()).toBe(label)
      w.unmount()
    }
    // a null verdict reads done
    const w = mountDetail(makeProposal({ state: 'measured', verdict: null }))
    expect(w.get('[data-testid="card-schema"]').text()).toBe('Measured · done')
    w.unmount()
  })

  it('Now / Proposed / Why are the first three rows, in order, and the only ones', () => {
    const w = mountDetail(makeProposal({ state: 'not_measured' }))
    const fields = w.findAll('[data-testid="card-field"]')
    expect(fields).toHaveLength(3)
    expect(fields[0].text()).toContain('Now')
    expect(fields[0].text()).toContain('The planner skips the dependency check.')
    expect(fields[1].text()).toContain('Proposed')
    expect(fields[1].text()).toContain('Add a dependency check before the task split.')
    expect(fields[2].text()).toContain('Why')
    expect(fields[2].text()).toContain('It reduces rework on multi-file tasks.')
    w.unmount()
  })

  it('the where line reads Suggested by the retro after recent runs', () => {
    const w = mountDetail(makeProposal())
    expect(w.get('[data-testid="card-where"]').text()).toBe(
      'Suggested by the retro after recent runs',
    )
    w.unmount()
  })

  it('a measured proposal adds a row per metric with the exact key and value', () => {
    const w = mountDetail(
      makeProposal({
        state: 'measured',
        verdict: 'helped',
        metrics: [
          { metric: 'pass_rate', before: 0.61, after: 0.72 },
          { metric: 'latency_ms', before: 210, after: 180 },
        ],
      }),
    )
    const fields = w.findAll('[data-testid="card-field"]')
    // Now / Proposed / Why + two metrics + verdict
    expect(fields).toHaveLength(6)
    expect(fields[3].text()).toBe('measured · pass_rate0.61  →  0.72')
    expect(fields[4].text()).toBe('measured · latency_ms210  →  180')
    // helped: the verdict row carries no suffix
    expect(fields[5].text()).toBe('verdicthelped')
    w.unmount()
  })

  it('a null metric side reads an em dash', () => {
    const w = mountDetail(
      makeProposal({
        state: 'measured',
        verdict: 'no_observed_effect',
        metrics: [{ metric: 'error_rate', before: 0.05, after: null }],
      }),
    )
    const fields = w.findAll('[data-testid="card-field"]')
    expect(fields[3].text()).toBe('measured · error_rate0.05  →  —')
    // not helped: the verdict row carries the cost suffix
    expect(fields[4].text()).toBe(
      'verdictno observed effect · applying adds cost without a measured gain',
    )
    w.unmount()
  })

  it('the where line is the only routing line: no lead, waiting, deadline or answered', () => {
    const w = mountDetail(makeProposal())
    expect(w.find('[data-testid="card-lead"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-waiting"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-deadline"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-answered"]').exists()).toBe(false)
    expect(w.find('[data-testid="card-open-chat"]').exists()).toBe(false)
    w.unmount()
  })

  it('the details rows and the foot sit behind the details toggle', async () => {
    const w = mountDetail(makeProposal({ measurement_run_id: 'run_measure_01', state: 'measured' }))
    expect(w.find('[data-testid="card-details"]').exists()).toBe(false)
    await w.get('[data-testid="card-details-toggle"]').trigger('click')
    const details = w.get('[data-testid="card-details"]').text()
    expect(details).toContain('target · chg_01')
    expect(details).toContain('basis · run run_measure_01')
    expect(details).toContain('source · retro pass')
    expect(w.get('[data-testid="card-foot"]').text()).toBe(
      'One change per measurement: the benchmark runs this change alone against the live version, so the result is not confounded. Apply creates a new version that goes through prompt-gate like any PR; nothing changes before that.',
    )
    w.unmount()

    const unmeasured = mountDetail(makeProposal())
    await unmeasured.get('[data-testid="card-details-toggle"]').trigger('click')
    expect(unmeasured.get('[data-testid="card-details"]').text()).toContain('basis · not measured')
    unmeasured.unmount()
  })

  it('the unmeasured state offers Measure on benchmark and Dismiss, never Apply', () => {
    const w = mountDetail(makeProposal({ state: 'not_measured' }))
    // the buttons carry ONLY their own hooks — card-action never appears
    expect(w.findAll('[data-testid="card-action"]')).toHaveLength(0)
    const measure = w.get('[data-testid="proposal-measure-btn"]')
    const dismiss = w.get('[data-testid="proposal-dismiss-btn"]')
    expect(measure.text()).toBe('Measure on benchmark')
    expect(measure.classes()).toContain('action-primary')
    expect(dismiss.text()).toBe('Dismiss')
    expect(dismiss.classes()).toContain('action-default')
    // FR-DEC-043
    expect(w.find('[data-testid="proposal-apply-btn"]').exists()).toBe(false)
    // no outcome lines and no title attributes anywhere
    expect(w.findAll('[data-testid="card-outcome"]')).toHaveLength(0)
    for (const b of [measure, dismiss]) expect(b.attributes('title')).toBeUndefined()
    w.unmount()
  })

  it('a measured proposal offers Apply and Dismiss; Apply follows the verdict', () => {
    const helped = mountDetail(makeProposal({ state: 'measured', verdict: 'helped' }))
    expect(helped.findAll('[data-testid="card-action"]')).toHaveLength(0)
    const apply = helped.get('[data-testid="proposal-apply-btn"]')
    expect(apply.text()).toBe('Apply as new version')
    expect(apply.classes()).toContain('action-primary')
    const dismiss = helped.get('[data-testid="proposal-dismiss-btn"]')
    expect(dismiss.text()).toBe('Dismiss')
    helped.unmount()

    const hurt = mountDetail(makeProposal({ state: 'measured', verdict: 'hurt' }))
    expect(hurt.findAll('[data-testid="card-action"]')).toHaveLength(0)
    const hurtApply = hurt.get('[data-testid="proposal-apply-btn"]')
    expect(hurtApply.text()).toBe('Apply as new version')
    expect(hurtApply.classes()).toContain('action-default')
    expect(hurt.get('[data-testid="proposal-dismiss-btn"]').text()).toBe('Dismiss')
    hurt.unmount()
  })

  it('measuring, applied and dismissed render no buttons at all', () => {
    for (const state of ['measuring', 'applied', 'dismissed'] as const) {
      const w = mountDetail(makeProposal({ state }))
      expect(
        w.findAll(
          '[data-testid="proposal-measure-btn"], [data-testid="proposal-apply-btn"], [data-testid="proposal-dismiss-btn"]',
        ),
        state,
      ).toHaveLength(0)
      w.unmount()
    }
  })

  it('a non-acting principal sees no buttons', () => {
    const w = mountDetail(makeProposal({ state: 'not_measured' }), { canAct: false })
    expect(
      w.findAll(
        '[data-testid="proposal-measure-btn"], [data-testid="proposal-apply-btn"], [data-testid="proposal-dismiss-btn"]',
      ),
    ).toHaveLength(0)
    // the rest of the card stays
    expect(w.get('[data-testid="card-title"]').exists()).toBe(true)
    expect(w.findAll('[data-testid="card-field"]').length).toBeGreaterThan(0)
    w.unmount()
  })

  it.each([
    ['measure', 'proposal-measure-btn', { state: 'not_measured' }],
    ['apply', 'proposal-apply-btn', { state: 'measured', verdict: 'helped' }],
    ['dismiss', 'proposal-dismiss-btn', { state: 'not_measured' }],
  ])('%s clicks emit the event with the proposal id', (event, hook, overrides) => {
    const w = mountDetail(makeProposal({ ...overrides } as Partial<Proposal>))
    const button = w.findAll('button').find((b) => b.attributes('data-testid') === hook)
    expect(button, hook).toBeTruthy()
    w.get(`[data-testid="${hook}"]`).trigger('click')
    expect(w.emitted(event)).toEqual([['prp_01']])
    w.unmount()
  })

  it('busy disables every button', async () => {
    const w = mountDetail(makeProposal({ state: 'not_measured' }), { busy: true })
    const buttons = w.findAll(
      '[data-testid="proposal-measure-btn"], [data-testid="proposal-apply-btn"], [data-testid="proposal-dismiss-btn"]',
    )
    expect(buttons.length).toBeGreaterThan(0)
    for (const b of buttons) {
      expect((b.element as HTMLButtonElement).disabled).toBe(true)
    }
    await w.get('[data-testid="proposal-measure-btn"]').trigger('click')
    expect(w.emitted('measure')).toBeUndefined()
    w.unmount()
  })

  it('an error renders above the card', () => {
    const w = mountDetail(makeProposal(), { error: 'Could not start measuring.' })
    const errorEl = w.get('[data-testid="proposal-error"]')
    expect(errorEl.text()).toBe('Could not start measuring.')
    const first = w.get('[data-testid="decision-card"]').element
    expect(errorEl.element.compareDocumentPosition(first) & Node.DOCUMENT_POSITION_FOLLOWING).toBe(
      Node.DOCUMENT_POSITION_FOLLOWING,
    )
    w.unmount()
  })
})
