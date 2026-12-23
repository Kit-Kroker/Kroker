import { describe, it, expect, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter, RouterView, type Router } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import GraphsView from './GraphsView.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T1901 RED: the graphs screen (v14 §5.4; FR-FAC-021, FR-FAC-006, FR-FAC-010,
// FR-X-018). Cards of shipped graphs, the New graph card and modal, the
// definition history as one newest-first grid with Make live, and the
// PipelineConfig aside.

type Pipeline = components['schemas']['Pipeline']
type PipelineVersion = components['schemas']['PipelineVersion']

const server = useMswServer()

beforeEach(() => {
  setActivePinia(createPinia())
})

const SHA_A = '9f21c4d8b7a64e2f8d05a1c3e7b94f6a2d8c0e1b4a7f3d6e9c2b5a8f1d4e7c0b'
const SHA_B = '3e7b94f6a2d8c0e1b4a7f3d6e9c2b5a8f1d4e7c0b9f21c4d8b7a64e2f8d05a1c3'
const SHA_C = '7b2d5e8f1a4c7b0e3d6f9a2c5e8b1d4f7a0c3e6b9d2f5a8c1e4b7d0f3a6c9e2b'

const LISTING: Pipeline[] = [
  {
    id: 'def_standard',
    name: 'standard',
    scope: 'instance',
    live: { version: 'ver_a', moved_at: '2026-01-15T09:00:00Z' },
    stages: [],
  },
  {
    id: 'def_code_only',
    name: 'code-only',
    scope: 'instance',
    live: null,
    stages: [],
  },
] as Pipeline[]

const version = (overrides: Partial<PipelineVersion> & { id: string }): PipelineVersion =>
  ({
    content_sha: SHA_A,
    created_at: '2026-01-12T10:00:00Z',
    saved_by: 'Dana',
    pipeline: LISTING[0],
    live: false,
    ...overrides,
  }) as PipelineVersion

const VERSIONS: Record<string, PipelineVersion[]> = {
  def_standard: [
    version({
      id: 'ver_a',
      content_sha: SHA_B,
      created_at: '2026-01-15T09:00:00Z',
      saved_by: 'Tess',
      usage: { runs: 128, completed_percent: 92.5 },
    }),
    version({
      id: 'ver_b',
      content_sha: SHA_A,
      created_at: '2026-01-12T10:00:00Z',
      saved_by: 'Dana',
    }),
  ],
  def_code_only: [
    version({
      id: 'ver_c',
      content_sha: SHA_C,
      created_at: '2026-01-10T08:00:00Z',
      saved_by: 'Tess',
      pipeline: LISTING[1],
    }),
  ],
}

function seed(kind: 'person' | 'agent') {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: {
      kind: kind === 'agent' ? 'agent_session' : 'person',
      id: kind === 'agent' ? 'ses_x' : 'dana',
    },
    projects: [],
    preferences: {},
  }
}

async function makeRouter(): Promise<Router> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/', component: { template: '<div />' } },
      { path: '/graphs', component: GraphsView },
      { path: '/graphs/:sha', component: { template: '<div data-testid="design-route" />' } },
      { path: '/factory', component: { template: '<div />' } },
    ],
  })
  await router.push('/graphs')
  await router.isReady()
  return router
}

async function mountGraphs(router?: Router) {
  const r = router ?? (await makeRouter())
  const Host = { components: { RouterView }, template: '<RouterView />' }
  const w = mount(Host, { global: { plugins: [r] } })
  await flushPromises()
  return { w, router: r }
}

/** The listing and per-pipeline versions the screen reads, with read counters. */
function installHistory(
  overrides: {
    versions?: Record<string, PipelineVersion[]>
    failVersions?: boolean
    getPipeline?: (id: string) => Response
  } = {},
) {
  const reads = { versions: 0 }
  const versions = overrides.versions ?? VERSIONS
  server.use(
    http.get('*/api/v1/pipelines', () => HttpResponse.json({ items: LISTING, next_cursor: null })),
    http.get('*/api/v1/pipelines/:id/versions', ({ request }) => {
      reads.versions += 1
      if (overrides.failVersions) {
        return HttpResponse.json({ detail: 'The history refused.' }, { status: 500 })
      }
      const url = new URL(request.url).pathname
      const id = url.split('/')[4]
      const items = versions[id] ?? []
      return HttpResponse.json({ items, next_cursor: null })
    }),
    ...(overrides.getPipeline
      ? [
          http.get('*/api/v1/pipelines/:id', ({ request }) =>
            overrides.getPipeline!(new URL(request.url).pathname.split('/')[4]),
          ),
        ]
      : []),
  )
  return { reads }
}

describe('GraphsView', () => {
  it('renders the cards, the config aside and the version history, newest first', async () => {
    seed('person')
    installHistory()
    const { w, router } = await mountGraphs()

    expect(w.find('[data-testid="graphs-view"]').exists()).toBe(true)
    expect(w.find('[data-testid="catalog-name"]').text()).toBe('standard')

    const checks = w.findAll('[data-testid="config-check"]')
    expect(checks).toHaveLength(1)
    expect(checks[0].attributes('data-state')).toBe('pass')
    expect(checks[0].text()).toContain('✓')
    expect(checks[0].text()).toContain('reachability')
    expect(checks[0].text()).toContain('pass')

    const rows = w.findAll('[data-testid="config-row"]')
    expect(rows.some((r) => r.text().includes('steps_covered') && r.text().includes('24'))).toBe(
      true,
    )
    expect(
      rows.some((r) => r.text().includes('steps_simulated') && r.text().includes('not measured')),
    ).toBe(true)

    const history = w.get('[data-testid="definition-history"]')
    const historyRows = history.findAll('[data-testid="history-row"]')
    expect(historyRows.map((r) => r.attributes('data-key'))).toEqual([
      'def_standard:ver_a',
      'def_standard:ver_b',
      'def_code_only:ver_c',
    ])
    expect(historyRows[0].attributes('data-live')).toBe('true')
    expect(historyRows[1].attributes('data-live')).toBe('false')
    expect(historyRows[0].find('[data-testid="history-sha"]').text()).toBe(
      `${SHA_B.slice(0, 4)}…${SHA_B.slice(-4)}`,
    )
    expect(historyRows[0].find('[data-testid="history-graph"]').text()).toBe('standard')
    expect(historyRows[2].find('[data-testid="history-graph"]').text()).toBe('code-only')
    expect(historyRows[0].find('[data-testid="history-what"]').text()).toContain('not recorded')
    expect(historyRows[0].find('[data-testid="history-what"]').text()).toContain('2026-01-15')
    expect(historyRows[0].find('[data-testid="history-by"]').text()).toBe('Tess')
    expect(historyRows[0].find('[data-testid="history-runs"]').text()).toBe('128')
    expect(historyRows[2].find('[data-testid="history-runs"]').text()).toBe('—')
    expect(historyRows[0].find('[data-testid="history-completed"]').text()).toContain('92.5%')
    expect(historyRows[2].find('[data-testid="history-completed"]').text()).toBe('—')
    expect(historyRows[0].find('[data-testid="history-live"]').text()).toBe('● live')
    expect(historyRows[1].find('[data-testid="history-make-live"]').text()).toBe('Make live')

    // the cards still open the design view
    await w.find('[data-testid="catalog-action"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toContain('/graphs/sha256:')
  })

  it('the head names the screen and the line pins the content address', async () => {
    seed('person')
    installHistory()
    const { w } = await mountGraphs()
    expect(w.get('h1').text()).toBe('Graphs')
    expect(w.find('[data-testid="graphs-view"]').text()).toContain(
      'Shipped graphs. Each saved version is stored by content_sha; layout is excluded.',
    )
  })

  it('the new-graph card opens the modal; create routes to the factory’s pipeline', async () => {
    seed('person')
    installHistory()
    const { w, router } = await mountGraphs()

    const card = w.get('[data-testid="new-graph-card"]')
    expect(card.text()).toContain('New graph')
    expect(card.text()).toContain('Start blank or copy an existing graph')
    await card.trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="new-graph-modal"]').exists()).toBe(true)

    await w.get('[data-testid="new-graph-name"]').setValue('hotfix')
    await w.get('[data-testid="new-graph-create"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/factory')
    expect(router.currentRoute.value.query).toMatchObject({
      tab: 'pipeline',
      pipeline: 'def_release_guard',
    })
    expect(w.find('[data-testid="new-graph-modal"]').exists()).toBe(false)
  })

  it('make live pins the version with the read’s ETag, toasts, and re-reads', async () => {
    seed('person')
    let ifMatch: string | null = null
    const { reads } = installHistory({
      getPipeline: () => new HttpResponse(null, { status: 200, headers: { ETag: '"v7"' } }),
    })
    server.use(
      http.put('*/api/v1/pipelines/:id/live', async ({ request }) => {
        ifMatch = request.headers.get('If-Match')
        return HttpResponse.json({ ok: true })
      }),
    )
    const ui = useUiStore()
    const { w } = await mountGraphs()

    await w.get('[data-testid="history-make-live"]').trigger('click')
    await flushPromises()

    expect(ifMatch).toBe('"v7"')
    expect(ui.toasts.at(-1)?.msg).toBe(
      'New runs now pin 9f21…7c0b · runs in flight keep the version they started on',
    )
    // the history re-read: two reads on mount, two after
    expect(reads.versions).toBe(4)
  })

  it('the If-Match falls back to the draft etag, then to the quoted zero', async () => {
    seed('person')
    const ifMatches: Array<string | null> = []
    installHistory({
      getPipeline: (id) =>
        id === 'def_code_only'
          ? HttpResponse.json({ draft: { etag: '"d1"' } })
          : new HttpResponse(null, { status: 200 }),
    })
    server.use(
      http.put('*/api/v1/pipelines/:id/live', async ({ request }) => {
        ifMatches.push(request.headers.get('If-Match'))
        return HttpResponse.json({ ok: true })
      }),
    )
    const { w } = await mountGraphs()
    const makeLive = w.findAll('[data-testid="history-make-live"]')
    await makeLive[makeLive.length - 1].trigger('click') // def_code_only's row: draft etag
    await flushPromises()
    await w.findAll('[data-testid="history-make-live"]')[0].trigger('click') // ver_b: no etag anywhere
    await flushPromises()
    expect(ifMatches).toEqual(['"d1"', '"0"'])
  })

  it('a 412 reloads the history with its toast', async () => {
    seed('person')
    const { reads } = installHistory({
      getPipeline: () => new HttpResponse(null, { status: 200, headers: { ETag: '"v7"' } }),
    })
    server.use(
      http.put('*/api/v1/pipelines/:id/live', () =>
        HttpResponse.json({ detail: 'The definition changed elsewhere.' }, { status: 412 }),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountGraphs()
    await w.get('[data-testid="history-make-live"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('The pipeline changed elsewhere — reloaded')
    expect(reads.versions).toBe(4) // re-read
  })

  it('another refusal toasts the problem detail', async () => {
    seed('person')
    installHistory({
      getPipeline: () => new HttpResponse(null, { status: 200, headers: { ETag: '"v7"' } }),
    })
    server.use(
      http.put('*/api/v1/pipelines/:id/live', () =>
        HttpResponse.json(
          { detail: 'Only people in a mapped role may pin versions.' },
          { status: 403 },
        ),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountGraphs()
    await w.get('[data-testid="history-make-live"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Only people in a mapped role may pin versions.')
  })

  it('an empty history says so; a failed read says so with the cards intact', async () => {
    seed('person')
    installHistory({ versions: { def_standard: [], def_code_only: [] } })
    const { w } = await mountGraphs()
    expect(w.get('[data-testid="history-empty"]').text()).toBe('No published versions yet.')
    w.unmount()

    installHistory({ failVersions: true })
    const { w: failed } = await mountGraphs()
    expect(failed.get('[data-testid="history-error"]').text()).toBe(
      'The history could not be loaded.',
    )
    // the cards and the config still show
    expect(failed.find('[data-testid="catalog-name"]').exists()).toBe(true)
    expect(failed.find('[data-testid="config-panel"]').exists()).toBe(true)
  })

  it('an agent principal sees live but cannot make live (rule 15)', async () => {
    seed('agent')
    installHistory()
    const { w } = await mountGraphs()
    expect(w.findAll('[data-testid="history-make-live"]')).toHaveLength(0)
    expect(w.get('[data-testid="history-live"]').text()).toBe('● live')
    expect(w.findAll('[data-testid="history-row"]')).toHaveLength(3)
  })
})
