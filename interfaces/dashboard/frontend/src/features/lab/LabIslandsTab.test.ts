import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import LabView from './LabView.vue'

// T2107 RED: the islands tab (v14 §17.2; FR-LAB-011). The note, the five
// columns, the cards with their depth indent and from lines, the flagged
// card's not-a-parent, and the click into the registry.

const server = useMswServer()

const EXPERIMENTS = {
  items: [
    {
      id: 'exp_a',
      change: 'x-1 - root idea',
      island: 'review',
      author: 'usr_tess',
      status: 'ranked',
      validation: 0.5,
      hidden: null,
      gap: null,
      flag_count: 0,
    },
    {
      id: 'exp_b',
      change: 'x-2 - child of root',
      island: 'build',
      author: 'usr_tess',
      status: 'built',
      validation: 0.6,
      hidden: null,
      gap: null,
      flag_count: 0,
      parent: 'exp_a',
    },
    {
      id: 'exp_c',
      change: 'x-3 - grandchild',
      island: 'build',
      author: 'ses_builder',
      status: 'gated',
      hidden: null,
      gap: null,
      flag_count: 0,
      parent: 'exp_b',
    },
    {
      id: 'exp_flag',
      change: 'x-7 - flagged one',
      island: 'design',
      author: 'usr_tess',
      status: 'flagged',
      hidden: null,
      gap: null,
      flag_count: 1,
    },
  ],
  page: { next_cursor: null },
}

const ISLANDS = {
  items: [
    {
      name: 'review',
      experiments: [{ id: 'exp_a', change: 'x-1 - root idea', island: 'review' }],
    },
    { name: 'planning', experiments: [] },
    {
      name: 'build',
      experiments: [
        { id: 'exp_c', change: 'x-3 - grandchild', island: 'build' },
        { id: 'exp_b', change: 'x-2 - child of root', island: 'build' },
      ],
    },
    { name: 'research', experiments: [] },
    {
      name: 'design',
      experiments: [
        {
          id: 'exp_flag',
          change: 'x-7 - flagged one',
          island: 'design',
          lineage: 'not a parent',
        },
      ],
    },
  ],
  page: { next_cursor: null },
}

async function signIn() {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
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

function mockReads(opts: { islandsFail?: boolean } = {}) {
  server.use(
    http.get('*/data/v1/lab/experiments', () => HttpResponse.json(EXPERIMENTS)),
    http.get('*/data/v1/lab/islands', () =>
      opts.islandsFail ? HttpResponse.error() : HttpResponse.json(ISLANDS),
    ),
    http.get('*/data/v1/lab/experiments/:id', ({ request }) => {
      const id = new URL(request.url).pathname.split('/lab/experiments/')[1]?.split('/')[0]
      const row = EXPERIMENTS.items.find((r) => r.id === id) ?? EXPERIMENTS.items[0]
      return HttpResponse.json({
        ...row,
        hypothesis_ref: `hypotheses/${id}.md`,
        flags: [],
        eligible_as_parent: true,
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
    http.get('*/data/v1/lab/case-sets', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/rules', () =>
      HttpResponse.json({ version: 3, document: {}, published_at: '2026-01-10T10:00:00Z' }),
    ),
    http.get('*/data/v1/lab/health', () =>
      HttpResponse.json({ as_of: '2026-01-15T12:00:00Z', tiles: [] }),
    ),
    http.get('*/api/v1/people', () => HttpResponse.json({ items: [], next_cursor: null })),
  )
}

async function mountLab(path = '/lab') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lab', component: LabView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/brain', component: { template: '<div />' } },
    ],
  })
  void router.push(path)
  await router.isReady()
  const w = mount(LabView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('LabIslandsTab (T2107)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the note and the five labelled columns render', async () => {
    await signIn()
    mockReads()
    const { w } = await mountLab()
    await w.get('[data-testid="lab-tab-islands"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-testid="lab-islands-tab"]').text()).toContain(
      'Islands are parallel lines of approach. A parent is picked by quality and novelty; flagged experiments stay in the archive but are not parents.',
    )
    for (const [name, label] of [
      ['review', 'Review'],
      ['planning', 'Planning'],
      ['build', 'Build'],
      ['research', 'Research'],
      ['design', 'Design'],
    ]) {
      const col = w.get(`[data-testid="island-col-${name}"]`)
      expect(col.text()).toContain(label)
    }
  })

  it('the cards read short, status, validation, title, from and not-a-parent with the depth indent', async () => {
    await signIn()
    mockReads()
    const { w } = await mountLab()
    await w.get('[data-testid="lab-tab-islands"]').trigger('click')
    await flushPromises()

    const root = w.get('[data-testid="island-exp-exp_a"]')
    expect(root.text()).toContain('x-1')
    expect(root.text()).toContain('root idea')
    expect(root.text()).toContain('● ranked')
    expect(root.text()).toContain('0.50')
    expect(root.text()).toContain('root')
    expect((root.element as HTMLElement).style.marginLeft).toBe('0px')

    const child = w.get('[data-testid="island-exp-exp_b"]')
    expect(child.text()).toContain('↳ from x-1')
    expect((child.element as HTMLElement).style.marginLeft).toBe('14px')
    const grand = w.get('[data-testid="island-exp-exp_c"]')
    expect((grand.element as HTMLElement).style.marginLeft).toBe('28px')

    const flagged = w.get('[data-testid="island-exp-exp_flag"]')
    expect(flagged.text()).toContain('not a parent')
    expect((flagged.element as HTMLElement).style.marginLeft).toBe('0px')
  })

  it('clicking a card opens the experiment in the registry with its detail', async () => {
    await signIn()
    mockReads()
    const { w } = await mountLab()
    await w.get('[data-testid="lab-tab-islands"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="island-exp-exp_b"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-testid="lab-experiments-tab"]').exists()).toBe(true)
    expect(w.get('[data-testid="lab-exp-row-exp_b"]').attributes('aria-current')).toBe('true')
    expect(w.get('[data-testid="lab-detail-meta"]').exists()).toBe(true)
    expect(w.get('[data-testid="lab-detail-meta"]').text()).toContain('x-2')
  })

  it('a failed islands read reads its error and the other tabs stay', async () => {
    await signIn()
    mockReads({ islandsFail: true })
    const { w } = await mountLab()
    await w.get('[data-testid="lab-tab-islands"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-islands-error"]').text()).toBe('Could not load the islands')
    expect(w.find('[data-testid="island-exp-exp_b"]').exists()).toBe(false)
  })
})
