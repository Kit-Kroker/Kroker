import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import SettingsModelRouting from './SettingsModelRouting.vue'

// T1908 RED: the model routing table (v14 §16.4; FR-CON-012; ADR-6;
// P:1046-1064). One row per role — model, source, fallback, the ADR-6
// check with its one-click fix — written back as the whole set minus the
// changed entry.

const server = useMswServer()

async function seed(
  role: 'owner' | 'developer' = 'owner',
  kind: 'person' | 'agent_session' = 'person',
) {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: {
          id: kind === 'agent_session' ? 'ses_agent' : 'usr_dana',
          kind,
          display_name: 'Dana',
        },
        projects: [
          { project: { id: 'prj_billing', name: 'Billing' }, description: 'Billing', role },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  await useAuthStore().loadMe()
}

const ROUTING = {
  items: [
    { role: 'developer', model: 'glm-5.3-air', source: 'src_zai' },
    { role: 'reviewer', model: 'glm-5.3-air', source: 'src_zai' },
    { role: 'qa', model: 'glm-5.3', source: 'src_zai' },
    { role: 'architect', model: 'claude-sonnet', source: 'src_plan', fallback: 'glm-5.3' },
  ],
  check: {
    ok: false,
    findings: [
      {
        role: 'reviewer',
        detail: 'reviewer shares weights with developer',
        fix: { model: 'glm-5.3', source: 'src_zai' },
      },
    ],
  },
  etag: '"rt-1"',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockRouting(over: { routing?: unknown } = {}) {
  let reads = 0
  server.use(
    http.get('*/api/v1/models/routing', ({ request }) => {
      reads += 1
      void new URL(request.url).searchParams.get('project')
      return over.routing === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.routing ?? ROUTING) as never)
    }),
  )
  return { readsOf: () => reads }
}

describe('SettingsModelRouting', () => {
  it('the heading names the project; the table reads role, model, source, fallback', async () => {
    await seed('owner')
    mockRouting()
    const w = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    expect(w.text()).toContain('Routing · Billing')
    expect(w.text()).toContain(
      'which model answers for each role · reviewer and qa must not share weights with dev (ADR-6)',
    )
    const table = w.get('[data-testid="routing-table"]')
    for (const cell of ['Role', 'Model', 'Source', 'Fallback', 'Check']) {
      expect(table.text()).toContain(cell)
    }
    const dev = w.get('[data-testid="route-developer"]')
    expect(dev.text()).toContain('developer')
    expect(dev.text()).toContain('glm-5.3-air')
    expect(dev.text()).toContain('src_zai')
    expect(dev.get('[data-testid="route-check-developer"]').text()).toBe('')

    const architect = w.get('[data-testid="route-architect"]')
    expect(architect.text()).toContain('glm-5.3') // the fallback, as sent
  })

  it('a finding reads ✕ with its fix; reviewer/qa passing read their check', async () => {
    await seed('owner')
    mockRouting()
    const w = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    const reviewerCheck = w.get('[data-testid="route-check-reviewer"]')
    expect(reviewerCheck.text()).toContain('✕ reviewer shares weights with developer')
    const fix = reviewerCheck.get('[data-testid="route-fix-reviewer"]')
    expect(fix.text()).toBe('Use glm-5.3 via src_zai')

    const qa = w.get('[data-testid="route-qa"]')
    expect(qa.get('[data-testid="route-check-qa"]').text()).toBe('✓ passes ADR-6')
  })

  it('the fix writes the whole set with only that role replaced', async () => {
    await seed('owner')
    mockRouting()
    const ui = useUiStore()
    const w = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()

    const puts: Array<{ ifMatch: string | null; body: unknown; url: string }> = []
    server.use(
      http.put('*/api/v1/models/routing', async ({ request }) => {
        puts.push({
          ifMatch: request.headers.get('If-Match'),
          body: await request.json(),
          url: String(new URL(request.url)),
        })
        return HttpResponse.json({ ...ROUTING, check: { ok: true, findings: [] }, etag: '"rt-2"' })
      }),
    )
    await w.get('[data-testid="route-fix-reviewer"]').trigger('click')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"rt-1"')
    expect(puts[0].url).toContain('project=prj_billing')
    expect(puts[0].body).toEqual({
      items: [
        { role: 'developer', model: 'glm-5.3-air', source: 'src_zai' },
        { role: 'reviewer', model: 'glm-5.3', source: 'src_zai' },
        { role: 'qa', model: 'glm-5.3', source: 'src_zai' },
        { role: 'architect', model: 'claude-sonnet', source: 'src_plan', fallback: 'glm-5.3' },
      ],
    })
    expect(ui.toasts.at(-1)?.msg).toBe('reviewer now answers on glm-5.3')

    w.unmount()
    mockRouting()
    const second = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    server.use(http.put('*/api/v1/models/routing', () => HttpResponse.error()))
    await second.get('[data-testid="route-fix-reviewer"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not change the routing')
    second.unmount()
  })

  it('a non-manager and an agent read without fix buttons', async () => {
    await seed('developer')
    mockRouting()
    const w = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(w.get('[data-testid="route-check-reviewer"]').text()).toContain('✕')
    expect(w.find('[data-testid="route-fix-reviewer"]').exists()).toBe(false)
    w.unmount()

    await seed('owner', 'agent_session')
    mockRouting()
    const agent = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await flushPromises()
    expect(agent.find('[data-testid="route-fix-reviewer"]').exists()).toBe(false)
    agent.unmount()
  })

  it('a late answer for a previous project never replaces the current one', async () => {
    await seed('owner')
    let slowAnswered = false
    server.use(
      http.get('*/api/v1/models/routing', async ({ request }) => {
        if (new URL(request.url).searchParams.get('project') === 'prj_billing') {
          await new Promise((r) => setTimeout(r, 60))
          slowAnswered = true
          return HttpResponse.json(ROUTING as never)
        }
        return HttpResponse.json({
          items: [{ role: 'ops_role', model: 'ops-model', source: 'src_ops' }],
          check: { ok: true, findings: [] },
          etag: '"rt-ops"',
        })
      }),
    )
    const w = mount(SettingsModelRouting, {
      props: { projectId: 'prj_billing', projectName: 'Billing' },
    })
    await w.setProps({ projectId: 'prj_ops', projectName: 'Ops' })
    await new Promise((r) => setTimeout(r, 120))
    await flushPromises()
    expect(slowAnswered).toBe(true)
    expect(w.find('[data-testid="route-developer"]').exists()).toBe(false)
    expect(w.find('[data-testid="route-ops_role"]').exists()).toBe(true)
  })
})
