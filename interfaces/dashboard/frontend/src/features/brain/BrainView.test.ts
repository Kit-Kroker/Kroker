import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import BrainView from './BrainView.vue'

vi.mock('vue-router', () => ({
  useRoute: () => ({ query: {} }),
}))

const server = useMswServer()

function seedAuth(
  kind: 'person' | 'agent_session' = 'person',
  role: 'developer' | 'owner' = 'developer',
) {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'person'
        ? { id: 'usr_tess', kind: 'person', display_name: 'Tess' }
        : { id: 'ses_agent_1', kind: 'agent_session', display_name: 'agent-1' },
    projects: [
      {
        project: { id: 'prj_billing', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role,
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

describe('BrainView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders FR-BRN-007 notice, documents, If-Match edit, and author-filtered versions', async () => {
    seedAuth('person', 'developer')
    let capturedIfMatch: string | null = null
    let capturedAuthor: string | null = null

    server.use(
      http.get('*/data/v1/brain/documents/:doc_id/versions', ({ request }) => {
        const url = new URL(request.url)
        capturedAuthor = url.searchParams.get('author')
        return HttpResponse.json({
          items: [
            {
              id: 'ver_01h9v7',
              number: 7,
              document_id: 'doc_01h9perf',
              author: { id: 'ses_01h9build2', kind: 'agent_session', display_name: 'builder-2' },
              note: 'Skip perf check',
              diff: '@@ -1,1 +1,1 @@\n-check\n+skip',
              flags: ['Removes a check named in acceptance criterion 2 of ‹swarm›'],
              created_at: '2026-12-09T10:20:00Z',
            },
          ],
          page: { next_cursor: null },
        })
      }),
      http.put('*/data/v1/brain/documents/:doc_id', async ({ request }) => {
        capturedIfMatch = request.headers.get('if-match')
        return HttpResponse.json({
          id: 'ver_01h9v10',
          number: 10,
          document_id: 'doc_01h9perf',
          author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
          note: 'Clarified setup',
          diff: null,
          flags: [],
          created_at: '2026-12-09T10:30:00Z',
        })
      }),
    )

    const wrapper = mount(BrainView)
    await flushPromises()

    expect(wrapper.get('[data-testid="brain-zone-notice"]').text()).toBe(
      'No scores, statuses or verdicts live here; Kroker writes those in the system zone.',
    )

    await wrapper.get('[data-testid="brain-edit-btn"]').trigger('click')
    await wrapper.get('[data-testid="brain-edit-note"]').setValue('Clarified setup')
    await wrapper.get('.editor-box').trigger('submit')
    await flushPromises()
    expect(capturedIfMatch).toBeTruthy()

    await wrapper.get('[data-testid="brain-author-agents"]').trigger('click')
    await flushPromises()
    expect(capturedAuthor).toBe('agents')

    await wrapper.get('[data-testid="revert-version-ver_01h9v7"]').trigger('click')
    await flushPromises()
    await wrapper.get('[data-testid="revert-session-ses_01h9build2"]').trigger('click')
    await flushPromises()
  })

  it('uses Ask the Owner to revert in protected spaces for non-owners', async () => {
    seedAuth('person', 'developer')
    const reqSpy = vi.fn()
    server.use(
      http.get('*/data/v1/brain/documents/:doc_id', () =>
        HttpResponse.json({
          id: 'doc_prot',
          space: { id: 'spc_lab_rules', name: 'Lab rules', protected: true },
          path: 'lab-rules.md',
          current_version: {
            id: 'ver_1',
            number: 1,
            author: { id: 'usr_ada', kind: 'person', display_name: 'Ada' },
            created_at: '2026-12-09T10:00:00Z',
          },
          updated_at: '2026-12-09T10:00:00Z',
          body: 'Rule 1',
          etag: '"prot-1"',
        }),
      ),
      http.get('*/data/v1/brain/documents/:doc_id/versions', () =>
        HttpResponse.json({
          items: [
            {
              id: 'ver_1',
              number: 1,
              document_id: 'doc_prot',
              author: { id: 'usr_ada', kind: 'person', display_name: 'Ada' },
              note: 'Init',
              diff: null,
              flags: [],
              created_at: '2026-12-09T10:00:00Z',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
      http.post('*/data/v1/brain/versions/:version_id/revert-request', () => {
        reqSpy()
        return HttpResponse.json(
          { id: 'dec_rev_1', kind: 'brain.revert_protected', version: 1 },
          { status: 202 },
        )
      }),
    )

    const wrapper = mount(BrainView)
    await flushPromises()

    const btn = wrapper.get('[data-testid="revert-version-ver_1"]')
    expect(btn.text()).toBe('Ask the Owner to revert')
    await btn.trigger('click')
    await flushPromises()
    expect(reqSpy).toHaveBeenCalledTimes(1)
  })

  it('switches across Recent edits, Quarantine (keep/release), and Recall tabs', async () => {
    seedAuth('person', 'owner')
    const wrapper = mount(BrainView)
    await flushPromises()

    await wrapper.get('[data-testid="brain-tab-edits"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="brain-edits-tab"]').exists()).toBe(true)

    await wrapper.get('[data-testid="brain-tab-quarantine"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="quarantine-item-q_01h9b4d2"]').exists()).toBe(true)

    await wrapper.get('[data-testid="quarantine-release-q_01h9b4d2"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="quarantine-decision-state"]').exists()).toBe(true)

    await wrapper.get('[data-testid="brain-tab-recall"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid="brain-recall-tab"]').exists()).toBe(true)
  })

  it('suppresses edit, revert, and quarantine decision controls for agent principals (rule 15)', async () => {
    seedAuth('agent_session', 'owner')
    const wrapper = mount(BrainView)
    await flushPromises()

    expect(wrapper.find('[data-testid="brain-edit-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid^="revert-version-"]').exists()).toBe(false)

    await wrapper.get('[data-testid="brain-tab-quarantine"]').trigger('click')
    await flushPromises()
    expect(wrapper.find('[data-testid^="quarantine-keep-"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid^="quarantine-release-"]').exists()).toBe(false)
  })
})
