import { beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../api/msw.node'
import { useAuthStore } from './auth.store'
import { useShellStore } from './shell.store'
import { useUiStore } from './ui.store'
import { formatShortcut } from '../shared/shortcuts'
import { router } from './router'
import P7Shell from './P7Shell.vue'
import NewWorkModal from '../features/work/NewWorkModal.vue'

const server = useMswServer()

// the run page mounts the real design system canvas; vue-flow needs a
// ResizeObserver, which jsdom does not have
beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
})

// T1404 (FR-SH-005): the palette state feeds off the shell — the run board
// hints the newest RUNNING chain run the shell holds, and the design rows
// come from GET /graphs/shipped, loaded once by the store.
function paletteRun(
  id: string,
  mode: 'chain' | 'swarm',
  outcome: 'running' | 'completed',
  startedAt: string,
) {
  return {
    id,
    project: { id: 'prj_billing_01', name: 'Billing' },
    mode,
    source: 'linear',
    outcome,
    external_reference: 'LIN-418',
    title: 'Retry Linear webhooks on a 5xx',
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' },
    started_at: startedAt,
    ended_at: outcome === 'completed' ? '2026-12-16T11:30:00Z' : null,
    elapsed_s: 120.0,
    cost_usd: 0.1,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
  }
}

const SHIPPED_GRAPHS = {
  graphs: [
    { name: 'Intake Triage', sha: 'sha_intake', nodes: 6, gates: 2, edges: 7 },
    { name: 'Docs Rollout', sha: 'sha_docs', nodes: 4, gates: 1, edges: 5 },
  ],
  checks: [],
  sections: [],
}

const PALETTE_RUNS = {
  items: [
    paletteRun('run_board_old', 'chain', 'running', '2026-12-16T09:00:00Z'),
    paletteRun('swm_live', 'swarm', 'running', '2026-12-16T10:00:00Z'),
    paletteRun('run_board_new', 'chain', 'running', '2026-12-16T11:00:00Z'),
    paletteRun('run_done', 'chain', 'completed', '2026-12-16T08:00:00Z'),
  ],
  page: { next_cursor: null },
}

// The real API filters /runs by mode and outcome; the handler honours the
// query so the shell's swarm reader sees only the live swarm.
const PALETTE_RUNS_HANDLER = http.get('*/api/v1/runs', ({ request }) => {
  const mode = new URL(request.url).searchParams.get('mode')
  const items =
    mode === 'swarm' ? PALETTE_RUNS.items.filter((r) => r.mode === 'swarm') : PALETTE_RUNS.items
  return HttpResponse.json({ items, page: { next_cursor: null } })
})

describe('P7Shell', () => {
  beforeEach(async () => {
    setActivePinia(createPinia())
    delete document.documentElement.dataset.theme
    await router.push('/home')
    await router.isReady()
  })

  it('renders SignInView without leaking data when /me returns 401', async () => {
    server.use(
      http.get('*/api/v1/me', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Unauthenticated', status: 401, code: 'unauthenticated' },
          { status: 401 },
        ),
      ),
    )

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()

    expect(w.find('[data-testid="signin-page"]').exists()).toBe(true)
    expect(w.find('[data-testid="p7-shell"]').exists()).toBe(false)
    w.unmount()
  })

  it('mounts sidebar with counters, agents online, project switching, palette, and theme toggle', async () => {
    server.use(
      http.get('*/api/v1/company', () => HttpResponse.json({ id: 'cmp_1', name: 'Acme' })),
      http.get('*/api/v1/agent-connections', () =>
        HttpResponse.json({
          items: [
            {
              id: 'ses_1',
              avatar: 'CC',
              client: 'claude_code',
              internal: false,
              on_behalf_of: 'usr_ann_01',
              project: { id: 'prj_billing_01', name: 'Billing' },
              created_at: '2026-12-07T09:00:00Z',
              role: 'builder',
              model_family: 'claude',
              family_verified: false,
              tools: ['board.read'],
              state: 'live',
            },
            {
              id: 'ses_2',
              avatar: 'CX',
              client: 'codex_cli',
              internal: false,
              on_behalf_of: 'usr_ann_01',
              project: { id: 'prj_billing_01', name: 'Billing' },
              created_at: '2026-12-07T09:00:00Z',
              role: 'reviewer',
              model_family: 'gpt',
              family_verified: false,
              tools: ['board.read'],
              state: 'live',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()

    expect(w.find('[data-testid="p7-shell"]').exists()).toBe(true)
    // T1402: the switcher shows the company, New chat is active on /home,
    // the inbox row carries its glyph and waiting badge.
    expect(w.find('.switcher-label').text()).toBe('Kroker · Acme')
    expect(w.find('[data-testid="new-chat"]').classes()).toContain('is-active')
    expect(w.find('[data-testid="sidebar-nav-inbox"] .nav-glyph').text()).toBe('◉')
    expect(w.find('[data-testid="nav-badge-inbox"]').classes()).toContain('is-waiting')
    // T1401: the inbox badge is the for-me decision count (the generated
    // decisions ok case holds one), not counters.needs_me.
    expect(w.find('[data-testid="nav-badge-inbox"]').text()).toBe('1')
    expect(w.find('[data-testid="nav-badge-work"]').text()).toBe('9')
    expect(w.find('[data-testid="agents-online"]').text()).toContain('2 agents online')

    await w.find('[data-testid="project-icon-prj_billing_01"]').trigger('click')
    await flushPromises()
    expect(useAuthStore().selectedProjectId).toBe('prj_billing_01')

    await w.find('[data-testid="sidebar-theme-toggle"]').trigger('click')
    await flushPromises()
    expect(document.documentElement.dataset.theme).toBe('light')

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
    await flushPromises()
    expect(w.find('[data-testid="palette-input"]').exists()).toBe(true)

    await w.find('[data-testid="palette-input"]').setValue('Open Inbox')
    await w.find('[data-testid="palette-command"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/inbox')

    w.unmount()
  })

  it('sidebar chats come from the shell data: needs-you first with tooltip, inbox badge from for-me', async ({
    page,
  }) => {
    server.use(
      http.get('*/api/v1/chat/threads', () =>
        HttpResponse.json({
          items: [
            {
              id: 't_needs',
              project_id: 'prj_billing_01',
              title: 'Rate-limit the public API',
              visibility: 'project',
              pinned: false,
              participants: [],
              run_id: 'run_needs',
              created_at: '2026-12-16T08:00:00Z',
              last_message_at: '2026-12-16T11:00:00Z',
            },
            {
              id: 't_other',
              project_id: 'prj_billing_01',
              title: 'Deploy checklist',
              visibility: 'project',
              pinned: false,
              participants: [],
              run_id: null,
              created_at: '2026-12-16T09:00:00Z',
              last_message_at: '2026-12-16T11:30:00Z',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [
            {
              id: 'run_needs',
              project: { id: 'prj_billing_01', name: 'Billing' },
              mode: 'chain',
              source: 'linear',
              outcome: 'running',
              external_reference: 'LIN-418',
              title: 'Retry Linear webhooks on a 5xx',
              where: [],
              graph_sha: null,
              graph_name: null,
              started_by: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' },
              started_at: '2026-12-16T09:00:00Z',
              ended_at: null,
              elapsed_s: 120.0,
              cost_usd: 0.1,
              budget_usd: null,
              needs_me: true,
              waiting_on: null,
              rerun_of: null,
            },
          ],
          page: { next_cursor: null },
        }),
      ),
      http.get('*/api/v1/decisions', () =>
        HttpResponse.json({
          items: [
            {
              id: 'd1',
              project: { id: 'prj_billing_01', name: 'Billing' },
              label: 'Question',
              title: 'Which identity provider?',
              state: 'open',
            },
            {
              id: 'd2',
              project: { id: 'prj_billing_01', name: 'Billing' },
              label: 'Needs permission',
              title: 'Run the migration',
              state: 'open',
            },
            {
              id: 'd3',
              project: { id: 'prj_billing_01', name: 'Billing' },
              label: 'Over budget',
              title: 'Over budget: $52 of $50',
              state: 'open',
            },
            {
              id: 'd4',
              project: { id: 'prj_billing_01', name: 'Billing' },
              label: 'Question',
              title: 'Which graph for the seed?',
              state: 'open',
            },
          ],
          page_info: { next_cursor: null },
        }),
      ),
    )

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()

    // the needs-you chat sorts above the plain chat
    const rows = w.findAll('[data-testid^="chat-row-"]')
    expect(rows).toHaveLength(2)
    expect(rows[0].attributes('data-testid')).toBe('chat-row-t_needs')
    expect(rows[0].find('.you-badge').text()).toBe('you')
    expect(rows[1].find('.you-badge').exists()).toBe(false)
    // the tooltip names the source, the waiting-on status and the age
    expect(rows[0].attributes('title')).toMatch(/linear · waiting on you ·/)
    // the inbox badge is the for-me decision count, not the counter
    expect(w.find('[data-testid="nav-badge-inbox"]').text()).toBe('4')

    w.unmount()
  })

  it('T1506: Mod+J toggles the chat dock', async () => {
    const wrapper = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()

    expect(wrapper.find('[data-testid="chat-dock"]').exists()).toBe(false)
    window.dispatchEvent(new KeyboardEvent('keydown', { ctrlKey: true, key: 'j' }))
    await flushPromises()
    const dock = wrapper.get('[data-testid="chat-dock"]')
    expect(dock.attributes('aria-label')).toBe('Chat')

    window.dispatchEvent(new KeyboardEvent('keydown', { ctrlKey: true, key: 'j' }))
    await flushPromises()
    expect(wrapper.find('[data-testid="chat-dock"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('shows the loading console while identity is pending', async () => {
    // never resolves: the shell stays in its loading state
    server.use(http.get('*/api/v1/me', () => new Promise(() => {})))
    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()
    const loading = w.find('[data-testid="p7-loading"]')
    expect(loading.exists()).toBe(true)
    expect(loading.attributes('role')).toBe('status')
    expect(loading.text()).toContain('Loading console…')
    w.unmount()
  })

  it('shows the error screen with role alert when identity fails', async () => {
    server.use(
      http.get('*/api/v1/me', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Internal Server Error',
            status: 500,
            code: 'internal_error',
          },
          { status: 500 },
        ),
      ),
    )
    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()
    const err = w.find('[data-testid="p7-error"]')
    expect(err.exists()).toBe(true)
    expect(err.attributes('role')).toBe('alert')
    expect(err.text()).not.toBe('')
    w.unmount()
  })

  it('T1704: a created swarm run opens its view; a chain run goes to Work', async () => {
    const swarmRun = {
      id: 'swm_new_01',
      project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
      mode: 'swarm',
      source: 'console',
      outcome: 'running',
      external_reference: null,
      title: 'Refactor auth middleware',
      where: ['build'],
      graph_sha: null,
      graph_name: null,
      started_by: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
      started_at: '2026-12-13T10:00:00Z',
      ended_at: null,
      elapsed_s: 0,
      cost_usd: null,
      budget_usd: 40,
      needs_me: false,
      waiting_on: null,
      rerun_of: null,
    }
    const chainRun = {
      ...swarmRun,
      id: 'run_new_01',
      mode: 'chain',
      outcome: 'queued',
      title: 'Add tax invoice PDF',
    }

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()

    const ui = useUiStore()
    ui.openNewWork({ mode: 'swarm', goal: 'Refactor auth middleware' })
    await flushPromises()
    const modal = w.findComponent(NewWorkModal)
    expect(modal.exists()).toBe(true)
    modal.vm.$emit('created', swarmRun)
    await flushPromises()
    // FR-SWM-005: a swarm opens its own view
    expect(router.currentRoute.value.path).toBe('/runs/swm_new_01')

    ui.openNewWork({ mode: 'chain', goal: 'Add tax invoice PDF' })
    await flushPromises()
    w.getComponent(NewWorkModal).vm.$emit('created', chainRun)
    await flushPromises()
    // a chain keeps going to Work
    expect(router.currentRoute.value.path).toBe('/work')
    w.unmount()
  })

  it('T1404: the palette shows the shortcut hint, the new commands, and routes them', async () => {
    server.use(
      http.get('*/api/v1/graphs/shipped', () => HttpResponse.json(SHIPPED_GRAPHS)),
      PALETTE_RUNS_HANDLER,
    )

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()

    // the shell loaded the shipped graphs for the design rows
    expect(useShellStore().graphs).toEqual([
      { name: 'Intake Triage', sha: 'sha_intake' },
      { name: 'Docs Rollout', sha: 'sha_docs' },
    ])

    window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
    await flushPromises()
    // FR-X-013: the hint is this platform's single key (jsdom is non-mac → Ctrl+K)
    expect(w.find('.shortcut-hint').text()).toBe(formatShortcut('Mod+K'))

    const labels = w
      .findAll('[data-testid="palette-command"]')
      .map((c) => c.text())
      .join('\n')
    expect(labels).toContain('Open run board')
    expect(labels).toContain('run_board_new')
    expect(labels).toContain('Integrations')
    expect(labels).toContain('Models')
    expect(labels).toContain('Design Intake Triage')
    expect(labels).toContain('Design Docs Rollout')
    // only the live swarm is a swarm row: the query-aware /runs handler
    // keeps the chain and done runs out of the shell's swarm reader
    const swarmCommands = w
      .findAll('[data-testid="palette-command"]')
      .filter((c) => c.text().includes('Open swarm'))
    expect(swarmCommands).toHaveLength(1)
    expect(swarmCommands[0].text()).toContain('swm_live')

    const input = w.find('[data-testid="palette-input"]')
    const reopen = async () => {
      window.dispatchEvent(new KeyboardEvent('keydown', { key: 'k', ctrlKey: true }))
      await flushPromises()
    }
    const runAndExpect = async (query: string, path: string, queryTab?: string) => {
      await input.setValue(query)
      await w.find('[data-testid="palette-command"]').trigger('click')
      await flushPromises()
      expect(router.currentRoute.value.path, query).toBe(path)
      if (queryTab) expect(router.currentRoute.value.query.tab).toBe(queryTab)
      await reopen()
    }

    await runAndExpect('Quotas', '/settings/quotas')
    await runAndExpect('Integrations', '/settings/integrations')
    await runAndExpect('Models', '/settings/models-keys')
    await runAndExpect('Open run', '/runs/run_board_new', 'board')
    await runAndExpect('Design Intake', '/graphs/sha_intake')

    w.unmount()
  })

  it('T1404: a failed graphs read keeps the shell graphs empty', async () => {
    server.use(
      http.get('*/api/v1/graphs/shipped', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Internal Server Error',
            status: 500,
            detail: 'The shipped graphs could not be read.',
            code: 'internal_error',
          },
          { status: 500 },
        ),
      ),
    )

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()
    expect(useShellStore().graphs).toEqual([])
    w.unmount()
  })

  it('T1404: the shipped graphs load once, not on every shell refresh', async () => {
    let reads = 0
    server.use(
      http.get('*/api/v1/graphs/shipped', () => {
        reads += 1
        return HttpResponse.json(SHIPPED_GRAPHS)
      }),
    )

    const w = mount(P7Shell, { global: { plugins: [router] } })
    await flushPromises()
    expect(reads, 'loaded once on mount').toBe(1)

    // a shell refresh (project switch) must not re-read the shipped graphs
    await w.find('[data-testid="project-icon-prj_billing_01"]').trigger('click')
    await flushPromises()
    expect(reads, 'still loaded once').toBe(1)

    w.unmount()
  })
})
