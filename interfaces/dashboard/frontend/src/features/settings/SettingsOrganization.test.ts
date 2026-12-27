import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsOrganization from './SettingsOrganization.vue'

// T1909 RED: Settings → Organization (v14 §16.4; FR-ID-050..052, FR-X-018,
// AS-ID-15..18). The edition, what Enterprise adds, the never-paid line,
// the licence facts, and the licence activation for a licence manager only.

const server = useMswServer()

const ENTERPRISE = {
  edition: 'enterprise',
  features: { saml_sso: true, scim: true, budgets: false },
  limits: { seats: 40, projects: null },
  licence: {
    seats: 40,
    projects: null,
    expires_at: '2026-06-01T00:00:00Z',
    grace_until: null,
    read_only: false,
  },
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function seed(role: 'tech_lead' | 'owner' | 'developer' = 'tech_lead') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann' },
        projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role }],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
}

describe('SettingsOrganization', () => {
  it('community reads its edition, the adds, and the never-paid line', async () => {
    seed()
    server.use(
      http.get('*/api/v1/capabilities', () =>
        HttpResponse.json({
          edition: 'community',
          features: {},
          limits: { seats: null, projects: null },
          licence: null,
        }),
      ),
    )
    const auth = useAuthStore()
    await auth.loadMe()
    const w = mount(SettingsOrganization)
    await flushPromises()

    expect(w.get('[data-testid="settings-organization"]').exists()).toBe(true)
    expect(w.get('[data-testid="edition-label"]').text()).toBe('Community')
    const adds = w.get('[data-testid="enterprise-adds"]')
    expect(adds.text()).toContain('What Enterprise adds')
    const items = adds.findAll('li')
    expect(items).toHaveLength(9)
    expect(items[0].text()).toBe('Teams and business units, SAML SSO and SCIM provisioning')
    expect(items[8].text()).toBe('High availability and support with SLA')
    expect(w.get('[data-testid="never-paid"]').text()).toBe(
      'Agent safety and quality are never paid: containment, gates, the ADR-6 check, secret redaction, per-run credentials, benchmarks and shadow mode.',
    )
    expect(w.find('[data-testid="licence-facts"]').exists()).toBe(false)
  })

  it('enterprise reads the edition, the licence facts and the enabled features', async () => {
    seed()
    server.use(http.get('*/api/v1/capabilities', () => HttpResponse.json(ENTERPRISE as never)))
    const auth = useAuthStore()
    await auth.loadMe()
    const w = mount(SettingsOrganization)
    await flushPromises()

    expect(w.get('[data-testid="edition-label"]').text()).toBe('Enterprise')
    expect(w.find('[data-testid="enterprise-adds"]').exists()).toBe(false)
    const facts = w.get('[data-testid="licence-facts"]')
    expect(facts.text()).toContain('Seats 40')
    expect(facts.text()).toContain('Projects no limit')
    expect(facts.text()).toContain('Expires 2026-06-01')
    expect(facts.text()).not.toContain('Grace until')
    expect(facts.text()).toContain('saml_sso')
    expect(facts.text()).toContain('scim')
    expect(facts.text()).not.toContain('budgets')
    expect(w.get('[data-testid="never-paid"]').exists()).toBe(true)
  })

  it('grace until, read-only, and no licence stored', async () => {
    seed()
    server.use(
      http.get('*/api/v1/capabilities', () =>
        HttpResponse.json({
          ...ENTERPRISE,
          licence: { ...ENTERPRISE.licence, grace_until: '2026-07-01T00:00:00Z', read_only: true },
        }),
      ),
    )
    const auth = useAuthStore()
    await auth.loadMe()
    const w = mount(SettingsOrganization)
    await flushPromises()
    expect(w.get('[data-testid="licence-facts"]').text()).toContain('Grace until 2026-07-01')
    expect(w.get('[data-testid="licence-read-only"]').text()).toBe(
      'The licence is past its grace period: Enterprise settings are read-only. Running work does not stop.',
    )
    w.unmount()

    setActivePinia(createPinia())
    server.use(
      http.get('*/api/v1/capabilities', () => HttpResponse.json({ ...ENTERPRISE, licence: null })),
    )
    const none = mount(SettingsOrganization)
    await flushPromises()
    expect(none.get('[data-testid="licence-facts"]').text()).toContain('No licence stored')
    none.unmount()
  })

  it('a failed read answers its error and nothing else', async () => {
    seed()
    server.use(
      http.get('*/api/v1/capabilities', () =>
        HttpResponse.json({ detail: 'down' }, { status: 500 }),
      ),
    )
    const auth = useAuthStore()
    await auth.loadMe()
    const w = mount(SettingsOrganization)
    await flushPromises()
    expect(w.get('[data-testid="organization-error"]').text()).toBe(
      'The edition could not be read.',
    )
    expect(w.find('[data-testid="edition-label"]').exists()).toBe(false)
    expect(w.find('[data-testid="enterprise-adds"]').exists()).toBe(false)
  })

  it('a licence manager activates: success clears and toasts; failure keeps the text', async () => {
    seed('owner')
    server.use(
      http.get('*/api/v1/capabilities', () => HttpResponse.json({ ...ENTERPRISE, licence: null })),
    )
    const auth = useAuthStore()
    await auth.loadMe()
    const ui = useUiStore()
    const puts: Array<{ body: string }> = []
    server.use(
      http.put('*/api/v1/license', async ({ request }) => {
        const body = await request.text()
        puts.push({ body })
        return HttpResponse.json(ENTERPRISE.licence)
      }),
    )
    const w = mount(SettingsOrganization)
    await flushPromises()

    const box = w.get('[data-testid="license-upload-box"]')
    const input = box.get('[data-testid="license-input"]')
    const submit = box.get('[data-testid="license-submit"]')
    expect(submit.text()).toBe('Activate licence')
    expect((submit.element as HTMLButtonElement).disabled).toBe(true) // blank

    await input.setValue('LICENCE-KEY-123')
    expect((submit.element as HTMLButtonElement).disabled).toBe(false)
    await submit.trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].body).toBe('LICENCE-KEY-123')
    expect(ui.toasts.at(-1)?.msg).toBe('Licence activated · capabilities updated')
    expect((input.element as HTMLTextAreaElement).value).toBe('')

    server.use(
      http.put('*/api/v1/license', () =>
        HttpResponse.json({ detail: 'The key is not valid.' }, { status: 422 }),
      ),
    )
    await input.setValue('LICENCE-KEY-BAD')
    await submit.trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('The key is not valid.')
    expect((input.element as HTMLTextAreaElement).value).toBe('LICENCE-KEY-BAD')
  })

  it('a non-manager person and an agent see no upload box; no disabled controls anywhere', async () => {
    seed('developer')
    server.use(http.get('*/api/v1/capabilities', () => HttpResponse.json(ENTERPRISE as never)))
    const auth = useAuthStore()
    await auth.loadMe()
    const w = mount(SettingsOrganization)
    await flushPromises()
    expect(w.find('[data-testid="license-upload-box"]').exists()).toBe(false)
    expect(w.findAll('button[disabled]').length).toBe(0) // AS-ID-15
    w.unmount()

    seed('owner')
    server.use(
      http.get('*/me', () =>
        HttpResponse.json({
          principal: { id: 'ses_agent', kind: 'agent_session', display_name: 'Agent' },
          projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'owner' }],
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
      http.get('*/api/v1/capabilities', () => HttpResponse.json(ENTERPRISE as never)),
    )
    const agent = mount(SettingsOrganization)
    const auth2 = useAuthStore()
    await auth2.loadMe()
    await flushPromises()
    expect(agent.find('[data-testid="license-upload-box"]').exists()).toBe(false)
    agent.unmount()
  })
})
