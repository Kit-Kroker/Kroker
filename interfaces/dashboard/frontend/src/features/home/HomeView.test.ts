import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { afterEach, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { components } from '../../api/generated/control-plane/schema'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import HomeView from './HomeView.vue'

// T1501 (FR-HOME-001): the v14 Home. The greeting uses the first word of
// the principal's name with a waiting-tinted full stop; the promise names
// the selected project or 'your projects'; waiting rows chip the run mode
// from the shell's runs (falling back to chain) and Open routes rows to the
// inbox, the chat thread, or the run board. At most five rows per list.

type Decision = components['schemas']['Decision']
type RunCard = components['schemas']['RunCard']

const server = useMswServer()

const BILLING = { id: 'prj_billing_01', name: 'Billing', colour: 'accent' }
const SEARCH = { id: 'prj_search_01', name: 'Search', colour: 'accent' }

function makeDecision(runId: string, node: string, title: string): Decision {
  return {
    id: `dec_${runId}`,
    version: 1,
    kind: 'clarify',
    label: 'Question',
    run_id: runId,
    project: BILLING,
    work_item: null,
    routed_role: 'product_owner',
    waiting_on: [{ id: 'usr_pat', kind: 'person', display_name: 'Pat Doe' }],
    title,
    lead: 'Need backoff schedule.',
    facts: [{ zone: 'system', text: 'Default is 3 retries.' }],
    answers: [{ id: 'answer', label: 'Send answer', requires_text: true }],
    chat: null,
    also_sent_to: [],
    technical: {
      type: 'decision.opened',
      run: runId,
      node,
      schema: 'EventHint',
      raw: {},
      policy_text: 'PO decides clarify',
    },
    state: 'open',
    opened_at: '2026-12-13T10:00:00Z',
    no_answer_deadline: null,
    answered: null,
  }
}

function makeRun(overrides: Partial<RunCard> & { id: string }): RunCard {
  return {
    project: BILLING,
    mode: 'chain',
    source: 'console',
    outcome: 'running',
    external_reference: null,
    title: `Run ${overrides.id}`,
    where: [],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_pat', kind: 'person', display_name: 'Pat Doe' },
    started_at: '2026-12-13T10:00:00Z',
    ended_at: null,
    elapsed_s: 42,
    cost_usd: null,
    budget_usd: null,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    ...overrides,
  }
}

function makeSwarmRun(): RunCard {
  return makeRun({
    id: 'run_swm_01',
    mode: 'swarm',
    title: 'Harden webhook verification',
    where: ['build'],
    elapsed_s: 42,
    cost_usd: 1.5,
    budget_usd: 20,
    criteria_verified: 2,
    criteria_total: 4,
    claims_used: 3,
    claims_max: 20,
    agents_active: 2,
  })
}

function makeThread(id: string, runId: string | null) {
  return {
    id,
    project_id: BILLING.id,
    title: 'Thread',
    visibility: 'project' as const,
    pinned: false,
    participants: [],
    run_id: runId,
    created_at: '2026-12-13T10:00:00Z',
    last_message_at: '2026-12-13T10:00:00Z',
  }
}

function mountHome(
  opts: { displayName?: string; secondProject?: boolean; selectedProjectId?: string | null } = {},
) {
  const pinia = createPinia()
  setActivePinia(pinia)
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_pat', kind: 'person', display_name: opts.displayName ?? 'Pat Doe' },
    projects: [
      { project: BILLING, description: 'Billing service', role: 'product_owner' },
      ...(opts.secondProject
        ? [{ project: SEARCH, description: 'Search service', role: 'developer' }]
        : []),
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  } as typeof auth.me
  auth.selectedProjectId =
    opts.selectedProjectId === undefined ? 'prj_billing_01' : opts.selectedProjectId

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/home', component: HomeView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/work', component: { template: '<div />' } },
      { path: '/chat/:id?', component: { template: '<div />' } },
      { path: '/runs/:id', component: { template: '<div />' } },
    ],
  })

  const wrapper = mount(HomeView, {
    attachTo: document.body,
    global: { plugins: [pinia, router] },
  })
  mounted.push(wrapper)
  return { wrapper, router, ui: useUiStore(), shell: useShellStore() }
}

// focus assertions need the view in the document; unmount between tests
const mounted: Array<{ unmount(): void }> = []
afterEach(() => {
  for (const w of mounted.splice(0)) w.unmount()
})

describe('HomeView', () => {
  it('greets with the first word of the name, a waiting dot, and the question', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
    )
    const { wrapper } = mountHome({ displayName: 'Pat Doe' })
    await flushPromises()

    const greeting = wrapper.get('[data-testid="home-greeting"]')
    const text = greeting.text()
    expect(text).toContain('Hi Pat')
    expect(text).not.toContain('Pat Doe')
    expect(text).toContain('What should the factory build next?')
    // the full stop after the name is its own span, then the line breaks
    expect(greeting.find('span').text()).toBe('.')
    expect(greeting.find('br').exists()).toBe(true)
  })

  it('promises the selected project, or your projects when none is selected', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
    )
    const tail = 'ask the right person at each gate, and show the evidence for every change.'
    const { wrapper } = mountHome()
    await flushPromises()
    expect(wrapper.get('[data-testid="home-promise"]').text().replace(/\s+/g, ' ')).toBe(
      `I build with Billing’s graphs, ${tail}`,
    )

    const { wrapper: unscoped } = mountHome({ secondProject: true, selectedProjectId: null })
    await flushPromises()
    expect(unscoped.get('[data-testid="home-promise"]').text().replace(/\s+/g, ' ')).toBe(
      `I build with your projects’s graphs, ${tail}`,
    )
  })

  it('chips waiting rows from the shell runs, falling back to chain', async () => {
    const held = makeSwarmRun()
    server.use(
      http.get('*/api/v1/decisions', () =>
        HttpResponse.json({
          items: [
            makeDecision('run_swm_01', 'gate.plan', 'Approve the swarm checkpoint'),
            makeDecision('run_gone', 'clarify', 'Which currency do credit notes use?'),
          ],
          next_cursor: null,
        }),
      ),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [held], next_cursor: null })),
    )
    const { wrapper, shell } = mountHome()
    // the shell holds the swarm run; run_gone is held by nobody
    shell.runs = { run_swm_01: held }
    await flushPromises()

    const chips = wrapper.findAll('[data-testid="home-waiting-section"] .cmp-mode-chip')
    expect(chips.map((c) => c.text())).toEqual(['Swarm', 'Chain'])
    const text = wrapper.get('[data-testid="home-waiting-section"]').text().replace(/\s+/g, ' ')
    expect(text).toContain('run_swm_01 · gate.plan')
    expect(text).toContain('run_gone · clarify')
  })

  it('reads the swarm summary, the run line 2, and caps each list at five rows', async () => {
    const sevenDecisions = Array.from({ length: 7 }, (_, n) =>
      makeDecision(`run_missing_${n}`, 'clarify', `Decision number ${n + 1}`),
    )
    server.use(
      http.get('*/api/v1/decisions', () =>
        HttpResponse.json({ items: sevenDecisions, next_cursor: null }),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [
            makeSwarmRun(),
            makeRun({
              id: 'run_02',
              source: 'linear',
              external_reference: 'LIN-1',
              where: ['build'],
            }),
            makeRun({ id: 'run_03' }),
          ],
          next_cursor: null,
        }),
      ),
    )
    const { wrapper } = mountHome()
    await flushPromises()

    expect(wrapper.get('[data-testid="home-swarm-summary"]').text()).toContain(
      'criteria 2/4 · 2 agents · claims 3/20',
    )
    const progress = wrapper
      .get('[data-testid="home-progress-section"]')
      .text()
      .replace(/\s+/g, ' ')
    expect(progress).toContain('run_02 · linear LIN-1 · build')
    // a null reference is omitted, and so is an empty where
    expect(progress).toContain('run_03 · console')
    expect(progress).not.toContain('run_03 · console  ·')

    const waiting = wrapper.get('[data-testid="home-waiting-section"]').text()
    expect(waiting).toContain('Decision number 5')
    expect(waiting).not.toContain('Decision number 6')
    expect(waiting).not.toContain('Decision number 7')
  })

  it('routes Open: waiting to the inbox, swarm to the run board, chain to its chat', async () => {
    server.use(
      http.get('*/api/v1/decisions', () =>
        HttpResponse.json({
          items: [makeDecision('run_gone', 'clarify', 'Which currency do credit notes use?')],
          next_cursor: null,
        }),
      ),
      http.get('*/api/v1/runs', () =>
        HttpResponse.json({
          items: [
            makeSwarmRun(),
            makeRun({
              id: 'run_02',
              source: 'linear',
              external_reference: 'LIN-1',
              where: ['build'],
            }),
            makeRun({ id: 'run_03' }),
          ],
          next_cursor: null,
        }),
      ),
      http.get('*/api/v1/chat/threads', () =>
        HttpResponse.json({
          items: [makeThread('thr_02', 'run_02')],
          page_info: { next_cursor: null },
        }),
      ),
    )
    const { wrapper, router } = mountHome()
    await flushPromises()

    await wrapper.get('[data-testid="home-open-run-run_swm_01"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/runs/run_swm_01')

    await wrapper.get('[data-testid="home-open-run-run_02"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/chat/thr_02')

    await wrapper.get('[data-testid="home-open-run-run_03"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/runs/run_03')

    await wrapper.get('[data-testid="home-waiting-section"]').find('button').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/inbox')
  })

  it('renders empty states when nothing needs you and nothing is running', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
    )

    const { wrapper } = mountHome()
    await flushPromises()

    expect(wrapper.get('[data-testid="home-waiting-empty"]').text()).toBe(
      'Nothing needs you. The factory is working on its own.',
    )
    expect(wrapper.get('[data-testid="home-progress-empty"]').text()).toBe('Nothing running.')
  })

  it('chain send POSTs only project and text, routes to the chat, and clears', async () => {
    let body: unknown = null
    let chatPosts = 0
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post('*/api/v1/chat/threads', async ({ request }) => {
        chatPosts += 1
        body = await request.json()
        return HttpResponse.json({
          thread: {
            id: 'cht_new_01',
            project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
            title: 'Add tax exemption',
            visibility: 'project',
            pinned: false,
            participants: [],
            run_id: null,
            created_at: '2026-12-13T10:00:00Z',
            last_message_at: '2026-12-13T10:00:00Z',
          },
          message: {
            id: 'msg_01',
            thread_id: 'cht_new_01',
            kind: 'person',
            principal: { id: 'usr_pat', kind: 'person', display_name: 'Pat' },
            body: 'Add tax exemption',
            created_at: '2026-12-13T10:00:00Z',
            card: null,
            decision: null,
            links: [],
          },
          card: {
            id: 'crd_01',
            kind: 'queue_work',
            state: 'proposed',
            rows: [],
            warning: null,
            confirmed_by: null,
            confirmed_at: null,
            result: null,
          },
        })
      }),
    )

    const { wrapper, router } = mountHome()
    await flushPromises()

    await wrapper.get('[data-testid="home-composer-input"]').setValue('Add tax exemption')
    await wrapper.get('[data-testid="home-composer"]').trigger('submit')
    await flushPromises()

    expect(chatPosts).toBe(1)
    // graph, mode and budget are display-only: the wire carries project and text
    expect(body).toEqual({ project_id: 'prj_billing_01', text: 'Add tax exemption' })
    expect(router.currentRoute.value.path).toBe('/chat/cht_new_01')
    expect(
      (wrapper.get('[data-testid="home-composer-input"]').element as HTMLTextAreaElement).value,
    ).toBe('')
  })

  it('a failed thread creation shows the problem detail with a failed toast', async () => {
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post('*/api/v1/chat/threads', () =>
        HttpResponse.json({ detail: 'The chat thread could not be created.' }, { status: 500 }),
      ),
    )

    const { wrapper, ui } = mountHome()
    await flushPromises()

    await wrapper.get('[data-testid="home-composer-input"]').setValue('Add tax exemption')
    await wrapper.get('[data-testid="home-composer"]').trigger('submit')
    await flushPromises()

    expect(wrapper.get('[data-testid="home-composer-error"]').text()).toContain(
      'The chat thread could not be created.',
    )
    expect(ui.toasts.at(-1)).toMatchObject({ kind: 'failed' })
  })

  it('swarm send hands the goal to New work item, clears, and starts nothing', async () => {
    let chatPosts = 0
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post('*/api/v1/chat/threads', () => {
        chatPosts += 1
        return HttpResponse.json({}, { status: 500 })
      }),
    )

    const { wrapper, ui } = mountHome()
    await flushPromises()

    await wrapper.get('[data-testid="home-run-pill"]').trigger('click')
    expect(wrapper.find('[data-testid="home-graph-pill"]').exists()).toBe(false)

    await wrapper.get('[data-testid="home-composer-input"]').setValue('Parallelize invoice export')
    await wrapper.get('[data-testid="home-composer"]').trigger('submit')
    await flushPromises()

    expect(ui.newWorkOpen).toBe(true)
    expect(ui.newWorkMode).toBe('swarm')
    expect(ui.newWorkGoal).toBe('Parallelize invoice export')
    expect(chatPosts).toBe(0)
    expect(
      (wrapper.get('[data-testid="home-composer-input"]').element as HTMLTextAreaElement).value,
    ).toBe('')
  })

  it('an empty send posts nothing, focuses the textarea, and toasts the nudge', async () => {
    let chatPosts = 0
    server.use(
      http.get('*/api/v1/decisions', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.get('*/api/v1/runs', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.post('*/api/v1/chat/threads', () => {
        chatPosts += 1
        return HttpResponse.json({}, { status: 200 })
      }),
    )

    const { wrapper, ui } = mountHome()
    await flushPromises()

    await wrapper.get('[data-testid="home-composer"]').trigger('submit')
    await flushPromises()

    expect(chatPosts).toBe(0)
    expect(document.activeElement).toBe(wrapper.get('[data-testid="home-composer-input"]').element)
    expect(ui.toasts.at(-1)).toMatchObject({ msg: 'Describe the work first', kind: 'failed' })
  })
})
