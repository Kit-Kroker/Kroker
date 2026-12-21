import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { resetClassBDecoder, setClassBDecoder } from '../../shared/classB'
import type { components } from '../../api/generated/control-plane/schema'
import WorkCard from './WorkCard.vue'

// T1701 RED: the Work card's content (v14 §4.1; P:1786-1799). The card
// renders ONLY the content — the Kanban supplies the shell. Props: run;
// emits open(runId). Outcome lines carry is-<outcome>; the queued dot is
// is-hollow; waiting cards read the waiting copy in --status-waiting.

type RunCard = components['schemas']['RunCard']

const PAT = { id: 'usr_pat_01', kind: 'person' as const, display_name: 'Pat' }

function makeRun(overrides: Partial<RunCard> & { id: string }): RunCard {
  return {
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'chain',
    source: 'linear',
    outcome: 'running',
    external_reference: 'ENG-412',
    title: 'Fix tax rounding',
    where: ['code'],
    graph_sha: null,
    graph_name: 'default',
    started_by: PAT,
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 5400,
    cost_usd: 4.12,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    ...overrides,
  } as RunCard
}

const mountCard = (run: RunCard) => mount(WorkCard, { props: { run } })

describe('WorkCard', () => {
  it('the head shows the mode chip first, the source chip, the ref, and the id', () => {
    const w = mountCard(makeRun({ id: 'run_a' }))
    const head = w.get('[data-testid="work-card-head"]')
    expect(head.find('.cmp-mode-chip').exists()).toBe(true)
    // the mode chip comes before the source chip
    const sourceChip = head.get('[data-testid="work-card-source"]')
    expect(sourceChip.text()).toBe('Linear')
    expect(
      head.element.innerHTML.indexOf('cmp-mode-chip') <
        head.element.innerHTML.indexOf('work-card-source'),
    ).toBe(true)
    expect(w.get('[data-testid="work-card-ref"]').text()).toBe('ENG-412')
    expect(w.get('[data-testid="work-card-id"]').text()).toContain('run_a')
    w.unmount()
  })

  it('a run without an external reference reads an em dash', () => {
    const w = mountCard(makeRun({ id: 'run_b', external_reference: null }))
    expect(w.get('[data-testid="work-card-ref"]').text()).toBe('—')
    w.unmount()
  })

  it('the title is the decoded wire title', () => {
    const wire = 'Encoded &lt;title&gt; here'
    const w = mountCard(makeCard_title_run())
    expect(w.get('[data-testid="work-card-title"]').text()).toBe(wire)
    w.unmount()

    // the card routes the title through decodeClassB before showing it
    setClassBDecoder(() => 'Decoded title')
    const d = mountCard(makeCard_title_run())
    expect(d.get('[data-testid="work-card-title"]').text()).toBe('Decoded title')
    d.unmount()
    resetClassBDecoder()
  })

  it('waiting cards read waiting on you, in the waiting colour, with a filled dot', () => {
    const w = mountCard(makeRun({ id: 'run_w1', needs_me: true, waiting_on: 'Dana' }))
    const line = w.get('[data-testid="work-card-outcome"]')
    expect(line.text()).toContain('waiting on you')
    expect(line.classes()).toContain('is-waiting')
    expect(line.find('.dot').classes()).not.toContain('is-hollow')
    w.unmount()
  })

  it('waiting on a named person reads their name', () => {
    const w = mountCard(makeRun({ id: 'run_w2', needs_me: false, waiting_on: 'Dana' }))
    expect(w.get('[data-testid="work-card-outcome"]').text()).toContain('waiting on Dana')
    expect(w.get('[data-testid="work-card-outcome"]').classes()).toContain('is-waiting')
    w.unmount()
  })

  it.each([
    ['running', 'is-running'],
    ['completed', 'is-done'],
    ['failed', 'is-failed'],
    ['rejected', 'is-failed'],
    ['escalated', 'is-waiting'],
    ['queued', 'is-queued'],
  ])('a %s run reads its outcome with the %s look', (outcome, cls) => {
    const w = mountCard(makeRun({ id: 'run_o', outcome: outcome as RunCard['outcome'] }))
    const line = w.get('[data-testid="work-card-outcome"]')
    expect(line.classes()).toContain(cls)
    expect(line.text()).toContain(outcome)
    w.unmount()
  })

  it('a queued run shows the hollow dot', () => {
    const w = mountCard(makeRun({ id: 'run_q', outcome: 'queued' }))
    expect(w.get('[data-testid="work-card-outcome"] .dot').classes()).toContain('is-hollow')
    w.unmount()
  })

  it('a running non-waiting run does not read as waiting', () => {
    const w = mountCard(makeRun({ id: 'run_plain' }))
    expect(w.get('[data-testid="work-card-outcome"]').text()).not.toContain('waiting on')
    w.unmount()
  })

  it('a swarm where line reads criteria, agents and claims; a chain reads its where', () => {
    const swarm = mountCard(
      makeRun({
        id: 'run_swm',
        mode: 'swarm',
        criteria_verified: 2,
        criteria_total: 3,
        agents_active: 1,
        claims_used: 1,
        claims_max: 2,
      }),
    )
    expect(swarm.get('[data-testid="work-card-where"]').text()).toBe(
      'criteria 2/3 · 1 agents · claims 1/2',
    )
    swarm.unmount()

    const chain = mountCard(makeRun({ id: 'run_ch', where: ['code', 'review'] }))
    expect(chain.get('[data-testid="work-card-where"]').text()).toBe('code · review')
    chain.unmount()

    const graphOnly = mountCard(makeRun({ id: 'run_g', where: [], graph_name: 'standard' }))
    expect(graphOnly.get('[data-testid="work-card-where"]').text()).toBe('standard')
    graphOnly.unmount()

    const bare = mountCard(makeRun({ id: 'run_x', where: [], graph_name: null }))
    expect(bare.get('[data-testid="work-card-where"]').text()).toBe('—')
    bare.unmount()
  })

  it('the footer shows the owner, the cost and the elapsed', () => {
    const w = mountCard(makeRun({ id: 'run_f' }))
    const footer = w.get('[data-testid="work-card-footer"]')
    expect(footer.text()).toContain('Pat')
    expect(footer.text()).toContain('$4.12')
    expect(footer.text()).toContain('1h 30m')
    w.unmount()

    const unpriced = mountCard(makeRun({ id: 'run_f2', cost_usd: null }))
    expect(unpriced.get('[data-testid="work-card-footer"]').text()).toContain('unpriced')
    unpriced.unmount()
  })

  it('the Open button follows the run: Decide when waiting on you, else Open swarm / Open chat', async () => {
    const decide = mountCard(makeRun({ id: 'run_d', needs_me: true }))
    expect(decide.get('[data-testid="work-open-run_d"]').text()).toBe('Decide')
    decide.unmount()

    const swarm = mountCard(makeRun({ id: 'run_s', mode: 'swarm' }))
    expect(swarm.get('[data-testid="work-open-run_s"]').text()).toBe('Open swarm')
    swarm.unmount()

    const chain = mountCard(makeRun({ id: 'run_c' }))
    expect(chain.get('[data-testid="work-open-run_c"]').text()).toBe('Open chat')
    chain.unmount()
  })

  it('the waiting Decide button carries the waiting look', () => {
    const w = mountCard(makeRun({ id: 'run_dw', needs_me: true }))
    expect(w.get('[data-testid="work-open-run_dw"]').classes()).toContain('is-waiting')
    w.unmount()
  })

  it('a rerun shows the note after the id', () => {
    const w = mountCard(makeRun({ id: 'run_r', rerun_of: 'run_orig' }))
    expect(w.get('[data-testid="work-card-id"]').text()).toContain('re-run of run_orig')
    w.unmount()
  })

  it('the Open button emits open with the run id', async () => {
    const w = mountCard(makeRun({ id: 'run_e' }))
    await w.get('[data-testid="work-open-run_e"]').trigger('click')
    expect(w.emitted('open')).toEqual([['run_e']])
    w.unmount()
  })
})

// helper used by the title test: a class-B encoded title
function makeCard_title_run(): RunCard {
  return makeRun({ id: 'run_t', title: 'Encoded &lt;title&gt; here' }) as RunCard
}
