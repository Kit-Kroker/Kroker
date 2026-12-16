import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../api/msw.node'
import { useAuthStore } from './auth.store'
import { router } from './router'
import P7Shell from './P7Shell.vue'

const server = useMswServer()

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
})
