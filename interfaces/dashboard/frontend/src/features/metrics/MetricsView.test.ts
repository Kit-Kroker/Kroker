import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import MetricsView from './MetricsView.vue'

// T1905 RED: the metrics screen (v14 §12; FR-RD-010..014, AS-RD-02,
// AS-RD-03, FR-X-018; P:1837-1976). Every block reads its own wire read and
// fails on its own; what a read does not carry reads 'not measured' or
// 'not recorded'; a late answer never replaces a newer period.

const server = useMswServer()

const stub = { props: ['to'], template: '<a :href="to" class="stub-link"><slot /></a>' }
const mountMetrics = () => mount(MetricsView, { global: { stubs: { RouterLink: stub } } })

const PROJECT = { id: 'prj_billing', name: 'Billing' }
const money = (amount: number) => ({ amount, currency: 'USD' })

const KPIS = {
  period: '30d',
  project: PROJECT,
  finished_without_person: { value: 37, unit: 'runs', sparkline: [20, 30, 37], delta: 4 },
  cost_per_merged_pr: { value: 12.02, unit: 'usd', sparkline: [14, 12.02], delta: -0.31 },
  merged_prs_per_week: { value: null, unit: 'runs_per_week', sparkline: [], delta: null },
  median_wait_on_you: { value: null, unit: 'seconds', sparkline: [900, 450], delta: -120 },
}

const CLOSED = {
  project: PROJECT,
  weeks: [
    { week_start: '2026-11-17', by_outcome: { completed: 2 }, total: 2 },
    {
      week_start: '2026-11-24',
      by_outcome: { completed: 3, escalated: 1, revised: 2, failed: 0 },
      total: 6,
    },
    { week_start: '2026-12-01', by_outcome: { failed: 1 }, total: 1 },
    { week_start: '2026-12-08', by_outcome: { completed: 4, rejected: 1 }, total: 5 },
    { week_start: '2026-12-15', by_outcome: { completed: 1 }, total: 1 },
  ],
}

const RUNTIME = {
  period: '30d',
  project: PROJECT,
  runs: 24,
  total_s: 50100,
  median_run_s: 4500,
  stages: [
    { stage: 'code', elapsed_s: 15600, share: 0.31 },
    { stage: 'review', elapsed_s: 10000, share: 0.2 },
    { stage: 'qa', elapsed_s: 7500, share: 0.15 },
    { stage: 'planning', elapsed_s: 6000, share: 0.12 },
    { stage: 'architecture', elapsed_s: 5000, share: 0.1 },
    { stage: 'quality_gate', elapsed_s: 3500, share: 0.07 },
    { stage: 'intake', elapsed_s: 2500, share: 0.05 },
  ],
}

const BYSOURCE = {
  period: '30d',
  project: PROJECT,
  sources: [
    { source: 'console', runs: 20, merged: 15, unpriced_runs: 0, cost_usd: money(151.8) },
    { source: 'github', runs: 8, merged: 6, unpriced_runs: 2, cost_usd: null },
    { source: 'chat', runs: 5, merged: 0, unpriced_runs: 0, cost_usd: null },
  ],
}

const CHAIN = {
  period: '30d',
  project: PROJECT,
  chain: { cases: 12, verified_share: 0.81, rework: 1.5, merged: 9, cost_usd: money(120.2) },
  swarm: { cases: 12, verified_share: null, rework: null, merged: 0, cost_usd: null },
}

const DECISIONS = {
  period: '30d',
  project: PROJECT,
  decisions: 18,
  median_s: 5400,
  p90_s: 9000,
  by_role: {
    owner: { median_s: null, decisions: 0 },
    tech_lead: { median_s: 7200, decisions: 7 },
    developer: { median_s: 3600, decisions: 5 },
  },
}

const PROPOSALS = {
  items: [
    { id: 'prp_1', state: 'not_measured' },
    { id: 'prp_2', state: 'measuring' },
    { id: 'prp_3', state: 'measured' },
    { id: 'prp_4', state: 'applied' },
  ],
  next_cursor: null,
}

const LAB = {
  as_of: '2026-01-15T03:00:00Z',
  tiles: [
    { key: 'hidden_score', series: [{ date: '2026-01-14', value: 0.82 }] },
    { key: 'gap', series: [{ date: '2026-01-14', value: null }] },
    { key: 'gate_refusals', series: [] },
    { key: 'flagged_share', series: [] },
    { key: 'cost_per_point', series: [] },
    { key: 'island_diversity', series: [] },
  ],
}

function mockMetrics(over: Record<string, unknown> = {}) {
  const urls: string[] = []
  const answer = (key: string, body: unknown) =>
    over[key] === 'fail'
      ? HttpResponse.json({ detail: 'down' }, { status: 500 })
      : HttpResponse.json((over[key] ?? body) as never)
  server.use(
    http.get('*/api/v1/metrics/kpis', ({ request }) => {
      urls.push(String(new URL(request.url)))
      return answer('kpis', KPIS)
    }),
    http.get('*/api/v1/metrics/closed-runs', () => answer('closedRuns', CLOSED)),
    http.get('*/api/v1/metrics/run-time', () => answer('runTime', RUNTIME)),
    http.get('*/api/v1/metrics/by-source', () => answer('bySource', BYSOURCE)),
    http.get('*/api/v1/metrics/chain-vs-swarm', () => answer('chainVsSwarm', CHAIN)),
    http.get('*/api/v1/metrics/decisions', () => answer('decisions', DECISIONS)),
    http.get('*/api/v1/proposals', () => answer('proposals', PROPOSALS)),
    http.get('*/data/v1/lab/health', () => answer('labHealth', LAB)),
  )
  return { urls }
}

async function seedMe(projects = 2, selected: string | null = null) {
  const auth = useAuthStore()
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: Array.from({ length: projects }, (_, i) => ({
          project: { id: `prj_${i}`, name: i === 0 ? 'Billing' : `Project ${i}` },
          role: 'developer',
        })),
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  auth.selectedProjectId = selected
  await auth.loadMe()
}

const kpi = (w: ReturnType<typeof mountMetrics>, key: string) => w.get(`[data-testid="kpi-${key}"]`)

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('MetricsView', () => {
  it('the head reads the lede with the run count, the Compare link and the pressed period', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()

    expect(w.get('h1').text()).toBe('Metrics')
    expect(w.get('[data-testid="metrics-lede"]').text()).toBe(
      'How the factory does on real work: 24 runs in the last 30 days. Benchmark arms are in Compare.',
    )
    const compare = w.get('[data-testid="metrics-lede"] a')
    expect(compare.attributes('href')).toBe('/compare')
    expect(w.get('[data-testid="period-30d"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="period-7d"]').attributes('aria-pressed')).toBe('false')
    // a failing run-time read falls back to the shorter lede
    w.unmount()
    mockMetrics({ runTime: 'fail' })
    const second = mountMetrics()
    await flushPromises()
    expect(second.get('[data-testid="metrics-lede"]').text()).toBe(
      'How the factory does on real work, last 30 days. Benchmark arms are in Compare.',
    )
    second.unmount()
  })

  it('the period switch re-reads with the chosen period', async () => {
    await seedMe()
    const { urls } = mockMetrics()
    const w = mountMetrics()
    await flushPromises()
    await w.get('[data-testid="period-7d"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="period-7d"]').attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="period-30d"]').attributes('aria-pressed')).toBe('false')
    expect(urls.some((u) => u.includes('period=7d'))).toBe(true)
  })

  it('the project scope: selected, else the first with its note, else nothing at all', async () => {
    await seedMe(2)
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()
    // nothing selected, two projects: the note names the first
    expect(w.get('[data-testid="metrics-note-project"]').text()).toBe(
      'Metrics are per project. Showing Billing; pick another in the project switcher.',
    )
    w.unmount()

    await seedMe(1)
    mockMetrics()
    const one = mountMetrics()
    await flushPromises()
    expect(one.find('[data-testid="metrics-note-project"]').exists()).toBe(false)
    one.unmount()

    await seedMe(0)
    const reads = mockMetrics()
    const none = mountMetrics()
    await flushPromises()
    expect(none.get('[data-testid="metrics-empty"]').text()).toBe('No project to measure.')
    expect(reads.urls).toHaveLength(0)
    none.unmount()
  })

  it('quality links out to compare and interfaces', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()
    expect(w.get('[data-testid="quality-compare"]').attributes('href')).toBe('/compare')
    expect(w.get('[data-testid="quality-interfaces"]').attributes('href')).toBe('/interfaces')
    expect(w.get('[data-testid="quality-compare"]').text()).toContain('Compare arms × graphs →')
  })

  it('chain vs swarm reads both modes with their empty states', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()
    const card = w.get('[data-testid="chain-vs-swarm-card"]')
    for (const cell of ['Mode', 'Cases', 'Quality', 'Cost / case', 'Time', 'Rework']) {
      expect(card.text()).toContain(cell)
    }
    const chain = w.get('[data-testid="mode-chain"]')
    expect(chain.text()).toContain('Chain')
    expect(chain.text()).toContain('12')
    expect(chain.text()).toContain('81%')
    expect(chain.text()).toContain('$10.02')
    expect(chain.text()).toContain('not recorded')
    expect(chain.text()).toContain('1.50')
    const swarm = w.get('[data-testid="mode-swarm"]')
    expect(swarm.text()).toContain('Swarm')
    expect(swarm.text()).toContain('not measured')
    expect(swarm.text()).toContain('unpriced')
  })

  it('the lab summary links the lab and reads the three tiles', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()
    const card = w.get('[data-testid="lab-summary-card"]')
    expect(card.text()).toContain('Open the Lab →')
    expect(card.get('[data-testid="lab-hidden_score"]').text()).toContain('Hidden score')
    expect(card.get('[data-testid="lab-hidden_score"]').text()).toContain('0.82')
    expect(card.get('[data-testid="lab-gap"]').text()).toContain('Validation − hidden gap')
    expect(card.get('[data-testid="lab-gap"]').text()).toContain('not measured')
    expect(card.get('[data-testid="lab-gate_refusals"]').text()).toContain('Gate refusals')
    expect(card.get('[data-testid="lab-gate_refusals"]').text()).toContain('not measured')
  })

  it('the proposals banner counts the open ones and links the inbox', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()
    const banner = w.get('[data-testid="proposals-banner"]')
    expect(banner.text()).toContain('3 improvement proposals are open')
    expect(banner.attributes('href')).toBe('/inbox')
    expect(banner.text()).toContain('Review in Inbox →')

    server.use(
      http.get('*/api/v1/proposals', () =>
        HttpResponse.json({
          items: [
            { id: 'prp_1', state: 'not_measured' },
            { id: 'prp_9', state: 'applied' },
          ],
          next_cursor: null,
        }),
      ),
    )
    const w2 = mountMetrics()
    await flushPromises()
    expect(w2.get('[data-testid="proposals-banner"]').text()).toContain(
      '1 improvement proposal is open',
    )
    w2.unmount()

    server.use(
      http.get('*/api/v1/proposals', () =>
        HttpResponse.json({
          items: PROPOSALS.items,
          next_cursor: 'c2',
        }),
      ),
    )
    const w3 = mountMetrics()
    await flushPromises()
    expect(w3.get('[data-testid="proposals-banner"]').text()).toContain(
      '3+ improvement proposals are open',
    )
    w3.unmount()

    server.use(
      http.get('*/api/v1/proposals', () => HttpResponse.json({ items: [], next_cursor: null })),
    )
    const w4 = mountMetrics()
    await flushPromises()
    expect(w4.find('[data-testid="proposals-banner"]').exists()).toBe(false)
    w4.unmount()

    server.use(
      http.get('*/api/v1/proposals', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const w5 = mountMetrics()
    await flushPromises()
    expect(w5.find('[data-testid="proposals-banner"]').exists()).toBe(false)
  })

  it('the KPI grid reads values, deltas with tones, defs and the spark', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()

    expect(kpi(w, 'finished_without_person').get('[data-testid="kpi-value"]').text()).toBe('37')
    expect(kpi(w, 'cost_per_merged_pr').get('[data-testid="kpi-value"]').text()).toBe('$12.02')
    expect(kpi(w, 'merged_prs_per_week').get('[data-testid="kpi-value"]').text()).toBe(
      'not measured',
    )
    expect(kpi(w, 'median_wait_on_you').get('[data-testid="kpi-value"]').text()).toBe(
      'not measured',
    )

    const delta = (key: string) =>
      kpi(w, key).get('[data-testid="kpi-delta"]').attributes('data-tone')
    expect(kpi(w, 'finished_without_person').get('[data-testid="kpi-delta"]').text()).toBe(
      '+4 vs the previous 30d',
    )
    expect(delta('finished_without_person')).toBe('good')
    expect(kpi(w, 'cost_per_merged_pr').get('[data-testid="kpi-delta"]').text()).toBe(
      '−$0.31 vs the previous 30d',
    )
    expect(delta('cost_per_merged_pr')).toBe('good')
    expect(kpi(w, 'merged_prs_per_week').get('[data-testid="kpi-delta"]').text()).toBe(
      'no change data',
    )
    expect(delta('merged_prs_per_week')).toBe('flat')
    expect(delta('median_wait_on_you')).toBe('good')

    const defs = [
      'finished_without_person',
      'cost_per_merged_pr',
      'merged_prs_per_week',
      'median_wait_on_you',
    ].map((key) => kpi(w, key).get('[data-testid="kpi-def"]').text().trim())
    for (const def of defs) expect(def.length).toBeGreaterThan(0)
    expect(new Set(defs).size).toBe(4)

    // three points draw; an empty sparkline draws nothing
    expect(kpi(w, 'finished_without_person').find('[data-testid="kpi-spark"]').exists()).toBe(true)
    expect(
      kpi(w, 'finished_without_person')
        .get('[data-testid="kpi-spark"] polyline')
        .attributes('points'),
    ).not.toBe('')
    expect(kpi(w, 'merged_prs_per_week').find('[data-testid="kpi-spark"]').exists()).toBe(false)
  })

  it('closed runs: weekly columns with segments, the dim weeks, and the hidden table', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()

    const card = w.get('[data-testid="closed-runs-card"]')
    expect(card.text()).toContain('Closed runs per week')
    expect(card.find('table').exists()).toBe(true) // the visually hidden data table

    const dim = card.get('[data-testid="week-2026-11-17"]')
    expect(dim.classes()).toContain('is-dim')
    const bright = card.get('[data-testid="week-2026-12-08"]')
    expect(bright.classes()).not.toContain('is-dim')
    expect(bright.text()).toContain('5') // the week's total

    const segs = bright.findAll('[data-testid^="seg-2026-12-08-"]')
    expect(segs.map((s) => s.attributes('data-testid'))).toEqual([
      'seg-2026-12-08-completed',
      'seg-2026-12-08-rejected',
    ]) // zero counts are left out; the order is completed, escalated, failed, rejected

    // the empty state: no weeks at all
    w.unmount()
    mockMetrics({ closedRuns: { project: PROJECT, weeks: [] } })
    const empty = mountMetrics()
    await flushPromises()
    expect(empty.get('[data-testid="closed-runs-empty"]').text()).toBe(
      'No closed runs in these weeks.',
    )
    empty.unmount()
  })

  it('run time: stage rows with shares, the callout, and the empty state', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()

    const card = w.get('[data-testid="run-time-card"]')
    expect(card.text()).toContain('Where run time goes')
    const code = card.get('[data-testid="time-code"]')
    expect(code.text()).toContain('31%')
    expect(code.text()).toContain('4h 20m')
    expect(card.get('[data-testid="time-other"]').exists()).toBe(true)
    expect(card.text()).toContain('Waiting on you and queued time are not recorded per stage.')
    expect(card.get('[data-testid="run-time-callout"]').text()).toBe(
      'Longest wait on you: Tech lead, median 2h 0m (7 decisions). Across 18 decisions the median is 1h 30m, p90 2h 30m.',
    )
    w.unmount()

    mockMetrics({
      decisions: { ...DECISIONS, decisions: 0, median_s: null, p90_s: null, by_role: {} },
    })
    const waiting = mountMetrics()
    await flushPromises()
    expect(waiting.get('[data-testid="run-time-callout"]').text()).toBe(
      'No decision was waited on in this period.',
    )
    waiting.unmount()

    mockMetrics({ runTime: { ...RUNTIME, runs: 0, stages: [] } })
    const empty = mountMetrics()
    await flushPromises()
    expect(empty.get('[data-testid="run-time-empty"]').text()).toBe(
      'No completed runs in this period.',
    )
    empty.unmount()
  })

  it('return on spend is a model with two inputs and its rows', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()

    const card = w.get('[data-testid="return-on-spend-card"]')
    expect(card.text()).toContain('a model, not a measurement')
    expect(card.get('[data-testid="ros-hours"]').text()).toBe('4 h')
    expect(card.get('[data-testid="ros-rate"]').text()).toBe('$90')

    // the steppers step and clamp: hours 1..16 by 1, rate 40..250 by 10
    for (let i = 0; i < 20; i++) await card.get('[data-testid="ros-rate-inc"]').trigger('click')
    await flushPromises()
    expect(card.get('[data-testid="ros-rate"]').text()).toBe('$250')
    for (let i = 0; i < 20; i++) await card.get('[data-testid="ros-hours-dec"]').trigger('click')
    await flushPromises()
    expect(card.get('[data-testid="ros-hours"]').text()).toBe('1 h')

    const result = card.get('[data-testid="ros-result"]').text()
    expect(result).toMatch(/^\$\d/)

    expect(card.get('[data-testid="ros-row-value"]').text()).toContain('one merged PR by hand')
    expect(card.get('[data-testid="ros-row-cost"]').text()).toContain('$12.02')
    expect(card.get('[data-testid="ros-row-merged"]').text()).toContain('21')
    expect(card.get('[data-testid="ros-row-total"]').text()).toMatch(/5[,.]?250/) // 21 merged x 1 h x $250, the steppers where they are
    expect(card.get('[data-testid="ros-row-unpriced"]').text()).toContain('2')

    // an unmeasured cost leaves the result not measured
    w.unmount()
    mockMetrics({
      kpis: {
        ...KPIS,
        cost_per_merged_pr: { value: null, unit: 'usd', sparkline: [], delta: null },
      },
    })
    const empty = mountMetrics()
    await flushPromises()
    expect(empty.get('[data-testid="ros-result"]').text()).toBe('not measured')
    empty.unmount()
  })

  it('by source reads the sources with their per-PR figures', async () => {
    await seedMe()
    mockMetrics()
    const w = mountMetrics()
    await flushPromises()

    const card = w.get('[data-testid="by-source-card"]')
    for (const head of ['Source', 'Items', 'Merged', 'Unattended', '$ / PR']) {
      expect(card.text()).toContain(head)
    }
    const consoleRow = card.get('[data-testid="source-console"]')
    expect(consoleRow.text()).toContain('20')
    expect(consoleRow.text()).toContain('15')
    expect(consoleRow.text()).toContain('75%')
    expect(consoleRow.text()).toContain('$10.12')
    const github = card.get('[data-testid="source-github"]')
    expect(github.text()).toContain('unpriced')
    expect(github.text()).toContain('not recorded') // Unattended
    expect(card.get('[data-testid="source-chat"]').text()).toContain('not measured')
    w.unmount()

    mockMetrics({ bySource: { project: PROJECT, sources: [] } })
    const empty = mountMetrics()
    await flushPromises()
    expect(empty.get('[data-testid="by-source-empty"]').text()).toBe('No runs in this period.')
    empty.unmount()
  })

  it('every block fails on its own, with no empty line beside the error', async () => {
    await seedMe()
    mockMetrics({
      kpis: 'fail',
      chainVsSwarm: 'fail',
      labHealth: 'fail',
      closedRuns: 'fail',
      runTime: 'fail',
      bySource: 'fail',
    })
    const w = mountMetrics()
    await flushPromises()
    for (const id of [
      'kpi-error',
      'chain-vs-swarm-error',
      'lab-summary-error',
      'closed-runs-error',
      'run-time-error',
      'by-source-error',
    ]) {
      const el = w.get(`[data-testid="${id}"]`)
      expect(el.text()).toContain('could not be loaded.')
    }
    expect(w.find('[data-testid="closed-runs-empty"]').exists()).toBe(false)
    expect(w.find('[data-testid="by-source-empty"]').exists()).toBe(false)
  })

  it('a late answer for an earlier period never replaces a newer one', async () => {
    await seedMe()
    server.use(
      http.get('*/api/v1/metrics/kpis', async ({ request }) => {
        const period = new URL(request.url).searchParams.get('period')
        if (period === '30d') {
          await new Promise((r) => setTimeout(r, 60))
          return HttpResponse.json({
            ...KPIS,
            finished_without_person: { ...KPIS.finished_without_person, value: 111 },
          })
        }
        return HttpResponse.json({
          ...KPIS,
          finished_without_person: { ...KPIS.finished_without_person, value: 77 },
        })
      }),
    )
    const w = mountMetrics()
    // the 30d read fires on mount and is slow; the 7d click answers first
    await w.get('[data-testid="period-7d"]').trigger('click')
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(kpi(w, 'finished_without_person').get('[data-testid="kpi-value"]').text()).toBe('77')
    expect(w.get('[data-testid="metrics-lede"]').text()).toContain('last 7 days')
  })
})
