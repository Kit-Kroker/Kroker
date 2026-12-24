import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import FactoryView from './FactoryView.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2103 RED: the will-run aside (v14 §8.4; FR-AGD-007, AS-FAC-10). The
// checks before publishing and the effective yaml over the served values
// overlaid with the draft.

const server = useMswServer()

type Agent = components['schemas']['Agent']
type AgentConfig = components['schemas']['AgentConfig']

const field = (
  name: string,
  value: unknown,
  source: AgentConfig['fields'][number]['source'] = 'project',
  reset?: string,
) => ({ name, value, source, ...(reset ? { reset } : {}) })

const listAgent = agentStub()

function agentStub(): Agent {
  return {
    id: 'def_reviewer',
    name: 'Reviewer',
    scope: 'instance',
    template: 'reviewer',
    runtime: 'builtin',
    saved_by: 'usr_ann',
    saved_at: '2026-12-01T10:00:00Z',
    live: { version: 'av_2', moved_at: '2026-12-10T10:00:00Z' },
    draft: null,
  } as Agent
}

const configFor = (
  what: AgentConfig['what_will_run'],
  fields: AgentConfig['fields'],
): AgentConfig =>
  ({
    agent: 'def_reviewer',
    fields,
    rules: [],
    what_will_run: what,
  }) as AgentConfig

const HAPPY_FIELDS: AgentConfig['fields'] = [
  field('job', 'Review changes'),
  field('harness', 'kroker'),
  field('source', 'src_anthropic'),
  field('model', 'claude-sonnet-4'),
  field('budget', 2),
  field('files', 'read'),
  field('thinking', 'high'),
  field('prompt', `${'word '.repeat(132).trim()}`, 'agent'),
  field('banks', 'project only'),
  field('shell', 'allowlist'),
  field('validation_retries', 2),
  field('eval_cases', 3),
]

async function signIn() {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          {
            project: { id: 'prj_billing', name: 'Billing' },
            description: 'Billing',
            role: 'tech_lead',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
  const auth = useAuthStore()
  await auth.loadMe()
  auth.selectedProjectId = 'prj_billing'
  return auth
}

function mockReads(
  opts: {
    what: AgentConfig['what_will_run']
    fields?: AgentConfig['fields']
    draftChanges?: Array<{ field: string; value: unknown }>
  } = {},
) {
  server.use(
    http.get('*/api/v1/agents', () => HttpResponse.json({ items: [listAgent], next_cursor: null })),
    http.get('*/api/v1/agents/:id/config', () =>
      HttpResponse.json(configFor(opts.what, opts.fields ?? HAPPY_FIELDS)),
    ),
    http.get('*/api/v1/agents/:id/draft', () =>
      HttpResponse.json({
        base_version: 'av_2',
        scope: 'project',
        changes: opts.draftChanges ?? [],
        etag: '"ad-1"',
      }),
    ),
    http.get('*/api/v1/agents/:id/versions', () =>
      HttpResponse.json({ items: [], next_cursor: null }),
    ),
  )
}

async function mountAt() {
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
  void router.push('/factory?tab=agents')
  await router.isReady()
  const w = mount(FactoryView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

describe('WhatWillRun (T2103)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the checks read their titles and details; none reads no block', async () => {
    await signIn()
    mockReads({
      what: ['same_family_as_dev', 'thin_prompt', 'no_budget'],
      fields: [...HAPPY_FIELDS.filter((f) => f.name !== 'prompt'), field('prompt', 'too short')],
    })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-check-same_family_as_dev"]').text()).toContain(
      'Same model family as dev',
    )
    expect(w.get('[data-testid="agent-check-same_family_as_dev"]').text().length).toBeGreaterThan(
      'Same model family as dev'.length,
    )
    expect(w.get('[data-testid="agent-check-thin_prompt"]').text()).toContain(
      'Thin prompt · 2 words',
    )
    expect(w.get('[data-testid="agent-check-no_budget"]').text()).toContain('No budget')

    mockReads({ what: [] })
    const { w: clean } = await mountAt()
    expect(clean.find('[data-testid="agent-check-same_family_as_dev"]').exists()).toBe(false)
    expect(clean.text()).not.toContain('Check before publishing')
  })

  it('the yaml pre reads the served values overlaid with the draft', async () => {
    await signIn()
    mockReads({
      what: [],
      draftChanges: [{ field: 'model', value: 'gpt-5' }],
    })
    const { w } = await mountAt()
    expect(w.get('[data-testid="agent-yaml"]').text()).toBe(
      [
        '# agents/reviewer/agent.yaml · effective in Billing',
        'kind: proposer',
        'model: src_anthropic:gpt-5',
        'thinking: high',
        'budget_usd: 2',
        'validation_retries: 2',
        'memory:',
        '  banks: project only',
        'access:',
        '  files: read',
        '  shell: allowlist',
        'instructions: instructions.md  # 132 words',
      ].join('\n'),
    )
  })
})
