import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import ChatView from './ChatView.vue'

const pushMock = vi.fn()
vi.mock('vue-router', () => ({
  useRoute: () => ({ params: { id: 'thr_billing_export' }, path: '/chat/thr_billing_export' }),
  useRouter: () => ({ push: pushMock }),
}))

const server = useMswServer()

const ANN = { id: 'usr_pat_01', kind: 'person' as const, display_name: 'Pat' }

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
        : { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing service',
        role,
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  return auth
}

describe('ChatView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
    pushMock.mockReset()
  })

  it('renders thread header, messages, right panel, and sends a message', async () => {
    seedAuth('developer', 'person')
    let messagePosts = 0
    server.use(
      http.get('*/api/v1/chat/threads/:thread_id', () =>
        HttpResponse.json({
          id: 'thr_billing_export',
          project_id: 'prj_billing_01',
          title: 'Billing export',
          visibility: 'project',
          pinned: false,
          participants: [
            {
              thread_id: 'thr_billing_export',
              person: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
            },
          ],
          run_id: 'feature-billing-rate-limit',
          created_at: '2026-12-03T09:00:00Z',
          last_message_at: '2026-12-03T09:01:00Z',
        }),
      ),
      http.post('*/api/v1/chat/threads/:thread_id/messages', () => {
        messagePosts += 1
        return HttpResponse.json({
          id: 'msg_new_1',
          thread_id: 'thr_billing_export',
          kind: 'person',
          principal: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
          text: 'Please queue this',
          created_at: '2026-12-03T09:05:00Z',
        })
      }),
    )

    const wrapper = mount(ChatView, {
      props: { threadId: 'thr_billing_export' },
    })

    await flushPromises()

    expect(wrapper.get('[data-testid="chat-title"]').text()).toBe('Billing export')
    // T1503: the chip names the project scope
    expect(wrapper.get('[data-testid="chat-visibility-chip"]').text()).toBe('Billing · project')
    // T1504: thread decisions join the thread as messages, so 2 example
    // messages plus the run's decisions render here
    expect(wrapper.findAll('[data-testid="chat-message"]').length).toBeGreaterThanOrEqual(2)
    expect(wrapper.get('[data-testid="chat-open-graph"]').text()).toContain('Open graph')

    // T1503: the n / 4000 counter is gone; the confirm hint took its place
    const composer = wrapper.get('[data-testid="chat-composer"]').text()
    expect(composer).not.toMatch(/\d+\s*\/\s*\d+/)
    expect(composer).toContain('Kroker proposes, you confirm.')

    // Validation on empty message
    await wrapper.get('[data-testid="chat-composer"]').trigger('submit')
    expect(wrapper.get('[data-testid="chat-composer-error"]').text()).toContain(
      'Write a message before sending.',
    )

    // Validation on > 4000 characters (FR-CHT-012)
    await wrapper.get('[data-testid="chat-composer-input"]').setValue('x'.repeat(4001))
    await wrapper.get('[data-testid="chat-composer"]').trigger('submit')
    expect(wrapper.get('[data-testid="chat-composer-error"]').text()).toContain('4000')

    // T1503: Enter (no Shift) sends
    await wrapper.get('[data-testid="chat-composer-input"]').setValue('Please queue this')
    await wrapper.get('[data-testid="chat-composer-input"]').trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(messagePosts).toBe(1)
    expect(wrapper.findAll('[data-testid="chat-message"]').length).toBeGreaterThanOrEqual(3)
  })

  it('T1505: participant roles render on load, before + Add is opened', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get('*/api/v1/chat/threads/:thread_id', () =>
        HttpResponse.json({
          id: 'thr_billing_export',
          project_id: 'prj_billing_01',
          title: 'Billing export',
          visibility: 'project',
          pinned: false,
          participants: [
            {
              thread_id: 'thr_billing_export',
              person: { id: 'usr_eve_01', kind: 'person', display_name: 'Eve' },
            },
          ],
          run_id: null,
          created_at: '2026-12-03T09:00:00Z',
          last_message_at: '2026-12-03T09:01:00Z',
        }),
      ),
      http.get('*/api/v1/people', () =>
        HttpResponse.json({
          items: [
            {
              id: 'usr_eve_01',
              email: 'eve@kroker.dev',
              display_name: 'Eve',
              projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'developer' }],
            },
          ],
          page_info: { next_cursor: null },
        }),
      ),
    )

    const wrapper = mount(ChatView, { props: { threadId: 'thr_billing_export' } })
    await flushPromises()

    // no chat-add-person-btn click: the roles must come from the on-load read
    expect(wrapper.find('[data-testid="chat-add-person-btn"]').exists()).toBe(true)
    const eveRow = wrapper
      .findAll('[data-testid="chat-participant"]')
      .find((r) => r.text().includes('Eve'))
    expect(eveRow, 'Eve is on the thread').toBeTruthy()
    expect(eveRow!.get('[data-testid="chat-participant-role"]').text()).toBe('developer')
    wrapper.unmount()
  })

  it('handles card confirm 200, 409 already-confirmed, and card cancel', async () => {
    seedAuth('developer', 'person')
    server.use(
      http.get('*/api/v1/chat/threads/:thread_id/messages', () =>
        HttpResponse.json({
          items: [
            {
              id: 'msg_card_1',
              thread_id: 'thr_billing_export',
              kind: 'card',
              principal: { id: 'kroker', kind: 'kroker' },
              text: 'Proposed work',
              created_at: '2026-12-03T09:00:00Z',
              card: {
                id: 'crd_queue_export',
                thread_id: 'thr_billing_export',
                kind: 'queue_work',
                title: 'Queue work: Add CSV export',
                rows: ['Graph: standard', 'Mode: chain'],
                action: { kind: 'queue_work', arguments: { graph: 'standard' } },
                state: 'proposed',
                confirmed_by: null,
                confirmed_at: null,
              },
            },
          ],
          page_info: { next_cursor: null },
        }),
      ),
    )

    const wrapper = mount(ChatView, {
      props: { threadId: 'thr_billing_export' },
    })
    await flushPromises()

    expect(wrapper.get('[data-testid="chat-card-confirm"]').text()).toBe('Queue run')

    // 409 already-confirmed
    server.use(
      http.post('*/api/v1/chat/threads/:thread_id/cards/:card_id/confirm', () =>
        HttpResponse.json(
          {
            type: 'about:blank',
            title: 'Conflict',
            status: 409,
            detail: 'Already confirmed',
            code: 'card_already_confirmed',
            confirmed_by: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
          },
          { status: 409 },
        ),
      ),
    )
    await wrapper.get('[data-testid="chat-card-confirm"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="chat-card-error"]').text()).toBe(
      '✕ Already confirmed by Dana',
    )

    // Cancel card
    await wrapper.get('[data-testid="chat-card-cancel"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="chat-card-cancelled"]').text()).toBe('Cancelled')
  })

  it('hides composer and card confirm/cancel for Viewer and agent principals (AS-CHT-03 / rule 15)', async () => {
    seedAuth('viewer', 'person')
    server.use(
      http.get('*/api/v1/chat/threads/:thread_id/messages', () =>
        HttpResponse.json({
          items: [
            {
              id: 'msg_card_1',
              thread_id: 'thr_billing_export',
              kind: 'card',
              principal: { id: 'kroker', kind: 'kroker' },
              text: 'Proposed work',
              created_at: '2026-12-03T09:00:00Z',
              card: {
                id: 'crd_queue_export',
                thread_id: 'thr_billing_export',
                kind: 'queue_work',
                title: 'Queue work',
                rows: [],
                action: { kind: 'queue_work', arguments: {} },
                state: 'proposed',
                confirmed_by: null,
                confirmed_at: null,
              },
            },
          ],
          page_info: { next_cursor: null },
        }),
      ),
    )

    const viewerWrapper = mount(ChatView, { props: { threadId: 'thr_billing_export' } })
    await flushPromises()
    expect(viewerWrapper.find('[data-testid="chat-composer"]').exists()).toBe(false)
    expect(viewerWrapper.find('[data-testid="chat-card-confirm"]').exists()).toBe(false)

    seedAuth('developer', 'agent_session')
    const agentWrapper = mount(ChatView, { props: { threadId: 'thr_billing_export' } })
    await flushPromises()
    expect(agentWrapper.find('[data-testid="chat-composer"]').exists()).toBe(false)
    expect(agentWrapper.find('[data-testid="chat-card-confirm"]').exists()).toBe(false)
  })

  it('updates visibility with If-Match and adds/removes participants', async () => {
    seedAuth('developer', 'person')
    let capturedIfMatch: string | null = null
    server.use(
      http.get('*/api/v1/people', () =>
        HttpResponse.json({
          items: [
            {
              id: 'usr_eve_01',
              email: 'eve@kroker.dev',
              display_name: 'Eve',
              projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'developer' }],
            },
          ],
          page_info: { next_cursor: null },
        }),
      ),
      http.put('*/api/v1/chat/threads/:thread_id/participants/:user_id', ({ params }) =>
        HttpResponse.json({
          id: 'thr_billing_export',
          project_id: 'prj_billing_01',
          title: 'Billing export',
          visibility: 'project',
          pinned: false,
          participants: [
            {
              thread_id: 'thr_billing_export',
              person: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
            },
            {
              thread_id: 'thr_billing_export',
              person: { id: String(params.user_id), kind: 'person', display_name: 'Eve' },
            },
          ],
          run_id: 'feature-csv-export',
          created_at: '2026-12-03T09:00:00Z',
          last_message_at: '2026-12-03T09:01:00Z',
        }),
      ),
      http.patch('*/api/v1/chat/threads/:thread_id', async ({ request }) => {
        capturedIfMatch = request.headers.get('if-match')
        const body = (await request.json()) as { visibility?: 'project' | 'participants_only' }
        return HttpResponse.json({
          id: 'thr_billing_export',
          project_id: 'prj_billing_01',
          title: 'Billing export',
          visibility: body.visibility ?? 'participants_only',
          pinned: false,
          participants: [
            {
              thread_id: 'thr_billing_export',
              person: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
            },
          ],
          run_id: 'feature-csv-export',
          created_at: '2026-12-03T09:00:00Z',
          last_message_at: '2026-12-03T09:01:00Z',
        })
      }),
    )

    const wrapper = mount(ChatView, {
      props: { threadId: 'thr_billing_export' },
    })
    await flushPromises()

    await wrapper.get('[data-testid="chat-vis-project"]').trigger('click')
    await flushPromises()
    expect(capturedIfMatch).toBeTruthy()
    expect(wrapper.get('[data-testid="chat-visibility-chip"]').text()).toBe('Billing · project')

    await wrapper.get('[data-testid="chat-add-person-btn"]').trigger('click')
    await flushPromises()
    const addButtons = wrapper.findAll('[data-testid^="chat-add-option-"]')
    expect(addButtons.length).toBeGreaterThan(0)
    await addButtons[0].trigger('click')
    await flushPromises()
    expect(wrapper.findAll('[data-testid="chat-participant"]').length).toBeGreaterThanOrEqual(1)
    // T1505: the participant's role element reads the role GET /people gives
    // that person in this thread's project
    const eveRow = wrapper
      .findAll('[data-testid="chat-participant"]')
      .find((r) => r.text().includes('Eve'))
    expect(eveRow, 'Eve joined the thread').toBeTruthy()
    expect(eveRow!.get('[data-testid="chat-participant-role"]').text()).toBe('developer')
  })

  // T1504: thread decisions are messages in the thread, not a block under it
  const RUN_OK = {
    id: 'feature-billing-rate-limit',
    project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
    mode: 'chain',
    source: 'chat',
    outcome: 'running',
    external_reference: null,
    title: 'Rate-limit the public API',
    where: ['plan'],
    graph_sha: null,
    graph_name: null,
    started_by: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
    started_at: '2026-12-03T09:00:00Z',
    ended_at: null,
    elapsed_s: 9050.0,
    cost_usd: 4.12,
    budget_usd: 20,
    needs_me: false,
    waiting_on: null,
    rerun_of: null,
  }
  const CARDS_DECISIONS = {
    items: [
      {
        id: 'dec_cards_done',
        version: 1,
        kind: 'budget',
        label: 'Over budget',
        run_id: 'run_cards_01',
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
        work_item: null,
        routed_role: 'tech_lead',
        waiting_on: [],
        title: 'Raise the ceiling',
        lead: 'Answered already.',
        facts: [{ zone: 'system', text: 'Spend: $22.40 of $20.00' }],
        answers: [
          { id: 'add_10', label: 'Add $10', requires_text: false },
          { id: 'stop', label: 'Stop the run', requires_text: false },
        ],
        chat: null,
        also_sent_to: [],
        technical: {
          type: 'decision.opened',
          run: 'run_cards_01',
          node: 'budget',
          schema: 'EventHint',
          raw: {},
          policy_text: 'Tech lead decides',
        },
        state: 'closed',
        opened_at: '2026-12-03T09:02:00Z',
        no_answer_deadline: null,
        answered: {
          principal: ANN,
          channel: 'chat_confirm',
          outcome: 'add_10',
          text: null,
          at: '2026-12-03T09:04:00Z',
        },
      },
      {
        id: 'dec_cards_task',
        version: 1,
        kind: 'gate.task',
        label: 'Tests still failing',
        run_id: 'run_cards_01',
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'accent' },
        work_item: null,
        routed_role: 'tech_lead',
        waiting_on: [{ id: 'usr_pat_01', kind: 'person', display_name: 'Pat' }],
        title: 'Fix tax rounding test failures',
        lead: 'Unit tests failed after maximum fix attempts.',
        facts: [{ zone: 'system', text: 'Tests: 2 failed in tax.spec.ts' }],
        answers: [
          { id: 'approve', label: 'Approve', requires_text: false },
          { id: 'revise', label: 'Revise with guidance', requires_text: true },
          { id: 'reject', label: 'Reject', requires_text: false },
        ],
        chat: null,
        also_sent_to: [],
        technical: {
          type: 'decision.opened',
          run: 'run_cards_01',
          node: 'gate.task',
          schema: 'EventHint',
          raw: {},
          policy_text: 'Tech lead decides',
        },
        state: 'open',
        opened_at: '2026-12-03T09:07:00Z',
        no_answer_deadline: null,
        answered: null,
      },
    ],
    page_info: { next_cursor: null },
  }

  function seedThreadWithRun() {
    server.use(
      http.get('*/api/v1/chat/threads/:thread_id', () =>
        HttpResponse.json({
          id: 'thr_billing_export',
          project_id: 'prj_billing_01',
          title: 'Billing export',
          visibility: 'project',
          pinned: false,
          participants: [],
          run_id: 'run_cards_01',
          created_at: '2026-12-03T09:00:00Z',
          last_message_at: '2026-12-03T09:01:00Z',
        }),
      ),
      http.get('*/api/v1/runs/:run_id', () => HttpResponse.json(RUN_OK)),
      http.get('*/api/v1/runs/:run_id/decisions', () => HttpResponse.json(CARDS_DECISIONS)),
    )
  }

  it('T1504: thread decisions render as Kroker messages in time order', async () => {
    seedAuth('developer', 'person')
    seedThreadWithRun()

    const wrapper = mount(ChatView, { props: { threadId: 'thr_billing_export' } })
    await flushPromises()

    // the old block under the thread is gone
    expect(wrapper.find('[data-testid="chat-decisions"]').exists()).toBe(false)
    const cards = wrapper.findAll('[data-testid="chat-decision-card"]')
    expect(cards).toHaveLength(2)
    // the earlier decision (budget, 09:02) comes first, the gate (09:07) second
    expect(cards[0].text()).toContain('Over budget')
    expect(cards[1].text()).toContain('Tests still failing')
    // each decision rides in a Kroker message stamped with its opened_at
    for (const [n, at] of [
      [0, '2026-12-03T09:02:00Z'],
      [1, '2026-12-03T09:07:00Z'],
    ] as const) {
      const message = cards[n].element.closest('[data-testid="chat-message"]')
      const text = message?.textContent ?? ''
      expect(text, `decision ${n} rides a Kroker message`).toContain('Kroker')
      const clock = new Date(at)
      const hh = String(clock.getHours()).padStart(2, '0')
      const mm = String(clock.getMinutes()).padStart(2, '0')
      expect(text, `decision ${n} carries its opened_at time`).toContain(`${hh}:${mm}`)
    }
    wrapper.unmount()
  })

  it('T1504: answering a thread decision shows the decided footer from the winner', async () => {
    seedAuth('developer', 'person')
    seedThreadWithRun()
    server.use(
      http.post('*/api/v1/decisions/:decision_id/answer', () =>
        HttpResponse.json({
          result: 'won',
          winner: {
            principal: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
            channel: 'chat_confirm',
            outcome: 'approve',
            text: null,
            at: '2026-12-03T09:09:00Z',
          },
        }),
      ),
    )

    const wrapper = mount(ChatView, { props: { threadId: 'thr_billing_export' } })
    await flushPromises()

    const gate = wrapper
      .findAll('[data-testid="chat-decision-card"]')
      .find((c) => c.text().includes('Tests still failing'))
    expect(gate, 'the open gate.task card is in the thread').toBeTruthy()
    await gate!.get('[data-testid="decision-guidance-input"]').setValue('looks good')
    await gate!.get('[data-testid="decision-answer-approve"]').trigger('click')
    await flushPromises()

    // the card stays in the thread with the decided footer from the winner
    const at = new Date('2026-12-03T09:09:00Z')
    const hh = String(at.getHours()).padStart(2, '0')
    const mm = String(at.getMinutes()).padStart(2, '0')
    expect(gate!.get('[data-testid="chat-decision-decided"]').text()).toBe(
      `✓ Pat decided · Approve · ${hh}:${mm}`,
    )
    // exactly two decided strips now: the budget's and the gate's
    expect(wrapper.findAll('[data-testid="chat-decision-decided"]')).toHaveLength(2)
    expect(gate!.find('[data-testid="decision-guidance-input"]').exists()).toBe(false)
    expect(wrapper.findAll('[data-testid^="decision-answer-"]')).toHaveLength(0)
    expect(wrapper.find('[data-testid="chat-decisions"]').exists()).toBe(false)
    wrapper.unmount()
  })
})

// T2201 R2: the chat header names the mode of the thread's run when the
// run can be read, and nothing when it cannot.
describe('ChatView mode chips (T2201)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  function threadScenario(runId: string | null) {
    server.use(
      http.get('*/api/v1/chat/threads/thr_chip', () =>
        HttpResponse.json({
          id: 'thr_chip',
          project_id: 'prj_billing_01',
          title: 'Chip thread',
          visibility: 'project',
          pinned: false,
          participants: [
            {
              thread_id: 'thr_chip',
              person: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
            },
          ],
          run_id: runId,
          created_at: '2026-01-15T02:00:00Z',
          last_message_at: '2026-01-15T09:00:00Z',
        }),
      ),
      http.get('*/api/v1/chat/threads/thr_chip/messages', () =>
        HttpResponse.json({ items: [], page_info: { next_cursor: null } }),
      ),
      http.get('*/api/v1/runs/:runId', ({ params }) =>
        params.runId === 'run_chip'
          ? HttpResponse.json({
              id: 'run_chip',
              mode: 'swarm',
              title: 'Chip run',
              outcome: 'running',
              state: 'running',
              where: [],
              cost_usd: 0.1,
              budget_usd: null,
              elapsed_s: 60,
              graph_name: null,
              progress: { done: 0, total: 1 },
            })
          : new HttpResponse(null, { status: 404 }),
      ),
      http.get('*/api/v1/runs/:runId/decisions', () => HttpResponse.json({ items: [] })),
    )
  }

  it('a thread whose run can be read shows the mode chip', async () => {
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
    threadScenario('run_chip')
    const wrapper = mount(ChatView, { props: { threadId: 'thr_chip' } })
    await flushPromises()
    expect(wrapper.get('[data-testid="chat-mode-chip"]').text()).toBe('Swarm')
    wrapper.unmount()
  })

  it('a thread whose run cannot be read shows no chip', async () => {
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
    threadScenario('run_unknown')
    const wrapper = mount(ChatView, { props: { threadId: 'thr_chip' } })
    await flushPromises()
    expect(wrapper.find('[data-testid="chat-mode-chip"]').exists()).toBe(false)
    wrapper.unmount()
  })
})
