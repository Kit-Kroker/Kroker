import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import ArtifactsView from './ArtifactsView.vue'

// T1903 RED: the artifacts screen (v14 §6.1; FR-RD-001, FR-RD-002,
// FR-X-018; P:1343-1373). Chips by kind as pressed buttons; one row per
// artifact — glyph, title over kind · run · status, by and when not
// recorded — the first one opens by itself; the detail reads the body and
// its provenance rows, links back to the chat and the graph; the two reads
// fail independently and race safely.

const pushMock = vi.fn()
vi.mock('vue-router', () => ({
  useRouter: () => ({ push: pushMock }),
}))

const server = useMswServer()

const PROJECTS = [
  {
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--ink-primary)' },
    description: 'Billing',
    role: 'developer',
  },
  {
    project: { id: 'prj_ops_02', name: 'Ops', colour: 'var(--ink-primary)' },
    description: 'Ops',
    role: 'developer',
  },
]

function seed(selected: string | null = 'prj_billing_01', projects = [PROJECTS[0]]) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
    projects,
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  auth.selectedProjectId = selected
}

function seedThreads() {
  const shell = useShellStore()
  shell.threads = [{ id: 'thr_run7', run_id: 'run-7' }] as unknown as typeof shell.threads
}

const LIST_OK = {
  items: [
    {
      id: 'art_01h9k2m4',
      kind: 'Plan',
      run: 'run-7',
      status: 'auto-approved · SOFT 0.86',
      title: 'Implementation plan - billing exports',
    },
    {
      id: 'art_01h9k3p7',
      kind: 'Spec',
      run: 'run-7f3c',
      status: 'approved by Tess · 2026-12-09T09:40:00Z',
      title: 'Spec - swarm counters',
    },
  ],
  page: { next_cursor: null },
}

const BODY =
  '# Implementation plan - billing exports\n\n## Wave 1\n\n- T1 Write the billing export job\n- T2 Render the export history\n'

beforeEach(() => {
  setActivePinia(createPinia())
  pushMock.mockReset()
  server.use(
    http.get('*/data/v1/artifacts', () => HttpResponse.json(LIST_OK)),
    http.get('*/data/v1/artifacts/:id', ({ request }) => {
      const id = new URL(request.url).pathname.split('/').at(-1)
      const item = LIST_OK.items.find((a) => a.id === id) ?? LIST_OK.items[0]
      return HttpResponse.json({ ...item, body: BODY })
    }),
  )
})

const rowsOf = (w: ReturnType<typeof mount>) => w.findAll('[data-testid^="artifact-row-art_"]')

describe('ArtifactsView', () => {
  it('the lede names the scope: the selected project, else all projects', async () => {
    seed('prj_billing_01')
    const w = mount(ArtifactsView)
    await flushPromises()
    expect(w.get('[data-testid="artifacts-lede"]').text()).toBe(
      'What the runs in Billing produced: specs, plans, briefs, pull requests and reports. Each one links back to its chat.',
    )
    w.unmount()

    seed(null)
    const all = mount(ArtifactsView)
    await flushPromises()
    expect(all.get('[data-testid="artifacts-lede"]').text()).toContain('all projects')
    all.unmount()
  })

  it('the kind chips are pressed buttons, not a tablist', async () => {
    seed()
    const w = mount(ArtifactsView)
    await flushPromises()

    expect(w.find('[role="tablist"]').exists()).toBe(false)
    const chips = w.findAll('[data-testid^="artifact-chip-"]')
    expect(chips.map((c) => c.text())).toEqual([
      'All',
      'Spec',
      'Plan',
      'Requirements',
      'Codebase map',
      'Pull request',
      'Research brief',
      'Report',
    ])
    expect(chips[0].attributes('aria-pressed')).toBe('true')
    expect(chips[1].attributes('aria-pressed')).toBe('false')
    await chips[2].trigger('click')
    await flushPromises()
    expect(chips[2].attributes('aria-pressed')).toBe('true')
    expect(chips[0].attributes('aria-pressed')).toBe('false')
  })

  it('a row reads glyph, title over kind · run · status, and not-recorded by and when', async () => {
    seed()
    const w = mount(ArtifactsView)
    await flushPromises()

    const rows = rowsOf(w)
    expect(rows).toHaveLength(2)
    const glyph = rows[0].get('[data-testid="artifact-row-glyph"]')
    expect(glyph.attributes('aria-hidden')).toBe('true')
    expect(glyph.text()).toBe('≡') // the list is Plans
    expect(rows[0].text()).toContain('Implementation plan - billing exports')
    expect(rows[0].text()).toContain('Plan · run-7 · auto-approved · SOFT 0.86')
    expect(rows[0].get('[data-testid="artifact-row-by"]').text()).toBe('not recorded')
    expect(rows[0].get('[data-testid="artifact-row-when"]').text()).toBe('not recorded')
  })

  it('the first artifact opens by itself; a click opens another and moves the selection', async () => {
    seed()
    const w = mount(ArtifactsView)
    await flushPromises()

    // the first row is selected and its detail shows without a click
    expect(rowsOf(w)[0].attributes('aria-current')).toBe('true')
    expect(w.get('[data-testid="artifact-detail-title"]').text()).toBe(
      'Implementation plan - billing exports',
    )

    await rowsOf(w)[1].trigger('click')
    await flushPromises()
    expect(rowsOf(w)[1].attributes('aria-current')).toBe('true')
    expect(rowsOf(w)[0].attributes('aria-current')).toBe('false')
    expect(w.get('[data-testid="artifact-detail-title"]').text()).toBe('Spec - swarm counters')
  })

  it('the detail reads kind · project, the body and the provenance rows in order', async () => {
    seed('prj_billing_01')
    const w = mount(ArtifactsView)
    await flushPromises()

    expect(w.get('[data-testid="artifact-detail-kind"]').text()).toBe('Plan · Billing')
    expect(w.get('[data-testid="artifact-detail-body"]').text()).toContain(
      'T1 Write the billing export job',
    )
    const keys = w
      .findAll('[data-testid="artifact-detail-row"]')
      .map((r) => r.attributes('data-key'))
    expect(keys).toEqual(['run', 'produced by', 'decision', 'claim-check', 'size'])
    const value = (key: string) =>
      w
        .get(`[data-testid="artifact-detail-row"][data-key="${key}"]`)
        .get('[data-testid="artifact-detail-value"]')
        .text()
    expect(value('run')).toBe('run-7')
    expect(value('produced by')).toBe('not recorded')
    expect(value('decision')).toBe('auto-approved · SOFT 0.86')
    expect(value('claim-check')).toBe('not recorded')
    expect(value('size')).toBe(`${new TextEncoder().encode(BODY).length} B`)
    expect(w.get('[data-testid="artifact-detail-note"]').text()).toBe(
      'Stored by claim-check (FR-702); the chat and the run hold a reference, not a copy.',
    )
  })

  it('the actions link the chat thread of the run, else the chat, and the graph', async () => {
    seed()
    seedThreads()
    const w = mount(ArtifactsView)
    await flushPromises()

    // the first artifact's run has a shell thread
    await w.get('[data-testid="artifact-open-chat"]').trigger('click')
    expect(pushMock).toHaveBeenCalledWith('/chat/thr_run7')

    await rowsOf(w)[1].trigger('click')
    await flushPromises()
    await w.get('[data-testid="artifact-open-chat"]').trigger('click')
    expect(pushMock).toHaveBeenCalledWith('/chat') // run-7f3c has no thread

    await w.get('[data-testid="artifact-show-graph"]').trigger('click')
    expect(pushMock).toHaveBeenCalledWith('/runs/run-7f3c')
  })

  it('every project failing answers the error and no empty line', async () => {
    seed()
    server.use(
      http.get('*/data/v1/artifacts', () =>
        HttpResponse.json({ detail: 'gateway down' }, { status: 500 }),
      ),
    )
    const w = mount(ArtifactsView)
    await flushPromises()
    expect(w.get('[data-testid="artifacts-error"]').text()).toBe(
      'The artifacts could not be loaded.',
    )
    expect(w.find('[data-testid="artifacts-empty"]').exists()).toBe(false)
    expect(w.find('[data-testid="artifacts-partial"]').exists()).toBe(false)
  })

  it('some projects failing keeps the rows and adds the partial line', async () => {
    seed(null, PROJECTS)
    server.use(
      http.get('*/data/v1/artifacts', ({ request }) => {
        const project = new URL(request.url).searchParams.get('project')
        if (project === 'prj_ops_02') {
          return HttpResponse.json({ detail: 'gateway down' }, { status: 500 })
        }
        return HttpResponse.json(LIST_OK)
      }),
    )
    const w = mount(ArtifactsView)
    await flushPromises()
    expect(rowsOf(w).length).toBeGreaterThan(0)
    expect(w.get('[data-testid="artifacts-partial"]').text()).toBe(
      'Some projects could not be loaded.',
    )
    expect(w.find('[data-testid="artifacts-error"]').exists()).toBe(false)
  })

  it('a failed detail read toasts the problem detail and empties the pane', async () => {
    seed()
    server.use(
      http.get('*/data/v1/artifacts/:id', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Not Found', status: 404, detail: 'No such artifact.' },
          { status: 404 },
        ),
      ),
    )
    const ui = useUiStore()
    const w = mount(ArtifactsView)
    await flushPromises()
    // the first row auto-opened, so the failing detail read already fired
    expect(ui.toasts.at(-1)?.msg).toBe('No such artifact.')
    expect(w.get('[data-testid="artifact-detail-empty"]').exists()).toBe(true)
    expect(w.find('[data-testid="artifact-detail-title"]').exists()).toBe(false)
  })

  it('an empty list reads its line and selects nothing', async () => {
    seed()
    server.use(
      http.get('*/data/v1/artifacts', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
    )
    const w = mount(ArtifactsView)
    await flushPromises()
    expect(w.get('[data-testid="artifacts-empty"]').text()).toBe(
      'No artifacts found for this filter.',
    )
    expect(w.get('[data-testid="artifact-detail-empty"]').exists()).toBe(true)
  })

  it('a late answer never replaces a newer selection or filter', async () => {
    seed()
    // the Plan list read is slow; the All read answers at once. The detail
    // for the second artifact is slow, the first answers at once.
    server.use(
      http.get('*/data/v1/artifacts', async ({ request }) => {
        const kind = new URL(request.url).searchParams.get('kind')
        if (kind === 'Plan') {
          await new Promise((r) => setTimeout(r, 60))
          return HttpResponse.json({ ...LIST_OK, items: [LIST_OK.items[1]] })
        }
        return HttpResponse.json(LIST_OK)
      }),
      http.get('*/data/v1/artifacts/:id', async ({ request }) => {
        const id = new URL(request.url).pathname.split('/').at(-1)
        if (id === 'art_01h9k3p7') {
          await new Promise((r) => setTimeout(r, 60))
          return HttpResponse.json({ ...LIST_OK.items[1], body: BODY })
        }
        return HttpResponse.json({ ...LIST_OK.items[0], body: BODY })
      }),
    )
    const w = mount(ArtifactsView)
    await flushPromises()

    // selection race: click the slow row, then the fast one
    const rows = rowsOf(w)
    expect(rows).toHaveLength(2)
    await rows[1].trigger('click')
    await rows[0].trigger('click')
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(w.get('[data-testid="artifact-detail-title"]').text()).toBe(
      'Implementation plan - billing exports',
    )

    // filter race: pick the slow Plan, then All at once
    const chips = w.findAll('[data-testid^="artifact-chip-"]')
    await chips[2].trigger('click')
    await chips[0].trigger('click')
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(rowsOf(w)).toHaveLength(2)
    expect(rowsOf(w)[0].text()).toContain('Implementation plan - billing exports')
    expect(rowsOf(w)[0].text()).not.toContain('Spec - swarm counters')
  })
})

// T2201 R2: an artifact row naming a run the shell knows carries the mode
// chip; a row naming an unknown run carries none.
describe('ArtifactsView mode chips (T2201)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  function seedShell(known: boolean) {
    const shell = useShellStore()
    shell.runs = known
      ? ({
          'run-7': {
            id: 'run-7',
            project: { id: 'prj_billing_01', name: 'Billing' },
            mode: 'swarm',
            source: 'console',
            outcome: 'running',
            external_reference: null,
            title: 'Artifact source run seven',
            where: [],
            graph_sha: null,
            graph_name: null,
            started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
            started_at: '2026-01-15T09:00:00Z',
            ended_at: null,
            elapsed_s: 60,
            cost_usd: 0.1,
            budget_usd: null,
            needs_me: false,
            waiting_on: null,
            rerun_of: null,
          },
        } as never)
      : {}
  }

  it('the rows naming known runs carry their chips', async () => {
    seedShell(true)
    const auth = useAuthStore()
    auth.status = 'authenticated'
    auth.me = {
      principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
      projects: [
        {
          project: { id: 'prj_billing_01', name: 'Billing' },
          description: 'Billing',
          role: 'tech_lead',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    }
    const w = mount(ArtifactsView)
    await flushPromises()
    expect(w.get('[data-testid="artifact-mode-chip-art_01h9k2m4"]').text()).toBe('Swarm')
    expect(w.find('[data-testid="artifact-mode-chip-art_01h9k3p7"]').exists()).toBe(false)
    w.unmount()
  })

  it('no known runs, no chips', async () => {
    seedShell(false)
    const auth = useAuthStore()
    auth.status = 'authenticated'
    auth.me = {
      principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
      projects: [
        {
          project: { id: 'prj_billing_01', name: 'Billing' },
          description: 'Billing',
          role: 'tech_lead',
        },
      ],
      preferences: { theme: 'dark', pinned_threads: [] },
    }
    const w = mount(ArtifactsView)
    await flushPromises()
    expect(w.find('[data-testid^="artifact-mode-chip-"]').exists()).toBe(false)
    w.unmount()
  })
})
