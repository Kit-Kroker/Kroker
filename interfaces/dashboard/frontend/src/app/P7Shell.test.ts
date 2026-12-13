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
    expect(w.find('[data-testid="nav-badge-inbox"]').text()).toBe('2')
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
})
