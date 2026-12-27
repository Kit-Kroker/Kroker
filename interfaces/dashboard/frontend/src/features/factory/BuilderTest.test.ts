import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import AgentBuilderModal from './AgentBuilderModal.vue'

// T2105 RED: the test tab (v14 §10.5). The quiet intro, the save-first run
// button, the verdict rows and the failure line.

const server = useMswServer()

const AGENTS = [
  {
    id: 'def_reviewer',
    name: 'Reviewer',
    scope: 'instance',
    template: 'reviewer',
    runtime: 'builtin',
    saved_by: 'usr_ann',
    saved_at: '2026-12-01T10:00:00Z',
    live: { version: 'av_2', moved_at: '2026-12-10T10:00:00Z' },
    draft: null,
  },
  {
    id: 'def_dev',
    name: 'Dev',
    scope: 'instance',
    template: 'dev',
    runtime: 'harness',
    saved_by: 'usr_max',
    saved_at: '2026-12-01T10:00:00Z',
    live: { version: 'av_1', moved_at: '2026-12-10T10:00:00Z' },
    draft: null,
  },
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

function mockReads() {
  server.use(
    http.get('*/api/v1/agents', () => HttpResponse.json({ items: AGENTS, next_cursor: null })),
    http.get('*/api/v1/agents/:id/config', ({ request }) => {
      const id = new URL(request.url).pathname.split('/agents/')[1]?.split('/')[0]
      return HttpResponse.json({
        agent: id,
        fields: id === 'def_dev' ? [{ name: 'model', value: 'glm-5.3', source: 'project' }] : [],
        rules: [],
        what_will_run: [],
      })
    }),
    http.get('*/api/v1/harnesses', () => HttpResponse.json({ items: [], next_cursor: null })),
    http.get('*/api/v1/models', () =>
      HttpResponse.json({
        items: [
          {
            id: 'src_anthropic',
            kind: 'api_key',
            models: ['claude-sonnet-4-6'],
            projects: [{ id: 'prj_billing', name: 'Billing' }],
            spend_30d: { amount: 12, currency: 'USD' },
            set_by: 'usr_ann',
            set_at: '2026-12-01T10:00:00Z',
          },
        ],
        page: { next_cursor: null },
      }),
    ),
  )
}

async function mountModal() {
  const w = mount(AgentBuilderModal, {
    props: { open: true, mode: 'agent', projectId: 'prj_billing' },
  })
  await flushPromises()
  return w
}

describe('BuilderTest (T2105)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the test tab reads its intro, saves first, then runs and lists the verdicts', async () => {
    await signIn()
    mockReads()
    let posts = 0
    const runs: Array<{ key: string | null }> = []
    server.use(
      http.post('*/api/v1/agents', () => {
        posts += 1
        return HttpResponse.json(
          {
            id: 'agt_security-check',
            name: 'security-check',
            scope: 'project',
            template: 'reviewer',
            runtime: 'builtin',
            saved_by: 'usr_dana',
            saved_at: '2026-12-24T10:00:00Z',
            live: null,
            draft: { base_version: 'av_0', etag: '"an-1"' },
          } as never,
          { status: 201 },
        )
      }),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({
          base_version: 'av_0',
          scope: 'project',
          changes: [],
          etag: '"an-2"',
        }),
      ),
      http.post('*/api/v1/agents/:id/dry-run', ({ request }) => {
        runs.push({ key: request.headers.get('Idempotency-Key') })
        return HttpResponse.json({
          runs: [
            { run: 'run_1', verdict: 'same', detail: 'Flags the same finding the review caught.' },
            { run: 'run_2', verdict: 'better', detail: 'Catches the missing auth check.' },
            { run: 'run_3', verdict: 'worse', detail: 'Noises on the formatting pass.' },
            { run: 'run_4', verdict: 'diverged', detail: 'Went off script.' },
          ],
        })
      }),
    )
    const w = await mountModal()
    await w
      .get('[data-testid="builder-input"]')
      .setValue('Check every change for security problems')
    await w.get('[data-testid="builder-send"]').trigger('click')
    await flushPromises()

    await w.get('[data-testid="builder-tab-test"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-tab-test"]').attributes('aria-selected')).toBe('true')
    expect(w.text()).toContain(
      'Run the draft on recent runs of this project. Nothing is written and nobody is asked.',
    )
    expect(w.get('[data-testid="builder-test-run"]').text()).toBe(
      'Save agents/security-check/ and try on the last 5 runs',
    )

    await w.get('[data-testid="builder-test-run"]').trigger('click')
    await flushPromises()
    expect(posts).toBe(1)
    expect(runs).toHaveLength(1)
    expect(runs[0].key).toBeTruthy()
    expect(w.get('[data-testid="builder-test-run"]').text()).toBe('Try on the last 5 runs')

    const rows = w.findAll('[data-testid="builder-test-row"]').map((r) => r.text())
    expect(rows[0]).toContain('run_1')
    expect(rows[0]).toContain('Same')
    expect(rows[1]).toContain('Better')
    expect(rows[2]).toContain('Worse')
    expect(rows[3]).toContain('diverged')
    expect(rows[0]).toContain('Flags the same finding the review caught.')
  })

  it('a failed dry run reads the problem detail; a rejection reads the fallback', async () => {
    await signIn()
    mockReads()
    server.use(
      http.post('*/api/v1/agents', () =>
        HttpResponse.json(
          {
            id: 'agt_security-check',
            name: 'security-check',
            scope: 'project',
            template: 'reviewer',
            runtime: 'builtin',
            saved_by: 'usr_dana',
            saved_at: '2026-12-24T10:00:00Z',
            live: null,
            draft: { base_version: 'av_0', etag: '"an-1"' },
          } as never,
          { status: 201 },
        ),
      ),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({ base_version: 'av_0', scope: 'project', changes: [], etag: '"an-2"' }),
      ),
      http.post('*/api/v1/agents/:id/dry-run', () =>
        HttpResponse.json({ detail: 'the replay timed out', title: 'internal' }, { status: 500 }),
      ),
    )
    const w = await mountModal()
    await w
      .get('[data-testid="builder-input"]')
      .setValue('Check every change for security problems')
    await w.get('[data-testid="builder-send"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="builder-tab-test"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="builder-test-run"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="builder-error"]').text()).toContain('the replay timed out')

    server.use(http.post('*/api/v1/agents/:id/dry-run', () => HttpResponse.error()))
    const fresh = await mountModal()
    await fresh.get('[data-testid="builder-input"]').setValue('Check the diffs')
    await fresh.get('[data-testid="builder-send"]').trigger('click')
    await flushPromises()
    await fresh.get('[data-testid="builder-tab-test"]').trigger('click')
    await flushPromises()
    await fresh.get('[data-testid="builder-test-run"]').trigger('click')
    await flushPromises()
    expect(fresh.get('[data-testid="builder-error"]').text()).toBe('Could not run the draft')
  })
})
