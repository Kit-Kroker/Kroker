import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import LabView from './LabView.vue'
import type { components } from '../../api/generated/data-plane/schema'

// T2106 RED: the experiments registry (v14 §17.1; FR-LAB-010). The filter
// chips with their counts, the eleven-column table over short ids, the
// keyboard-operable selected row, and the gap footnote.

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

const PROP = exp({
  id: 'exp_prop',
  change: 'x-201 - propose a faster summariser',
  island: 'research',
  status: 'proposed',
  parent: 'exp_x118',
})

const ROWS = [X121, X118, X999, PROP]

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

async function seedPerson() {
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = 'prj_billing'
  return auth
}

function mockReads(opts: { detail?: object; detailFail?: 'error' | 'network' } = {}) {
  server.use(
    http.get('*/data/v1/lab/experiments', () =>
      HttpResponse.json({ items: ROWS, page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/experiments/:id', ({ request }) => {
      const id = new URL(request.url).pathname.split('/lab/experiments/')[1]?.split('/')[0]
      if (opts.detailFail === 'network') return HttpResponse.error()
      if (opts.detailFail === 'error') {
        return HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 })
      }
      const row = ROWS.find((r) => r.id === id) ?? X121
      return HttpResponse.json({
        ...row,
        hypothesis_ref: id === 'exp_x999' ? '' : `hypotheses/${row.change.split(' - ')[0]}.md`,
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
        eligible_as_parent: row.flag_count === 0,
        transitions: [
          {
            seq: 1,
            from_state: 'proposed',
            to_state: row.status,
            writer: row.author,
            at: '2026-01-14T09:00:00Z',
          },
        ],
      })
    }),
    http.get('*/data/v1/lab/finalists', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/api/v1/people', () =>
      HttpResponse.json({
        items: [
          {
            id: 'usr_tess',
            email: 'tess@kroker.io',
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

async function mountLab(path = '/lab') {
  const router = makeRouter()
  void router.push(path)
  await router.isReady()
  const w = mount(LabView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('LabExperimentsTab (T2106)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the filter chips read All plus the present statuses with their counts', async () => {
    await seedPerson()
    mockReads()
    const { w } = await mountLab()
    const all = w.get('[data-testid="lab-filter-all"]')
    expect(all.text()).toContain('All')
    expect(all.get('[data-testid="lab-filter-count"]').text()).toBe('4')
    expect(all.attributes('aria-pressed')).toBe('true')
    const scored = w.get('[data-testid="lab-filter-scored"]')
    expect(scored.text()).toContain('scored')
    expect(scored.get('[data-testid="lab-filter-count"]').text()).toBe('1')
    expect(scored.attributes('aria-pressed')).toBe('false')
    expect(w.find('[data-testid="lab-filter-ranked"]').exists()).toBe(false)
    expect(w.find('[data-testid="lab-filter-built"]').exists()).toBe(false)

    await scored.trigger('click')
    await flushPromises()
    expect(scored.attributes('aria-pressed')).toBe('true')
    expect(all.attributes('aria-pressed')).toBe('false')
    expect(w.find('[data-testid="lab-exp-row-exp_x121"]').exists()).toBe(false)
    expect(w.get('[data-testid="lab-exp-row-exp_x999"]').exists()).toBe(true)
    // the selection stays on x-121 while its row is filtered out
    expect(w.get('[data-testid="lab-exp-row-exp_x999"]').attributes('aria-current')).toBeUndefined()
    expect(w.get('[data-testid="lab-detail-meta"]').text()).toContain('x-121')
  })

  it('the table keeps its eleven headers exactly', async () => {
    await seedPerson()
    mockReads()
    const { w } = await mountLab()
    const table = w.get('[data-testid="lab-experiments-table"]')
    expect(table.attributes('role')).toBe('table')
    const heads = table.findAll('th').map((h) => h.text())
    expect(heads).toEqual([
      'Exp.',
      'Change',
      'Island',
      'Parent',
      'Status',
      'Valid.',
      'Hidden',
      'Gap',
      'Cost/case',
      'Time',
      'Flags',
    ])
  })

  it('rows are keyboard operable, the first is selected, and the columns read their words', async () => {
    await seedPerson()
    mockReads()
    const { w } = await mountLab()
    const first = w.get('[data-testid="lab-exp-row-exp_x121"]')
    expect(first.attributes('aria-current')).toBe('true')
    expect(first.find('button').exists()).toBe(true)
    expect(first.text()).toContain('x-121')
    expect(first.text()).toContain('retrieve the gate checklist')
    expect(first.text()).toContain('review')
    expect(first.text()).toContain('x-118')
    expect(first.text()).toContain('● finalist')
    expect(first.get('[data-testid="lab-hidden-exp_x121"]').text()).toBe('0.58')
    expect(first.get('[data-testid="lab-gap-exp_x121"]').text()).toBe('0.12')
    expect(first.get('[data-testid="lab-gap-exp_x121"]').classes()).toContain('is-high-gap')
    expect(first.text()).toContain('$0.42')
    expect(first.text()).toContain('840 ms')
    expect(first.text()).toContain('⚑ 1')

    const root = w.get('[data-testid="lab-exp-row-exp_x118"]')
    expect(root.text()).toContain('root')
    expect(root.get('[data-testid="lab-hidden-exp_x118"]').text()).toBe('0.55')
    expect(root.text()).toContain('$0.21')
    expect(root.text()).toContain('1.8 s')
    expect(root.text()).not.toContain('⚑')

    const proposed = w.get('[data-testid="lab-exp-row-exp_prop"]')
    expect(proposed.get('[data-testid="lab-hidden-exp_prop"]').text()).toBe('—')
    expect(proposed.get('[data-testid="lab-gap-exp_prop"]').text()).toBe('—')

    const keyboard = first.find('button')
    await keyboard.trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-exp-detail"]').exists()).toBe(true)
  })

  it('the gap footnote reads its sentence', async () => {
    await seedPerson()
    mockReads()
    const { w } = await mountLab()
    expect(w.get('[data-testid="lab-gap-note"]').text()).toBe(
      'Gap = validation − hidden. A large gap means the change fits the open cases, not the work; such an experiment is flagged and cannot become a parent.',
    )
  })

  it('a failed or empty registry read carries its line', async () => {
    await seedPerson()
    server.use(
      http.get('*/data/v1/lab/experiments', () =>
        HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 }),
      ),
    )
    const { w } = await mountLab()
    expect(w.get('[data-testid="lab-experiments-error"]').text()).toBe('Could not load experiments')

    server.use(
      http.get('*/data/v1/lab/experiments', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
    )
    const { w: empty } = await mountLab()
    expect(empty.get('[data-testid="lab-experiments-empty"]').text()).toBe('No experiments yet.')
  })
})
