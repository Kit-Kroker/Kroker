import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import AddProviderModal from './AddProviderModal.vue'
import SettingsBudgets from './SettingsBudgets.vue'
import SettingsModelRouting from './SettingsModelRouting.vue'
import SettingsModelsKeys from './SettingsModelsKeys.vue'

// T1908 RED: Settings → Models and keys (v14 §§13.2, 16.4; FR-CON-010..013,
// FR-X-018; P:1031-1071, 2598-2623). The banner names the proxy model; the
// source cards read the masked credential and the spend; the add-provider
// modal stores the secret in the data plane and never sends it upstream.

const server = useMswServer()

const MODELS = {
  items: [
    {
      id: 'src_zai',
      kind: 'api_key',
      masked_credential: 'sk-…3f9a',
      models: ['glm-5.3', 'glm-5.3-air'],
      data_terms: 'Prompts are not retained.',
      spend_30d: { amount: 1873.4, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-02T09:00:00Z',
      projects: [
        { id: 'prj_billing', name: 'Billing' },
        { id: 'prj_ops', name: 'Ops' },
      ],
    },
    {
      id: 'src_plan',
      kind: 'coding_plan',
      models: ['claude-sonnet'],
      spend_30d: { amount: 240, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-05T09:00:00Z',
      projects: [],
    },
    {
      id: 'src_iam',
      kind: 'cloud_iam_role',
      models: ['bedrock/*'],
      spend_30d: { amount: 0, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-06T09:00:00Z',
      projects: [],
    },
  ],
  page: { next_cursor: null },
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function seed(role: 'owner' | 'developer' = 'owner') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          { project: { id: 'prj_billing', name: 'Billing' }, description: 'Billing', role },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
    http.get('*/api/v1/capabilities', () =>
      HttpResponse.json({
        edition: 'company',
        features: {},
        limits: { seats: null, projects: null },
        licence: null,
      }),
    ),
    http.post('*/api/v1/gateway-tokens', () =>
      HttpResponse.json({ access_token: 'gwt_test', expires_in: 300 }),
    ),
  )
}

function mockModels(over: { models?: unknown } = {}) {
  server.use(
    http.get('*/api/v1/models', () =>
      over.models === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.models ?? MODELS) as never),
    ),
  )
}

describe('SettingsModelsKeys', () => {
  it('the banner names the proxy model; the heading reads Sources', async () => {
    seed('owner')
    mockModels()
    const w = mount(SettingsModelsKeys, {
      props: { canManage: true, projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    expect(w.get('[data-testid="models-banner"]').text()).toContain(
      'Agents never see these credentials.',
    )
    expect(w.get('[data-testid="models-banner"]').text()).toContain(
      'Planned: today keys are worker environment variables.',
    )
    expect(w.text()).toContain('Sources')
    expect(w.get('[data-testid="add-provider-btn"]').exists()).toBe(true)
  })

  it('a source card reads its kind, credential, models, data terms, spend and setter', async () => {
    seed('owner')
    mockModels()
    const w = mount(SettingsModelsKeys, {
      props: { canManage: true, projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    const card = w.get('[data-testid="provider-card-src_zai"]')
    expect(card.text()).toContain('API key')
    expect(card.text()).toContain('sk-…3f9a')
    expect(card.text()).toContain('glm-5.3')
    expect(card.text()).toContain('Prompts are not retained.')
    expect(card.text()).toContain('$1,873.40')
    expect(card.text()).toContain('set by usr_ann_01 · 2 projects')
    const rotate = card.get('[data-testid="rotate-src_zai"]')
    expect((rotate.element as HTMLButtonElement).disabled).toBe(true)
    expect(rotate.attributes('title')).toBe(
      'Rotating needs the secret’s name, which the model source does not carry.',
    )

    // a coding plan carries its warning
    const plan = w.get('[data-testid="provider-card-src_plan"]')
    expect(plan.get('[data-testid="source-warning"]').text()).toContain('Subscription endpoint.')
    // a credential-less part reads not recorded
    expect(plan.text()).toContain('not recorded')
    // the iam card reads no stored secret and carries no rotate
    const iam = w.get('[data-testid="provider-card-src_iam"]')
    expect(iam.text()).toContain('Cloud IAM role · no stored secret')
    expect(iam.text()).toContain('no stored secret')
    expect(iam.find('[data-testid="rotate-src_iam"]').exists()).toBe(false)
  })

  it('the page continues with the routing and the budgets', async () => {
    seed('owner')
    mockModels()
    const w = mount(SettingsModelsKeys, {
      props: { canManage: true, projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    const order = w.findAll('[data-testid]').map((el) => el.attributes('data-testid'))
    expect(order.indexOf('routing-table')).toBeGreaterThan(order.indexOf('provider-card-src_zai'))
    expect(w.findComponent(SettingsModelRouting).exists()).toBe(true)
    expect(w.findComponent(SettingsBudgets).exists()).toBe(true)
  })

  it('a non-manager reads without add or rotate; a failed read errors', async () => {
    seed('developer')
    mockModels()
    const w = mount(SettingsModelsKeys, {
      props: { canManage: false, projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(w.find('[data-testid="add-provider-btn"]').exists()).toBe(false)
    expect(w.find('[data-testid="rotate-src_zai"]').exists()).toBe(false)
    w.unmount()

    seed('owner')
    mockModels({ models: 'fail' })
    const failed = mount(SettingsModelsKeys, {
      props: { canManage: true, projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(failed.get('[data-testid="sources-error"]').text()).toBe(
      'The model sources could not be loaded.',
    )
    failed.unmount()
  })
})

describe('AddProviderModal', () => {
  it('the four kinds segment with api_key pressed; the inputs and the note', async () => {
    seed('owner')
    const w = mount(AddProviderModal, {
      props: { open: true },
    })
    await flushPromises()

    const modal = w.get('[data-testid="add-provider-modal"]')
    expect(modal.text()).toContain('Add a model provider')
    const kinds = modal.findAll('[data-testid^="provider-kind-"]')
    expect(kinds.map((k) => k.attributes('data-testid'))).toEqual([
      'provider-kind-api_key',
      'provider-kind-coding_plan',
      'provider-kind-cloud_iam_role',
      'provider-kind-company_gateway',
    ])
    expect(kinds[0].attributes('aria-pressed')).toBe('true')
    expect(
      (modal.get('[data-testid="provider-secret-name"]').element as HTMLInputElement).value,
    ).toBe('company/model-key')
    expect(
      (modal.get('[data-testid="provider-secret-input"]').element as HTMLInputElement).type,
    ).toBe('password')
    expect(modal.get('[data-testid="provider-note"]').text()).toBe(
      'Use a project key with a spend limit on the provider side. It is stored in the data plane only and shown masked.',
    )
    expect(modal.text()).toContain('Owners only')
    // Save disabled while the models are empty
    expect(
      (modal.get('[data-testid="submit-provider-btn"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
  })

  it('the iam kind hides the secret inputs and reads its own note', async () => {
    seed('owner')
    const w = mount(AddProviderModal, { props: { open: true } })
    await flushPromises()
    await w.get('[data-testid="provider-kind-cloud_iam_role"]').trigger('click')
    expect(w.get('[data-testid="provider-kind-cloud_iam_role"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(w.find('[data-testid="provider-secret-name"]').exists()).toBe(false)
    expect(w.find('[data-testid="provider-secret-input"]').exists()).toBe(false)
    expect(w.get('[data-testid="provider-note"]').text()).toBe(
      'Best option: nothing secret is stored. Kroker assumes the role per run and your cloud keeps the data and the bill.',
    )
  })

  it('save stores the secret in the data plane, posts the reference, and clears the value', async () => {
    seed('owner')
    const w = mount(AddProviderModal, { props: { open: true } })
    await flushPromises()

    const puts: Array<{ url: string; body: unknown }> = []
    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      // the contract URL-encodes the canonical name in the path segment
      http.put('*/data/v1/secrets/:name', async ({ request }) => {
        puts.push({ url: String(request.url), body: await request.json() })
        return HttpResponse.json({ stored: true })
      }),
      http.post('*/api/v1/models/providers', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json({ id: 'src_new' }, { status: 201 })
      }),
    )
    const modal = w.get('[data-testid="add-provider-modal"]')
    await modal.get('[data-testid="provider-models"]').setValue('glm-5.3, glm-5.3-air')
    await modal.get('[data-testid="provider-secret-input"]').setValue('sk-super-secret-value')
    await modal.get('form').trigger('submit')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].url).toContain('/secrets/company%2Fmodel-key')
    expect(puts[0].body).toEqual({ value: 'sk-super-secret-value' })
    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({
      kind: 'api_key',
      secret_ref: 'secret:company/model-key',
      models: ['glm-5.3', 'glm-5.3-air'],
    })
    expect(JSON.stringify(posts[0].body)).not.toContain('sk-super-secret-value')
    // the value is cleared from the field after success
    expect(
      (modal.get('[data-testid="provider-secret-input"]').element as HTMLInputElement).value,
    ).toBe('')
  })

  it('a failed secret store toasts and keeps the dialog; a failed provider post does too', async () => {
    seed('owner')
    const ui = useUiStore()
    const w = mount(AddProviderModal, { props: { open: true } })
    await flushPromises()
    server.use(
      http.put('*/data/v1/secrets/:name', () =>
        HttpResponse.json({ detail: 'vault refused' }, { status: 500 }),
      ),
    )
    const modal = w.get('[data-testid="add-provider-modal"]')
    await modal.get('[data-testid="provider-models"]').setValue('glm-5.3')
    await modal.get('[data-testid="provider-secret-input"]').setValue('sk-x')
    await modal.get('form').trigger('submit')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('vault refused')
    expect(w.find('[data-testid="add-provider-modal"]').exists()).toBe(true)

    server.use(
      http.put('*/data/v1/secrets/:name', () => HttpResponse.json({ stored: true })),
      http.post('*/api/v1/models/providers', () =>
        HttpResponse.json({ detail: 'no' }, { status: 500 }),
      ),
    )
    await modal.get('form').trigger('submit')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('no')
    expect(w.find('[data-testid="add-provider-modal"]').exists()).toBe(true)
  })
})
