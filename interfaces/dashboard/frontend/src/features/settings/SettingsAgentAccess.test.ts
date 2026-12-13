import { beforeEach, describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import SettingsQuotas from './SettingsQuotas.vue'
import SettingsBrainSpaces from './SettingsBrainSpaces.vue'

const server = useMswServer()

function seedAuth(kind: 'person' | 'agent_session' = 'person') {
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal:
      kind === 'person'
        ? { id: 'usr_dana', kind: 'person', display_name: 'Dana' }
        : { id: 'ses_agent_1', kind: 'agent_session', display_name: 'agent-1' },
    projects: [
      {
        project: { id: 'prj_billing', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing',
        role: 'owner',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
}

describe('SettingsQuotas & SettingsBrainSpaces', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('loads project quotas with FR-GW-021 note and saves updated values with If-Match', async () => {
    seedAuth('person')
    let capturedIfMatch: string | null = null
    server.use(
      http.put('*/api/v1/projects/:project_id/quotas', async ({ request }) => {
        capturedIfMatch = request.headers.get('if-match')
        const body = (await request.json()) as { items: unknown[] }
        return HttpResponse.json({ items: body.items, etag: '"quotas-next"' })
      }),
    )

    const wrapper = mount(SettingsQuotas, {
      props: { projectId: 'prj_billing', canEdit: true },
    })
    await flushPromises()

    expect(wrapper.get('[data-testid="quotas-note"]').text()).toContain('anti-gaming gates pass')
    expect(wrapper.get('[data-testid="quota-row-agent_session.claims_open"]').text()).toContain(
      'agent_session.claims_open',
    )

    await wrapper.get('[data-testid="quota-input-agent_session.claims_open"]').setValue(5)
    await wrapper.get('[data-testid="quotas-save"]').trigger('click')
    await flushPromises()

    expect(capturedIfMatch).toBeTruthy()
  })

  it('renders Brain spaces matrix with protected Lab rules read-only and saves editable spaces', async () => {
    seedAuth('person')
    const putSpy = vi.fn()
    server.use(
      http.put('*/api/v1/brain/spaces/:space_id', async ({ request }) => {
        putSpy(request.headers.get('if-match'))
        const body = (await request.json()) as Record<string, unknown>
        return HttpResponse.json({
          id: 'spc_discussions',
          project: { id: 'prj_billing', name: 'Billing' },
          name: 'Team discussions',
          protected: false,
          cap_mb: body.cap_mb ?? 1024,
          role_permissions: body.role_permissions,
          etag: '"spc-next"',
        })
      }),
    )

    const wrapper = mount(SettingsBrainSpaces, {
      props: { projectId: 'prj_billing', canEdit: true },
    })
    await flushPromises()

    expect(wrapper.get('[data-testid="space-spc_lab_rules-builder"]').text()).toBe('read 🔒')
    expect(wrapper.find('[data-testid="save-space-spc_lab_rules"]').exists()).toBe(false)

    await wrapper.get('[data-testid="save-space-spc_discussions"]').trigger('click')
    await flushPromises()
    expect(putSpy).toHaveBeenCalledTimes(1)
  })

  it('suppresses edit controls when canEdit is false (rule 15)', async () => {
    seedAuth('agent_session')
    const quotas = mount(SettingsQuotas, {
      props: { projectId: 'prj_billing', canEdit: false },
    })
    const spaces = mount(SettingsBrainSpaces, {
      props: { projectId: 'prj_billing', canEdit: false },
    })
    await flushPromises()

    expect(quotas.find('[data-testid="quotas-save"]').exists()).toBe(false)
    expect(spaces.find('[data-testid^="save-space-"]').exists()).toBe(false)
  })
})
