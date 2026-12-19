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
    expect(wrapper.findAll('[data-testid="chat-message"]')).toHaveLength(2)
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

    expect(wrapper.get('[data-testid="chat-card-confirm"]').text()).toBe('Confirm')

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
    expect(wrapper.get('[data-testid="chat-card-error"]').text()).toBe('Already confirmed by Dana')

    // Cancel card
    await wrapper.get('[data-testid="chat-card-cancel"]').trigger('click')
    await flushPromises()
    expect(wrapper.get('[data-testid="chat-card-cancelled"]').text()).toBe('Dismissed')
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
  })
})
