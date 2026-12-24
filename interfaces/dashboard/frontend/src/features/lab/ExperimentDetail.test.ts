import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import LabView from './LabView.vue'
import type { components } from '../../api/generated/data-plane/schema'

// T2106 RED: the experiment detail aside (v14 §17.1; FR-LAB-001, 002, 010).
// The head, the hypothesis link, the not-yet-served diff and gates, the
// metric cells, the flags box, the lineage, the lifecycle with writer names,
// the approve and publish controls, the agent view and the late answer.

const server = useMswServer()

type ExperimentSummary = components['schemas']['ExperimentSummary']

const exp = (
  over: Partial<ExperimentSummary> & { id: string; change: string },
): ExperimentSummary =>
  ({
    island: 'build',
    author: 'usr_tess',
    status: 'scored',
    hidden: null,
    gap: null,
    flag_count: 0,
    ...over,
  }) as ExperimentSummary

const X121 = exp({
  id: 'exp_x121',
  change: 'x-121 - retrieve the gate checklist',
  island: 'review',
  status: 'finalist',
  validation: 0.7,
  hidden: 0.58,
  gap: 0.12,
  cost: 0.42,
  latency_ms: 840,
  code_size: 31,
  parent: 'exp_x118',
  author: 'ses_builder',
  flag_count: 1,
})

const X118 = exp({
  id: 'exp_x118',
  change: 'x-118 - cut the prompt to two sentences',
  island: 'build',
  status: 'finalist',
  validation: 0.62,
  hidden: 0.55,
  gap: 0.07,
  cost: 0.21,
  latency_ms: 1800,
  code_size: 42,
  author: 'usr_tess',
})

const X999 = exp({
  id: 'exp_x999',
  change: 'x-999 - tighten the replay loop',
  island: 'build',
  status: 'scored',
  validation: 0.92,
  hidden: 0.78,
  gap: 0.14,
  cost: 0.35,
  latency_ms: 920,
  code_size: 28,
  parent: 'exp_x118',
  author: 'kroker',
})

const ROWS = [X121, X118, X999]

const X121_TRANSITIONS = [
  {
    seq: 1,
    from_state: 'proposed',
    to_state: 'ranked',
    writer: 'ses_builder',
    at: '2026-01-12T09:00:00Z',
  },
  {
    seq: 2,
    from_state: 'ranked',
    to_state: 'built',
    writer: 'sys_tournament',
    at: '2026-01-13T09:00:00Z',
  },
  {
    seq: 3,
    from_state: 'built',
    to_state: 'gated',
    writer: 'sys_gates',
    at: '2026-01-13T11:00:00Z',
  },
  {
    seq: 4,
    from_state: 'gated',
    to_state: 'evaluated',
    writer: 'sys_evaluator',
    at: '2026-01-14T09:00:00Z',
  },
  {
    seq: 5,
    from_state: 'evaluated',
    to_state: 'flagged',
    writer: 'sys_auditor',
    at: '2026-01-14T10:00:00Z',
  },
  {
    seq: 6,
    from_state: 'flagged',
    to_state: 'finalist',
    writer: 'sys_lab',
    at: '2026-01-15T09:00:00Z',
  },
]

function makeRouter() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lab', component: LabView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/brain', component: { template: '<div />' } },
    ],
  })
  void router.push('/lab')
  return router
}

async function signIn(kind: 'person' | 'agent_session' = 'person') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal:
          kind === 'agent_session'
            ? { id: 'ses_agent', kind: 'agent_session', display_name: 'agent' }
            : { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          {
            project: { id: 'prj_billing', name: 'Billing' },
            description: 'Billing',
            role: 'tech_lead',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = 'prj_billing'
  return auth
}

function mockReads(
  opts: {
    detailFail?: 'error' | 'network'
    slowFirst?: boolean
    detailFor?: (id: string) => object
  } = {},
) {
  server.use(
    http.get('*/data/v1/lab/experiments', () =>
      HttpResponse.json({ items: ROWS, page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/experiments/:id', ({ request }) => {
      const id = new URL(request.url).pathname.split('/lab/experiments/')[1]?.split('/')[0] ?? ''
      if (opts.detailFail === 'network') return HttpResponse.error()
      if (opts.detailFail === 'error') {
        return HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 })
      }
      if (opts.slowFirst && id === 'exp_x121') {
        return new Promise((resolve) =>
          setTimeout(() => resolve(HttpResponse.json(detailFor(id))), 120),
        ) as never
      }
      return HttpResponse.json(opts.detailFor ? opts.detailFor(id) : detailFor(id))
    }),
    http.get('*/data/v1/lab/finalists', () =>
      HttpResponse.json({
        items: [
          {
            experiment: { id: 'exp_x118', change: X118.change, island: 'build' },
            validation: 0.62,
            approval: 'approved',
          },
          {
            experiment: { id: 'exp_x121', change: X121.change, island: 'review' },
            validation: 0.7,
          },
        ],
        page: { next_cursor: null },
      }),
    ),
    http.get('*/api/v1/people', () =>
      HttpResponse.json({
        items: [
          {
            id: 'usr_tess',
            email: 't@kroker.io',
            display_name: 'Tess',
            title: 'DRI',
            projects: [],
          },
        ],
        next_cursor: null,
      }),
    ),
  )
}

function detailFor(id: string): object {
  const row = ROWS.find((r) => r.id === id) ?? X121
  const base = {
    ...row,
    hypothesis_ref: id === 'exp_x999' ? '' : `hypotheses/${row.change.split(' - ')[0]}.md`,
    eligible_as_parent: row.flag_count === 0,
    transitions:
      id === 'exp_x121'
        ? X121_TRANSITIONS
        : [
            {
              seq: 1,
              from_state: 'proposed',
              to_state: row.status,
              writer: row.author,
              at: '2026-01-14T09:00:00Z',
            },
          ],
  }
  return {
    ...base,
    flags:
      row.flag_count > 0
        ? [
            {
              id: 'flag_1',
              source: 'heuristic',
              kind: 'flagged',
              detail: 'Gap above 0.08 on the validation set',
            },
          ]
        : [],
  }
}

async function mountLab() {
  const router = makeRouter()
  await router.isReady()
  const w = mount(LabView, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

async function selectRow(w: ReturnType<typeof mount>, id: string) {
  await w.get(`[data-testid="lab-exp-row-${id}"]`).find('button').trigger('click')
  await flushPromises()
}

describe('ExperimentDetail (T2106)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the head reads meta, title, status and the hypothesis link', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    const detail = w.get('[data-testid="lab-exp-detail"]')
    expect(detail.get('[data-testid="lab-detail-meta"]').text()).toBe(
      'x-121 · review island · by ses_builder',
    )
    expect(w.get('[data-testid="lab-detail-title"]').text()).toBe('retrieve the gate checklist')
    expect(w.get('[data-testid="lab-detail-status"]').text()).toBe('● finalist')
    const hypothesis = w.get('[data-testid="lab-detail-hypothesis"]')
    expect(hypothesis.text()).toContain('Hypothesis in Brain · hypotheses/x-121.md →')
    expect(decodeURIComponent(hypothesis.attributes('href') ?? '')).toBe(
      '/brain?doc=hypotheses/x-121.md',
    )

    await selectRow(w, 'exp_x999')
    expect(w.find('[data-testid="lab-detail-hypothesis"]').exists()).toBe(false)
    expect(w.get('[data-testid="lab-detail-meta"]').text()).toContain('kroker')
  })

  it('the diff and gates sections read their headings and the not-served lines', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    const diff = w.get('[data-testid="lab-detail-diff"]')
    expect(diff.text()).toContain('Diff vs parent x-118')
    expect(diff.text()).toContain('The diff is not served by the API yet.')
    const gates = w.get('[data-testid="lab-detail-gates"]')
    expect(gates.text()).toContain('Anti-gaming gates')
    expect(gates.text()).toContain('No task literals from the case texts')
    expect(gates.text()).toContain('No branching on the task id')
    expect(gates.text()).toContain('No reads of evaluator files')
    expect(gates.text()).toContain('Gate results are not served by the API yet.')
    expect(gates.text()).not.toContain('pass')
    expect(gates.text()).not.toContain('fail')

    await selectRow(w, 'exp_x118')
    expect(w.get('[data-testid="lab-detail-diff"]').text()).toContain('Diff vs parent root')
  })

  it('the metrics grid reads the zone label and its six cells', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    expect(w.get('[data-testid="lab-detail-zone"]').text()).toBe('System zone · only Kroker writes')
    expect(w.get('[data-testid="lab-metric-validation"]').text()).toContain('Validation')
    expect(w.get('[data-testid="lab-metric-validation"]').text()).toContain('0.70')
    expect(w.get('[data-testid="lab-metric-hidden"]').text()).toContain('0.58')
    expect(w.get('[data-testid="lab-metric-gap"]').text()).toContain('0.12')
    expect(w.get('[data-testid="lab-metric-cost"]').text()).toContain('$0.42')
    expect(w.get('[data-testid="lab-metric-latency"]').text()).toContain('840 ms')
    expect(w.get('[data-testid="lab-metric-size"]').text()).toContain('31')

    await selectRow(w, 'exp_x999')
    expect(w.get('[data-testid="lab-metric-latency"]').text()).toContain('920 ms')
  })

  it('the flags box reads only when flags stand or the row is not a parent', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    const flags = w.get('[data-testid="lab-detail-flags"]')
    expect(flags.text()).toContain('Audit flags · cannot become a parent')
    expect(flags.text()).toContain('⚑ Gap above 0.08 on the validation set')

    await selectRow(w, 'exp_x118')
    expect(w.find('[data-testid="lab-detail-flags"]').exists()).toBe(false)
  })

  it('the lineage walks the parents child first', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    const lineage = w.get('[data-testid="lab-detail-lineage"]')
    expect(lineage.text()).toContain('Lineage')
    expect(lineage.text()).toContain('x-121')
    expect(lineage.text()).toContain('retrieve the gate checklist')
    expect(lineage.text()).toContain('0.70')
    expect(lineage.text()).toContain('x-118')

    await selectRow(w, 'exp_x118')
    const rootLineage = w.get('[data-testid="lab-detail-lineage"]').text()
    expect(rootLineage).toContain('x-118')
    expect(rootLineage).not.toContain('x-121')
  })

  it('the lifecycle names the states, the writers and the day', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    const lifecycle = w.get('[data-testid="lab-detail-lifecycle"]')
    expect(lifecycle.text()).toContain('Lifecycle · written by the system')
    const rows = lifecycle.findAll('[data-testid="lab-life-row"]').map((r) => r.text())
    expect(rows).toHaveLength(6)
    expect(rows[0]).toContain('ranked')
    expect(rows[0]).toContain('ses_builder')
    expect(rows[1]).toContain('built')
    expect(rows[1]).toContain('Kroker')
    expect(rows[3]).toContain('evaluated')
    expect(rows[3]).toContain('Jan 14')

    await selectRow(w, 'exp_x118')
    expect(w.get('[data-testid="lab-detail-lifecycle"]').text()).toContain('Tess')
  })

  it('a failing people read leaves the raw writer', async () => {
    await signIn()
    mockReads()
    server.use(http.get('*/api/v1/people', () => HttpResponse.error()))
    const w = await mountLab()
    await selectRow(w, 'exp_x118')
    expect(w.get('[data-testid="lab-detail-lifecycle"]').text()).toContain('usr_tess')
  })

  it('a not-approved finalist shows the approve link; the approved one shows none', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    const link = w.get('[data-testid="lab-approve-link"]')
    expect(link.text()).toBe('Approve for the hidden set in Inbox →')
    expect(link.attributes('href')).toBe('/inbox')

    await selectRow(w, 'exp_x118')
    expect(w.find('[data-testid="lab-approve-link"]').exists()).toBe(false)
  })

  it('publish posts once with a key and toasts; refusals and rejections read their lines', async () => {
    await signIn()
    mockReads()
    const drafts: Array<{ id: string; key: string | null }> = []
    server.use(
      http.post('*/api/v1/lab/experiments/:id/draft', async ({ request }) => {
        const id = new URL(request.url).pathname.split('/lab/experiments/')[1]?.split('/')[0] ?? ''
        drafts.push({ id, key: request.headers.get('Idempotency-Key') })
        return HttpResponse.json({ draft_id: 'draft_1' }, { status: 201 })
      }),
    )
    const ui = useUiStore()
    const w = await mountLab()
    await selectRow(w, 'exp_x999')
    const button = w.get('[data-testid="lab-publish-draft-btn"]')
    await button.trigger('click')
    await button.trigger('click')
    await flushPromises()

    expect(drafts).toHaveLength(1)
    expect(drafts[0].id).toBe('exp_x999')
    expect(drafts[0].key).toBeTruthy()
    expect(ui.toasts.at(-1)?.msg).toBe('Created a Factory draft · review it in Factory')

    server.use(
      http.post('*/api/v1/lab/experiments/:id/draft', () =>
        HttpResponse.json(
          { detail: 'the hidden score no longer beats the live version', title: 'conflict' },
          { status: 409 },
        ),
      ),
    )
    const fresh = await mountLab()
    await selectRow(fresh, 'exp_x999')
    await fresh.get('[data-testid="lab-publish-draft-btn"]').trigger('click')
    await flushPromises()
    expect(fresh.get('[data-testid="lab-publish-error"]').text()).toContain(
      'the hidden score no longer beats the live version',
    )

    server.use(http.post('*/api/v1/lab/experiments/:id/draft', () => HttpResponse.error()))
    const rejected = await mountLab()
    await selectRow(rejected, 'exp_x999')
    await rejected.get('[data-testid="lab-publish-draft-btn"]').trigger('click')
    await flushPromises()
    expect(rejected.get('[data-testid="lab-publish-error"]').text()).toBe(
      'Could not create the draft',
    )
  })

  it('the agent view hides the sentinels, the controls, and reads its note', async () => {
    await signIn('agent_session')
    mockReads()
    const w = await mountLab()
    const detail = w.get('[data-testid="lab-exp-detail"]')
    expect(w.get('[data-testid="lab-hidden-exp_x121"]').text()).toBe('hidden')
    expect(w.get('[data-testid="lab-gap-exp_x121"]').text()).toBe('—')
    expect(detail.get('[data-testid="lab-metric-hidden"]').text()).toContain('hidden')
    expect(detail.get('[data-testid="lab-metric-gap"]').text()).toContain('—')
    expect(w.find('[data-testid="lab-approve-link"]').exists()).toBe(false)
    expect(w.find('[data-testid="lab-publish-draft-btn"]').exists()).toBe(false)
    expect(w.get('[data-testid="lab-detail-agent-note"]').text()).toBe(
      'Viewing as an agent session: no approve, score or publish controls exist for agents, and hidden scores are not shown.',
    )
    expect(w.find('[data-testid="lab-finalist-banner"]').exists()).toBe(false)
  })

  it('a failed detail read carries its line; a late answer for a previous row never lands', async () => {
    await signIn()
    mockReads({ detailFail: 'error' })
    const w = await mountLab()
    expect(w.get('[data-testid="lab-detail-error"]').text()).toBe('Could not load the experiment')

    mockReads({ slowFirst: true })
    const raced = await mountLab()
    await selectRow(raced, 'exp_x999')
    expect(raced.get('[data-testid="lab-detail-title"]').text()).toBe('tighten the replay loop')
    await new Promise((r) => setTimeout(r, 200))
    await flushPromises()
    expect(raced.get('[data-testid="lab-detail-title"]').text()).toBe('tighten the replay loop')
  })
})
