import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import WorkTable from './WorkTable.vue'

// T1702 RED: the Work table (v14 §4.1 Table columns; AS-WRK-06; P:1811-1836).
// Props: runs; emits open(run). Ten columns; one row per run in the order
// given; the words and tones shared with the board card via workCopy.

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

const mountTable = (runs: RunCard[]) => mount(WorkTable, { props: { runs } })

const COLS = [
  'run',
  'item',
  'graph',
  'arm',
  'outcome',
  'where',
  'revise',
  'cost',
  'elapsed',
  'open',
] as const

describe('WorkTable', () => {
  it('renders the ten headers in AS-WRK-06 order; Open is visually hidden', () => {
    const w = mountTable([makeRun({ id: 'run_a' })])
    const wrapper = w.get('[data-testid="work-table"]')
    expect(wrapper.attributes('role')).toBe('table')
    expect(wrapper.attributes('aria-label')).toBe('Work items')
    const head = w.get('[data-testid="work-table-head"]')
    expect(head.attributes('role')).toBe('row')
    const headers = head.findAll('[role="columnheader"]')
    expect(headers).toHaveLength(10)
    const hooks = [
      'work-th-run',
      'work-th-item',
      'work-th-graph',
      'work-th-arm',
      'work-th-outcome',
      'work-th-where',
      'work-th-revise',
      'work-th-cost',
      'work-th-elapsed',
      'work-th-open',
    ]
    headers.forEach((header, i) => expect(header.attributes('data-testid')).toBe(hooks[i]))
    expect(headers.map((header) => header.text())).toEqual([
      'Run',
      'Work item',
      'Graph',
      'Arm',
      'Outcome',
      'Where / reason',
      'revise',
      'Cost',
      'Elapsed',
      'Open',
    ])
    // the prototype leaves the Open header blank on screen
    expect(headers[9].get('span.vh').text()).toBe('Open')
    w.unmount()
  })

  it('renders one row per run in the order given, with ten hooked cells each', () => {
    const w = mountTable([makeRun({ id: 'run_a' }), makeRun({ id: 'run_b' })])
    const rows = w.findAll('[data-testid^="work-row-"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].attributes('data-testid')).toBe('work-row-run_a')
    expect(rows[1].attributes('data-testid')).toBe('work-row-run_b')
    for (const row of rows) {
      expect(row.attributes('role')).toBe('row')
      expect(row.findAll('[role="cell"]')).toHaveLength(10)
    }
    for (const col of COLS) {
      expect(w.get(`[data-testid="work-cell-run_a-${col}"]`).exists()).toBe(true)
    }
    // the named parts the two composite cells carry
    expect(w.get('[data-testid="work-cell-run_a-run-id"]').exists()).toBe(true)
    expect(w.get('[data-testid="work-cell-run_a-run-mode"]').exists()).toBe(true)
    expect(w.get('[data-testid="work-cell-run_a-item-title"]').exists()).toBe(true)
    expect(w.get('[data-testid="work-cell-run_a-item-meta"]').exists()).toBe(true)
    expect(w.get('[data-testid="work-cell-run_a-outcome-text"]').exists()).toBe(true)
    w.unmount()

    const empty = mountTable([])
    expect(empty.findAll('[data-testid^="work-row-"]')).toHaveLength(0)
    empty.unmount()
  })

  it('the Run cell reads the id over Chain / Swarm / an unknown mode as it came', () => {
    const w = mountTable([
      makeRun({ id: 'run_c1' }),
      makeRun({ id: 'run_c2', mode: 'swarm' }),
      makeRun({ id: 'run_c3', mode: 'hybrid_graph' }),
    ])
    expect(w.get('[data-testid="work-cell-run_c1-run-id"]').text()).toBe('run_c1')
    expect(w.get('[data-testid="work-cell-run_c1-run-mode"]').text()).toBe('Chain')
    expect(w.get('[data-testid="work-cell-run_c2-run-mode"]').text()).toBe('Swarm')
    expect(w.get('[data-testid="work-cell-run_c3-run-mode"]').text()).toBe('hybrid_graph')
    w.unmount()
  })

  it('a re-run reads its note after the mode', () => {
    const w = mountTable([makeRun({ id: 'run_r', rerun_of: 'run_orig' })])
    expect(w.get('[data-testid="work-cell-run_r-run-mode"]').text()).toContain('re-run of run_orig')
    w.unmount()
  })

  it('the Work item line reads the title over source · reference · owner', () => {
    const w = mountTable([makeRun({ id: 'run_i1' })])
    expect(w.get('[data-testid="work-cell-run_i1-item-title"]').text()).toBe('Fix tax rounding')
    expect(w.get('[data-testid="work-cell-run_i1-item-meta"]').text()).toBe(
      'Linear · ENG-412 · Pat',
    )
    w.unmount()

    const bare = mountTable([makeRun({ id: 'run_i2', external_reference: null })])
    expect(bare.get('[data-testid="work-cell-run_i2-item-meta"]').text()).toBe('Linear · — · Pat')
    bare.unmount()

    const idOnly = mountTable([
      makeRun({
        id: 'run_i3',
        started_by: { id: 'usr_bot_01', kind: 'agent', display_name: null },
      }),
    ])
    expect(idOnly.get('[data-testid="work-cell-run_i3-item-meta"]').text()).toBe(
      'Linear · ENG-412 · usr_bot_01',
    )
    idOnly.unmount()

    const oddSource = mountTable([makeRun({ id: 'run_i4', source: 'weird_src' })])
    expect(oddSource.get('[data-testid="work-cell-run_i4-item-meta"]').text()).toBe(
      'weird_src · ENG-412 · Pat',
    )
    oddSource.unmount()
  })

  it('Graph reads the name, the digest’s first seven characters, or an em dash', () => {
    const named = mountTable([makeRun({ id: 'run_g1' })])
    expect(named.get('[data-testid="work-cell-run_g1-graph"]').text()).toBe('default')
    named.unmount()

    const digest = mountTable([
      makeRun({ id: 'run_g2', graph_name: null, graph_sha: 'abcdef0123456789' }),
    ])
    expect(digest.get('[data-testid="work-cell-run_g2-graph"]').text()).toBe('abcdef0')
    digest.unmount()

    const bare = mountTable([makeRun({ id: 'run_g3', graph_name: null, graph_sha: null })])
    expect(bare.get('[data-testid="work-cell-run_g3-graph"]').text()).toBe('—')
    bare.unmount()
  })

  it('Arm and revise read an em dash (FR-X-018)', () => {
    const w = mountTable([makeRun({ id: 'run_ar' })])
    expect(w.get('[data-testid="work-cell-run_ar-arm"]').text()).toBe('—')
    expect(w.get('[data-testid="work-cell-run_ar-revise"]').text()).toBe('—')
    w.unmount()
  })

  it.each([
    ['needs_me', { needs_me: true }, 'waiting on you', 'is-waiting'],
    ['waiting_on', { needs_me: false, waiting_on: 'Dana' }, 'waiting on Dana', 'is-waiting'],
    ['running', {}, 'running', 'is-running'],
    ['queued', { outcome: 'queued' }, 'queued', 'is-queued'],
    ['completed', { outcome: 'completed' }, 'completed', 'is-done'],
    ['failed', { outcome: 'failed' }, 'failed', 'is-failed'],
    ['rejected', { outcome: 'rejected' }, 'rejected', 'is-failed'],
    ['escalated', { outcome: 'escalated' }, 'escalated', 'is-waiting'],
    ['an unknown outcome', { outcome: 'weird_state' }, 'weird_state', ''],
  ])('a %s run reads "%s" with the %s tone', (state, overrides, text, tone) => {
    const w = mountTable([makeRun({ id: 'run_o', ...overrides })])
    const line = w.get('[data-testid="work-cell-run_o-outcome"]')
    expect(w.get('[data-testid="work-cell-run_o-outcome-text"]').text()).toBe(text)
    if (tone === '') {
      expect(
        line.classes().filter((cls) => cls.startsWith('is-')),
        `${state} carries no tone`,
      ).toEqual([])
    } else {
      expect(line.classes()).toContain(tone)
    }
    w.unmount()
  })

  it('only the queued run’s dot is hollow', () => {
    const w = mountTable([
      makeRun({ id: 'run_q', outcome: 'queued' }),
      makeRun({ id: 'run_n' }),
      makeRun({ id: 'run_w', needs_me: true }),
    ])
    expect(w.get('[data-testid="work-cell-run_q-outcome"] .dot').classes()).toContain('is-hollow')
    expect(w.get('[data-testid="work-cell-run_n-outcome"] .dot').classes()).not.toContain(
      'is-hollow',
    )
    expect(w.get('[data-testid="work-cell-run_w-outcome"] .dot').classes()).not.toContain(
      'is-hollow',
    )
    w.unmount()
  })

  it('Where / reason: a swarm reads criteria; a chain its nodes; nothing an em dash', () => {
    const swarm = mountTable(makeSwarm())
    expect(swarm.get('[data-testid="work-cell-run_sw-where"]').text()).toBe(
      'criteria 2/3 · 1 agents · claims 1/2',
    )
    swarm.unmount()

    const chain = mountTable([makeRun({ id: 'run_ch', where: ['code', 'review'] })])
    expect(chain.get('[data-testid="work-cell-run_ch-where"]').text()).toBe('code · review')
    chain.unmount()

    const bare = mountTable([makeRun({ id: 'run_bare', where: [], graph_name: null })])
    expect(bare.get('[data-testid="work-cell-run_bare-where"]').text()).toBe('—')
    bare.unmount()
  })

  it('Cost reads $3.20 for 3.2 and exactly unpriced for null', () => {
    const priced = mountTable([makeRun({ id: 'run_p', cost_usd: 3.2 })])
    expect(priced.get('[data-testid="work-cell-run_p-cost"]').text()).toBe('$3.20')
    priced.unmount()

    const unpriced = mountTable([makeRun({ id: 'run_u', cost_usd: null })])
    expect(unpriced.get('[data-testid="work-cell-run_u-cost"]').text()).toBe('unpriced')
    unpriced.unmount()
  })

  it('Elapsed reads the shared label', () => {
    const w = mountTable([
      makeRun({ id: 'run_e1', elapsed_s: 42 }),
      makeRun({ id: 'run_e2', elapsed_s: 300 }),
      makeRun({ id: 'run_e3', elapsed_s: 5400 }),
    ])
    expect(w.get('[data-testid="work-cell-run_e1-elapsed"]').text()).toBe('42s')
    expect(w.get('[data-testid="work-cell-run_e2-elapsed"]').text()).toBe('5m')
    expect(w.get('[data-testid="work-cell-run_e3-elapsed"]').text()).toBe('1h 30m')
    w.unmount()
  })

  it('the Open button follows the run; the waiting look is needs_me’s alone', () => {
    const w = mountTable([
      makeRun({ id: 'run_d', needs_me: true }),
      makeRun({ id: 'run_s', mode: 'swarm' }),
      makeRun({ id: 'run_c' }),
      makeRun({ id: 'run_w2', needs_me: false, waiting_on: 'Dana' }),
    ])
    expect(w.get('[data-testid="work-open-run_d"]').text()).toBe('Decide')
    expect(w.get('[data-testid="work-open-run_d"]').classes()).toContain('is-waiting')
    expect(w.get('[data-testid="work-open-run_s"]').text()).toBe('Open swarm')
    expect(w.get('[data-testid="work-open-run_c"]').text()).toBe('Open chat')
    // waiting on someone else is not the waiting look
    expect(w.get('[data-testid="work-open-run_w2"]').text()).toBe('Open chat')
    expect(w.get('[data-testid="work-open-run_w2"]').classes()).not.toContain('is-waiting')
    w.unmount()
  })

  it('Open emits the run it was clicked on', async () => {
    const run = makeRun({ id: 'run_e' })
    const w = mountTable([run])
    await w.get('[data-testid="work-open-run_e"]').trigger('click')
    expect(w.emitted('open')).toEqual([[run]])
    w.unmount()
  })

  it('a row carries is-waiting when it waits on anyone, and otherwise not', () => {
    const w = mountTable([
      makeRun({ id: 'run_w1', needs_me: true }),
      makeRun({ id: 'run_w2', needs_me: false, waiting_on: 'Dana' }),
      makeRun({ id: 'run_plain' }),
    ])
    expect(w.get('[data-testid="work-row-run_w1"]').classes()).toContain('is-waiting')
    expect(w.get('[data-testid="work-row-run_w2"]').classes()).toContain('is-waiting')
    expect(w.get('[data-testid="work-row-run_plain"]').classes()).not.toContain('is-waiting')
    w.unmount()
  })
})

function makeSwarm(): RunCard[] {
  return [
    makeRun({
      id: 'run_sw',
      mode: 'swarm',
      criteria_verified: 2,
      criteria_total: 3,
      agents_active: 1,
      claims_used: 1,
      claims_max: 2,
    }),
  ]
}
