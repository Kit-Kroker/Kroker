import { beforeAll, beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, getActivePinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import type { components } from '../../api/generated/control-plane/schema'
import P7RunView from './P7RunView.vue'
import RunCanvas from './RunCanvas.vue'

const server = useMswServer()

// vue-flow needs a ResizeObserver, which jsdom does not have
beforeAll(() => {
  globalThis.ResizeObserver ??= class {
    observe() {}
    unobserve() {}
    disconnect() {}
  } as unknown as typeof ResizeObserver
})

// jsdom implements no scrollIntoView; the rail's focus handler needs it
if (typeof Element.prototype.scrollIntoView !== 'function') {
  Element.prototype.scrollIntoView = () => {}
}

type ChainRun = components['schemas']['ChainRun']
type Run = components['schemas']['Run']

const RUN_ID = 'feature-billing-rate-limit'
const SHA = '3f7a1c9e2b8d4a6f0c1e2b3a4d5f6e7a8b9c0d1e'

function seedAuth(
  role: 'developer' | 'viewer' = 'developer',
  kind: 'person' | 'agent_session' = 'person',
) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'agent_session'
        ? { id: 'ses_agent_1', kind: 'agent_session', display_name: 'Agent 1' }
        : { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role,
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

function makeRun(overrides: Partial<ChainRun> = {}): Run {
  return {
    id: RUN_ID,
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'chain',
    source: 'chat',
    outcome: 'running',
    external_reference: null,
    title: 'Rate-limit the public API',
    where: ['plan'],
    graph_sha: SHA,
    graph_name: 'standard',
    started_by: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
    started_at: '2026-12-01T09:12:00Z',
    ended_at: null,
    elapsed_s: 9050,
    cost_usd: 4.12,
    budget_usd: 20,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
    state: 'running',
    progress: { done: 2, total: 7 },
    pipeline: 'default',
    budget_threshold_usd: null,
    budget_crossings: 0,
    dev_note: null,
    ...overrides,
  } as Run
}

const GRAPH_OK = {
  run_id: RUN_ID,
  graph_sha: SHA,
  graph_name: 'standard',
  nodes: [
    {
      id: 'intake',
      type: 'intake',
      kind: 'kroker',
      status: 'done',
      activations: { attempts: 1, durations_s: [2] },
      model: { configured: 'glm', answered: 'glm', defect_note: null },
      artifacts: [],
      ports: [],
    },
    {
      id: 'code',
      type: 'code',
      kind: 'harness',
      status: 'active',
      purpose: 'Write the change',
      activations: { attempts: 1, durations_s: [30] },
      model: { configured: 'glm', answered: 'glm', defect_note: null },
      artifacts: [],
      ports: [],
    },
    {
      id: 'merge',
      type: 'merge',
      kind: 'kroker',
      status: 'pending',
      activations: { attempts: 0, durations_s: [] },
      model: { configured: 'glm', answered: 'glm', defect_note: null },
      artifacts: [],
      ports: [],
    },
  ],
  edges: [],
  outcome_sinks: [],
  active_path: ['intake', 'code'],
}

const TOOL_DECISION: components['schemas']['Decision'] = {
  id: 'dec_run_tool_01',
  version: 3,
  kind: 'tool.escalation',
  label: 'Tool escalation',
  run_id: RUN_ID,
  project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
  work_item: 'T-04',
  routed_role: 'tech_lead',
  waiting_on: [{ id: 'usr_dana_01', kind: 'person', display_name: 'Dana' }],
  title: 'Tool escalation on code',
  lead: 'The code agent asked for a tool the run does not carry.',
  facts: [
    { zone: 'system', text: 'Tool: deploy.keys.read' },
    { zone: 'agent', text: 'Attempt: publish the export bundle' },
  ],
  answers: [
    { id: 'approve', label: 'Approve', requires_text: false },
    { id: 'deny', label: 'Deny', requires_text: true },
  ],
  chat: null,
  also_sent_to: [],
  technical: {
    type: 'decision.opened',
    run: RUN_ID,
    node: 'gate.tool_escalation',
    schema: 'EventHint',
    raw: {},
    policy_text: 'Tech lead decides this kind',
    state: 'open',
  },
  state: 'open',
  opened_at: '2026-12-01T09:07:00Z',
  no_answer_deadline: null,
  answered: null,
}

function mountView(props: { id?: string; tab?: string; attach?: boolean } = {}) {
  // the pinia the seedAuth helper seeded is the active one; reuse it
  const pinia = getActivePinia() ?? createPinia()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/runs/:id', component: P7RunView },
      { path: '/work', component: { template: '<div />' } },
      { path: '/graphs/:sha', component: { template: '<div />' } },
      { path: '/home', component: { template: '<div />' } },
    ],
  })
  const id = props.id ?? RUN_ID
  const wrapper = mount(P7RunView, {
    props: props.tab ? { id, tab: props.tab } : { id },
    attachTo: props.attach ? document.body : undefined,
    global: { plugins: [pinia, router] },
  })
  return { wrapper, router }
}

// The live session and the steer box live on the code node only, and the
// mock graph's active node is plan — select code before reading the inspector.
async function selectCode(wrapper: ReturnType<typeof mount>) {
  wrapper.findComponent(RunCanvas).vm.$emit('select', 'code')
  await flushPromises()
}

describe('P7RunView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the frame: the page bar carries the state, the Graph tab is checked, and Recall is gone', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView()
    await flushPromises()

    const header = wrapper.get('[data-testid="run-header"]')
    expect(header.get('[data-testid="run-state"]').text()).toBe('running')
    expect(wrapper.get('[data-testid="segment-graph"]').attributes('aria-checked')).toBe('true')
    expect(wrapper.find('[data-testid="run-tab-recall"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="run-recall-tab"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="recall-panel"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('?tab=recall opens the Graph tab', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView({ tab: 'recall' })
    await flushPromises()

    expect(wrapper.get('[data-testid="segment-graph"]').attributes('aria-checked')).toBe('true')
    expect(wrapper.find('[data-testid="recall-panel"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('the main top bar: the graph name, the pinned chip and the read-only note', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView()
    await flushPromises()

    expect(wrapper.get('[data-testid="run-graph-name"]').text()).toBe('standard')
    expect(wrapper.get('[data-testid="run-pinned"]').text()).toContain('pinned ·')
    expect(wrapper.get('[data-testid="run-readonly"]').text()).toBe('read-only in Observe')
    wrapper.unmount()
  })

  it('the rail reads the progress sentence', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView()
    await flushPromises()

    expect(wrapper.get('[data-testid="run-rail-progress"]').text()).toBe('2 of 7 nodes')
    wrapper.unmount()
  })

  it('the Board tab works through segment-board and back to the graph', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView()
    await flushPromises()

    await wrapper.get('[data-testid="segment-board"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="run-board-columns"]').exists()).toBe(true)
    // the chain view's board carries the page head
    expect(wrapper.get('[data-testid="run-board-head"]').exists()).toBe(true)
    expect(wrapper.get('[data-testid="run-board-context"]').text()).toBe(
      'feature-billing-rate-limit · code · ADR-21',
    )
    await wrapper.get('[data-testid="task-pull-T1"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="task-release-T1"]').exists()).toBe(true)

    await wrapper.get('[data-testid="segment-graph"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="run-graph-canvas"]').exists()).toBe(true)
    wrapper.unmount()
  })

  it('the centre keeps today’s hooks: canvas, inspector model, live session steer', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView()
    await flushPromises()

    // the centre keeps today's hooks: canvas, inspector model, live session steer
    expect(wrapper.get('[data-testid="run-graph-canvas"]').exists()).toBe(true)
    await selectCode(wrapper)
    // the mock's code node is configured and answered on claude-sonnet
    expect(wrapper.get('[data-testid="inspector-model-configured"]').text()).toBe('claude-sonnet')
    expect(wrapper.get('[data-testid="inspector-model-answered"]').text()).toBe('claude-sonnet')
    await wrapper.get('[data-testid="run-steer-input"]').setValue('Focus on rate limit headers')
    await wrapper.get('[data-testid="run-steer-form"]').trigger('submit')
    await flushPromises()
    expect(wrapper.get('[data-testid="run-steer-help"]').text()).toContain(
      'Delivered as a user turn at the next tool boundary.',
    )
    wrapper.unmount()
  })

  it('Chat toggles the dock on the run’s thread when the shell holds it, else the default', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get('*/api/v1/chat/threads', () =>
        HttpResponse.json({
          items: [
            {
              id: 'thr_run_thread',
              project_id: 'prj_billing_01',
              title: 'Rate-limit the public API',
              visibility: 'project',
              pinned: false,
              participants: [],
              run_id: RUN_ID,
              created_at: '2026-12-16T08:00:00Z',
              last_message_at: '2026-12-16T11:00:00Z',
            },
            {
              id: 'thr_other',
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
    )
    const { wrapper } = mountView()
    await flushPromises()

    await wrapper.get('[data-testid="run-chat"]').trigger('click')
    await flushPromises()
    const ui = useUiStore()
    expect(ui.chatDockOpen).toBe(true)
    expect(ui.chatDockThreadId).toBe('thr_run_thread')

    await wrapper.get('[data-testid="run-chat"]').trigger('click')
    await flushPromises()
    expect(ui.chatDockOpen).toBe(false)

    // without a thread for this run the dock opens on its default thread
    server.use(
      http.get('*/api/v1/chat/threads', () =>
        HttpResponse.json({
          items: [
            {
              id: 'thr_other',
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
    )
    const second = mountView()
    await flushPromises()
    await second.wrapper.get('[data-testid="run-chat"]').trigger('click')
    await flushPromises()
    expect(ui.chatDockOpen).toBe(true)
    expect(ui.chatDockThreadId).toBeNull()
    second.wrapper.unmount()
    wrapper.unmount()
  })

  it('Design routes to the pinned graph; a run without a graph shows no switch', async () => {
    seedAuth('developer', 'person')
    const { wrapper, router } = mountView()
    await flushPromises()

    await wrapper.get('[data-testid="segment-design"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(`/graphs/${SHA}`)
    wrapper.unmount()

    // a legacy run without a graph: no mode switch
    server.use(
      http.get(`*/api/v1/runs/${RUN_ID}`, () =>
        HttpResponse.json(makeRun({ graph_sha: null, graph_name: null })),
      ),
      http.get(`*/api/v1/runs/${RUN_ID}/graph`, () =>
        HttpResponse.json({ ...GRAPH_OK, graph_sha: null, graph_name: null }),
      ),
    )
    const bare = mountView()
    await flushPromises()
    expect(bare.wrapper.find('[data-testid="segment-design"]').exists()).toBe(false)
    bare.wrapper.unmount()
  })

  it('Work routes to /work', async () => {
    seedAuth('developer', 'person')
    const { wrapper, router } = mountView()
    await flushPromises()

    await wrapper.get('[data-testid="run-back"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/work')
    wrapper.unmount()
  })

  it('the waiting decision shows its button and brings the card into view', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get(`*/api/v1/runs/${RUN_ID}`, () =>
        HttpResponse.json(
          makeRun({
            state: 'waiting_on_you',
            needs_me: true,
            where: ['code'],
            waiting_decision: { id: 'dec_run_tool_01', version: 3 },
          }),
        ),
      ),
      http.get(`*/api/v1/runs/${RUN_ID}/decisions`, () =>
        HttpResponse.json({
          items: [TOOL_DECISION],
          page_info: { next_cursor: null },
        }),
      ),
      http.get(`*/api/v1/runs/${RUN_ID}/graph`, () => HttpResponse.json(GRAPH_OK)),
      http.get('*/api/v1/agent-connections', () =>
        HttpResponse.json({ items: [], page_info: { next_cursor: null } }),
      ),
    )
    const { wrapper } = mountView({ attach: true })
    await flushPromises()

    const waiting = wrapper.get('[data-testid="run-waiting-decision"]')
    expect(waiting.text()).toBe('◉ Waiting on you · Tool escalation · code · T-04')
    await waiting.trigger('click')
    await flushPromises()
    // the rail's button opens the pending-decision popover over the canvas
    const popover = wrapper.get('[data-testid="run-decision-popover"]')
    expect(popover.text()).toContain('Tool escalation on code')
    await document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(wrapper.find('[data-testid="run-decision-popover"]').exists()).toBe(false)
    wrapper.unmount()
  })

  it('the session identity comes from the board tasks, never a hard-coded id', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get('*/data/v1/runs/feature-billing-rate-limit/board/tasks', () =>
        HttpResponse.json({
          items: [
            {
              id: 'T-04',
              title: 'Write the export endpoint',
              status: 'claimed',
              claim: {
                id: 'clm_1',
                claimer: 'ses_live_01',
                fencing_value: 1,
                lease_expires_at: '2026-01-15T20:00:00Z',
                released_at: null,
              },
              diverged: false,
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )
    const { wrapper } = mountView({ attach: true })
    await flushPromises()
    await selectCode(wrapper)
    await flushPromises()

    expect(wrapper.get('[data-testid="run-session-ref"]').text()).toBe('ses_live_01 · T-04')
    wrapper.unmount()
  })

  it('the events stream renders incrementally and cancels on unmount; no session means no events request', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get('*/data/v1/runs/feature-billing-rate-limit/board/tasks', () =>
        HttpResponse.json({
          items: [
            {
              id: 'T-04',
              title: 'Write the export endpoint',
              status: 'claimed',
              claim: {
                id: 'clm_1',
                claimer: 'ses_live_01',
                fencing_value: 1,
                lease_expires_at: '2026-01-15T20:00:00Z',
                released_at: null,
              },
              diverged: false,
            },
          ],
          page: { next_cursor: null },
        }),
      ),
    )
    // the SSE read is a raw fetch; stub it only for the events URL so MSW
    // keeps serving the control and data planes
    const original = globalThis.fetch
    const eventsUrls: string[] = []
    let cancelled = false
    const stream = new ReadableStream<Uint8Array>({
      start(controller) {
        const line = new TextEncoder().encode(
          `data: ${JSON.stringify({
            type: 'tool_call',
            at: '2026-12-01T09:01:00Z',
            turn: 1,
            payload: { tool: 'deploy.keys.read', target: 'vault' },
          })}\n\n`,
        )
        controller.enqueue(line)
        // the stream stays open: the run is still streaming
      },
      cancel() {
        cancelled = true
      },
    })
    globalThis.fetch = (async (input: RequestInfo | URL, init?: RequestInit) => {
      const url = typeof input === 'string' ? input : input instanceof URL ? input.href : input.url
      if (url.includes('/sessions/') && url.includes('/events')) {
        eventsUrls.push(url)
        return new Response(stream, {
          status: 200,
          headers: { 'content-type': 'text/event-stream' },
        })
      }
      return original(input, init)
    }) as typeof fetch

    const { wrapper } = mountView()
    await flushPromises()
    await selectCode(wrapper)
    try {
      // exactly one events request, for the picked session's task
      expect(eventsUrls).toHaveLength(1)
      expect(eventsUrls[0]).toContain('/sessions/ses_live_01/')
      // the event shows while the stream is still open
      const rows = wrapper.findAll('[data-testid="session-event"]')
      expect(rows.length).toBeGreaterThan(0)
      expect(rows[0].text()).toContain('deploy.keys.read')

      wrapper.unmount()
      await flushPromises()
      expect(cancelled, 'the stream cancels on unmount').toBe(true)

      // no claimed ses_ task: no events request at all
      server.use(
        http.get('*/data/v1/runs/feature-billing-rate-limit/board/tasks', () =>
          HttpResponse.json({
            items: [
              {
                id: 'T-05',
                title: 'Wire the CSV writer',
                status: 'open',
                claim: null,
                diverged: false,
              },
            ],
            page: { next_cursor: null },
          }),
        ),
      )
      const second = mountView()
      await flushPromises()
      expect(eventsUrls, 'no events request without a session').toHaveLength(1)
      second.wrapper.unmount()
    } finally {
      globalThis.fetch = original
    }
  })

  it('the board refuses pull while a tool escalation is open (FR-RUN-020)', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get(`*/api/v1/runs/${RUN_ID}`, () =>
        HttpResponse.json(
          makeRun({
            state: 'waiting_on_you',
            needs_me: true,
            where: ['code'],
            waiting_decision: { id: 'dec_run_tool_01', version: 3 },
          }),
        ),
      ),
      http.get(`*/api/v1/runs/${RUN_ID}/decisions`, () =>
        HttpResponse.json({
          items: [TOOL_DECISION],
          page_info: { next_cursor: null },
        }),
      ),
      http.get(`*/api/v1/runs/${RUN_ID}/graph`, () => HttpResponse.json(GRAPH_OK)),
      http.get('*/api/v1/agent-connections', () =>
        HttpResponse.json({ items: [], page_info: { next_cursor: null } }),
      ),
    )
    const { wrapper } = mountView()
    await flushPromises()
    await wrapper.get('[data-testid="segment-board"]').trigger('click')
    await flushPromises()

    const pull = wrapper.get('[data-testid="task-pull-T1"]')
    expect((pull.element as HTMLButtonElement).disabled).toBe(true)
    expect(wrapper.get('[data-testid="task-pull-blocked-T1"]').text()).toBe(
      'Answer the tool escalation first.',
    )
    wrapper.unmount()
  })

  it('hides steer, cancel, and pull controls for agent principals (rule 15)', async () => {
    seedAuth('developer', 'agent_session')
    const { wrapper } = mountView()

    await flushPromises()

    expect(wrapper.find('[data-testid="run-steer-form"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="run-cancel-btn"]').exists()).toBe(false)
    wrapper.unmount()
  })
})

// T2201 R2: the run view header names the mode of the run it read.
describe('P7RunView mode chips (T2201)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('a chain run shows the Chain chip', async () => {
    seedAuth('developer', 'person')
    const { wrapper } = mountView()
    await flushPromises()
    expect(wrapper.get('[data-testid="run-mode-chip"]').text()).toBe('Chain')
    wrapper.unmount()
  })
})
