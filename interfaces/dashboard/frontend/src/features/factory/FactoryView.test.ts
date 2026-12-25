import { describe, expect, it, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useCapabilitiesStore } from '../../app/capabilities.store'
import { useShellStore } from '../../app/shell.store'
import FactoryView from './FactoryView.vue'
import type { components } from '../../api/generated/control-plane/schema'

type Capabilities = components['schemas']['Capabilities']

const server = useMswServer()

function makeRouter(initial = '/factory') {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/factory', component: FactoryView },
      { path: '/graphs', component: { template: '<div />' } },
      { path: '/graphs/:sha', component: { template: '<div />' } },
      { path: '/compare', component: { template: '<div />' } },
      { path: '/interfaces', component: { template: '<div />' } },
    ],
  })
  void router.push(initial)
  return router
}

async function signInAs(kind: 'person' | 'agent_session') {
  const auth = useAuthStore()
  if (kind === 'agent_session') {
    server.use(
      http.get('*/me', () =>
        HttpResponse.json({
          principal: { id: 'ses_test', kind: 'agent_session', display_name: 'Agent Session' },
          projects: [{ project: { id: 'prj_billing', name: 'Billing' }, role: 'developer' }],
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
    )
  }
  await auth.loadMe()
}

describe('FactoryView', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('renders pipeline phases, draft strip, and step remove refusal on fixed/required steps', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=pipeline')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="factory-pipeline-tab"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-understand"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-design"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-build"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="phase-ship"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="pipeline-change-strip"]').text()).toContain('Draft')

    await wrapper.get('[data-testid="step-architecture"]').trigger('click')
    await wrapper.get('[data-testid="step-remove-btn"]').trigger('click')
    expect(wrapper.find('[data-testid="step-remove-error"]').text()).toContain(
      'Plan needs its output',
    )
  })

  it('the Detailed button opens the shipped graph of the selected pipeline', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=pipeline')
    await router.isReady()
    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    // the msw fixtures line up: pipeline "standard", shipped graph "standard"
    await wrapper.get('[data-testid="pipeline-detailed-btn"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe(
      '/graphs/sha256:1fd0e23442812955b507972ef32561cdd71a33063e1e6535497293a5b98d5f67',
    )
    expect(router.currentRoute.value.query.from).toBe('factory')
  })

  it('with no shipped graph of the pipeline’s name it lands on the graphs list', async () => {
    await signInAs('person')
    server.use(
      http.get('*/api/v1/graphs/shipped', () =>
        HttpResponse.json({
          graphs: [{ name: 'unrelated', sha: 'sha256:abc', nodes: 1, gates: 0, edges: 0 }],
          checks: [],
          sections: [],
        }),
      ),
    )
    const router = makeRouter('/factory?tab=pipeline')
    await router.isReady()
    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    await wrapper.get('[data-testid="pipeline-detailed-btn"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/graphs')
    expect(router.currentRoute.value.query.from).toBe('factory')
  })

  it('the pipeline query selects the listed pipeline (T1901)', async () => {
    await signInAs('person')
    // The mock draft is def_standard's whatever id is asked for: none is open here.
    server.use(http.get('*/pipelines/:id/draft', () => new HttpResponse(null, { status: 404 })))
    const router = makeRouter('/factory?tab=pipeline&pipeline=def_code_only')
    await router.isReady()
    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    const picked = wrapper.get('[data-testid="pipeline-option-def_code_only"]')
    expect(picked.attributes('aria-checked')).toBe('true')
    expect(picked.text()).toBe('code-only')
    // code-only has no design stage
    expect(wrapper.find('[data-testid="phase-design"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="phase-build"]').exists()).toBe(true)
  })

  it('renders the Agents tab as three columns with its field rows', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=agents')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="factory-agents-tab"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="agents-list"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="agent-detail"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="agent-will-run"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="agent-fields"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="agent-item-def_reviewer"]').exists()).toBe(true)
  })

  it('renders Harnesses tab with containment status', async () => {
    await signInAs('person')
    const router = makeRouter('/factory?tab=harnesses')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="harnesses-table"]').text()).toContain(
      'Refused under strict containment',
    )
  })

  it('suppresses mutating/judging controls for agent principals (Rule 15)', async () => {
    await signInAs('agent_session')
    const router = makeRouter('/factory?tab=pipeline')
    await router.isReady()

    const wrapper = mount(FactoryView, {
      global: { plugins: [router] },
    })
    await flushPromises()

    expect(wrapper.find('[data-testid="new-pipeline-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="draft-publish-btn"]').exists()).toBe(false)
    expect(wrapper.find('[data-testid="step-remove-btn"]').exists()).toBe(false)
  })
})

describe('FactoryView frame (T2101)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  async function signInWith(
    projects: Array<{ id: string; name: string; role: 'developer' | 'viewer' }>,
  ) {
    server.use(
      http.get('*/me', () =>
        HttpResponse.json({
          principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
          projects: projects.map((p) => ({
            project: { id: p.id, name: p.name },
            description: p.name,
            role: p.role,
          })),
          preferences: { theme: 'dark', pinned_threads: [] },
        }),
      ),
    )
    const auth = useAuthStore()
    await auth.loadMe()
    return auth
  }

  function seedStores(companyName: string, edition: 'community' | 'enterprise') {
    useShellStore().companyName = companyName
    const caps = useCapabilitiesStore()
    caps.capabilities = { edition, features: {}, limits: {}, licence: null } as Capabilities
  }

  async function mountAt(path = '/factory') {
    const router = makeRouter(path)
    await router.isReady()
    const w = mount(FactoryView, { global: { plugins: [router] } })
    await flushPromises()
    return { w, router }
  }

  it('the frame reads h1, the lede and the scope switch, defaulting to the project', async () => {
    seedStores('Acme', 'community')
    await signInWith([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    const { w } = await mountAt()

    expect(w.get('h1').text()).toBe('Factory')
    expect(w.get('[data-testid="factory-lede"]').text()).toBe(
      'How work gets done in Billing: the pipeline work follows and the agents that do each step.',
    )
    expect(w.text()).toContain('Configuring')
    const project = w.get('[data-testid="scope-project"]')
    expect(project.text()).toBe('Billing · project')
    expect(project.attributes('aria-checked')).toBe('true')
    const instance = w.get('[data-testid="scope-instance"]')
    expect(instance.text()).toBe('Acme · instance')
    expect(instance.attributes('aria-checked')).toBe('false')

    const links = w.findAll('a').map((a) => a.attributes('href'))
    expect(links).toContain('/graphs')
    expect(links).toContain('/compare')
    expect(links).toContain('/interfaces')
  })

  it('instance scope renames the lede after the company; enterprise reads · company', async () => {
    seedStores('Acme', 'community')
    await signInWith([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    const { w } = await mountAt()
    await w.get('[data-testid="scope-instance"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="factory-lede"]').text()).toBe(
      'How work gets done in Acme: the pipeline work follows and the agents that do each step.',
    )
    expect(w.get('[data-testid="scope-instance"]').attributes('aria-checked')).toBe('true')
    expect(w.get('[data-testid="scope-project"]').attributes('aria-checked')).toBe('false')

    seedStores('Acme', 'enterprise')
    const { w: enterprise } = await mountAt()
    expect(enterprise.get('[data-testid="scope-instance"]').text()).toBe('Acme · company')
    expect(enterprise.get('[data-testid="scope-project"]').text()).toBe('Billing · project')
  })

  it('a caller with no project hides the project scope and presses the instance', async () => {
    seedStores('', 'community')
    await signInWith([])
    const { w } = await mountAt()
    expect(w.find('[data-testid="scope-project"]').exists()).toBe(false)
    const instance = w.get('[data-testid="scope-instance"]')
    expect(instance.text()).toBe('Instance')
    expect(instance.attributes('aria-checked')).toBe('true')
    expect(w.get('[data-testid="factory-lede"]').text()).toBe(
      'How work gets done in this instance: the pipeline work follows and the agents that do each step.',
    )
  })

  it('the four tabs carry counts; connected-agents filters to the selected project', async () => {
    seedStores('Acme', 'community')
    const auth = await signInWith([
      { id: 'prj_billing', name: 'Billing', role: 'developer' },
      { id: 'prj_atlas', name: 'Atlas', role: 'developer' },
    ])
    auth.selectedProjectId = 'prj_billing'
    server.use(
      http.get('*/api/v1/pipelines', () =>
        HttpResponse.json({
          items: [
            { id: 'def_a', name: 'a', stages: [] },
            { id: 'def_b', name: 'b', stages: [] },
          ],
          next_cursor: null,
        }),
      ),
      http.get('*/api/v1/agents', () =>
        HttpResponse.json({ items: [{ id: 'agt_1' }, { id: 'agt_2' }], next_cursor: null }),
      ),
      http.get('*/api/v1/agent-connections', () =>
        HttpResponse.json({
          items: [
            { id: 'ses_1', project: { id: 'prj_billing' } },
            { id: 'ses_2', project: { id: 'prj_atlas' } },
            { id: 'ses_3', project: { id: 'prj_atlas' } },
          ],
          page: { next_cursor: null },
        }),
      ),
      http.get('*/api/v1/harnesses', () =>
        HttpResponse.json({ items: [{ id: 'hrn_1' }], next_cursor: null }),
      ),
    )
    const { w } = await mountAt()
    expect(w.get('[data-testid="factory-count-pipeline"]').text()).toBe('2')
    expect(w.get('[data-testid="factory-count-agents"]').text()).toBe('2')
    expect(w.get('[data-testid="factory-count-connected-agents"]').text()).toBe('1')
    expect(w.get('[data-testid="factory-count-harnesses"]').text()).toBe('1')
  })

  it('a failed read leaves its count off; the others stay', async () => {
    seedStores('Acme', 'community')
    await signInWith([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    server.use(
      http.get('*/api/v1/pipelines', () =>
        HttpResponse.json({ items: [{ id: 'def_a', name: 'a', stages: [] }], next_cursor: null }),
      ),
      http.get('*/api/v1/harnesses', () => HttpResponse.error()),
    )
    const { w } = await mountAt()
    expect(w.find('[data-testid="factory-count-harnesses"]').exists()).toBe(false)
    expect(w.get('[data-testid="factory-count-pipeline"]').text()).toBe('1')
  })

  it('counts re-read when the active tab changes', async () => {
    seedStores('Acme', 'community')
    await signInWith([{ id: 'prj_billing', name: 'Billing', role: 'developer' }])
    const hits: string[] = []
    server.use(
      http.get('*/api/v1/pipelines', ({ request }) => {
        hits.push(new URL(request.url).searchParams.get('scope') ?? 'none')
        return HttpResponse.json({ items: [], next_cursor: null })
      }),
    )
    const { w } = await mountAt()
    const before = hits.length
    await w.get('[data-testid="factory-tab-agents"]').trigger('click')
    await flushPromises()
    expect(hits.length).toBeGreaterThan(before)
  })

  it('the harnesses count lists the installed rows and re-reads after an install', async () => {
    seedStores('Acme', 'community')
    await signInWith([{ id: 'prj_billing', name: 'Billing', role: 'owner' }])
    const harness = (over: Record<string, unknown> & { id: string; name: string }) => ({
      detail: { version: '1.0.0', pinned: false, rule_layers: [] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
      used_by: [],
      benchmark: { adapter: true, verified_case: true },
      ...over,
    })
    let catalog = [
      harness({ id: 'hrn_claude', name: 'Claude Code' }),
      harness({ id: 'hrn_opencode', name: 'OpenCode' }),
      harness({
        id: 'hrn_cursor',
        name: 'Cursor',
        status: 'Refused under strict containment',
      }),
      harness({ id: 'hrn_codex', name: 'Codex CLI', status: 'registry' }),
      harness({ id: 'hrn_gemini', name: 'Gemini CLI', status: 'registry' }),
    ]
    const harnessHits: number[] = []
    server.use(
      http.get('*/api/v1/harnesses', () => {
        harnessHits.push(1)
        return HttpResponse.json({ items: catalog, next_cursor: null })
      }),
      http.post('*/api/v1/harnesses/:id/install', () => {
        catalog = catalog.map((h) => (h.id === 'hrn_codex' ? { ...h, status: 'installed' } : h))
        return HttpResponse.json(catalog.find((h) => h.id === 'hrn_codex'))
      }),
    )
    const { w } = await mountAt('/factory?tab=harnesses')
    expect(w.get('[data-testid="factory-count-harnesses"]').text()).toBe('3')

    await w.get('[data-testid="add-harness"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="install-harness-hrn_codex"]').trigger('click')
    await flushPromises()
    expect(harnessHits.length).toBeGreaterThan(1)
    expect(w.get('[data-testid="factory-count-harnesses"]').text()).toBe('4')
    expect(w.get('[data-testid="factory-harnesses-tab"]').exists()).toBe(true)
    const body = w.get('[data-testid="factory-harnesses-tab"]').element.parentElement
    expect(body?.classList.contains('tab-body')).toBe(true)
    expect(body?.classList.contains('is-padded')).toBe(false)
  })
})
