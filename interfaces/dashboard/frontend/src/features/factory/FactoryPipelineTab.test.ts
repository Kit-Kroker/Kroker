import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import FactoryView from './FactoryView.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T2101 RED: the Factory pipeline tab's top bar and change strips (v14 §7.2;
// FR-FAC-001..008, FR-FAC-010; P:1228-1261). The picker's option buttons, the
// new-pipeline modal, the draft strip's discard/measure/publish ladder and
// the live strip with its quiet history link. Phases, steps and the step
// panel stay T2102's.

const server = useMswServer()

type Pipeline = components['schemas']['Pipeline']
type PipelineDraft = components['schemas']['PipelineDraft']

const todayAt = (h: number, m: number) => {
  const d = new Date()
  d.setHours(h, m, 0, 0)
  return d.toISOString()
}

const pipeline = (over: Partial<Pipeline> & { id: string; name: string }): Pipeline =>
  ({
    scope: 'instance',
    live: { version: 'ver_2', moved_at: '2026-12-20T10:00:00Z' },
    stages: [
      { stage: 'understand', steps: [{ key: 'intake', who: 'coordinator', fixed: true }] },
      { stage: 'build', steps: [{ key: 'code', who: 'builder', fixed: true }] },
    ],
    last_change: null,
    ...over,
  }) as Pipeline

const STANDARD = pipeline({
  id: 'def_standard',
  name: 'default',
  usage: { runs: 61, completed_percent: 80 },
})
const RESEARCH = pipeline({ id: 'def_research', name: 'default-research' })
const CODE_ONLY = pipeline({ id: 'def_code_only', name: 'seeded' })

const draftFor = (id: string, over: Partial<PipelineDraft> = {}): PipelineDraft =>
  ({
    etag: '"d-1"',
    base_version: 'ver_2',
    change_count: 2,
    changes: {
      added_steps: [{ key: 'review_pack', stage: 'build', who: 'reviewer' }],
      steps_made_live: [],
      removed_steps: [],
      gate_policy_changes: [{ step: 'code', policy: 'never_asks' }],
    },
    definition: pipeline({ id, name: 'default' }),
    ...over,
  }) as PipelineDraft

const versionsOk = (savedBy = 'usr_ann_01') =>
  HttpResponse.json({
    items: [
      {
        id: 'ver_2',
        content_sha: 'sha256:abc',
        created_at: todayAt(9, 0),
        saved_by: savedBy,
        pipeline: pipeline({ id: 'def_standard', name: 'default' }),
        live: true,
      },
    ],
    next_cursor: null,
  })

const peopleOk = () =>
  HttpResponse.json({
    items: [
      {
        id: 'usr_ann_01',
        email: 'ann@kroker.io',
        display_name: 'Ann',
        title: 'Engineering manager',
        projects: [],
      },
    ],
    next_cursor: null,
  })

const problem = (detail: string, status: number) =>
  HttpResponse.json({ detail, title: 'internal' }, { status })

function makeRouter(initial = '/factory?tab=pipeline') {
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

async function signIn() {
  await useAuthStore().loadMe()
}

async function mountAt(path = '/factory?tab=pipeline') {
  const router = makeRouter(path)
  await router.isReady()
  const w = mount(FactoryView, { global: { plugins: [router] } })
  await flushPromises()
  return { w, router }
}

function mockHappy(opts: { list?: Pipeline[]; withDraft?: boolean } = {}) {
  const list = opts.list ?? [STANDARD, RESEARCH, CODE_ONLY]
  server.use(
    http.get('*/api/v1/pipelines', () => HttpResponse.json({ items: list, next_cursor: null })),
    http.get('*/api/v1/pipelines/:id/draft', () =>
      opts.withDraft === false
        ? new HttpResponse(null, { status: 404 })
        : HttpResponse.json(draftFor('def_standard')),
    ),
    http.get('*/api/v1/pipelines/:id/versions', () => versionsOk()),
    http.get('*/api/v1/people', () => peopleOk()),
  )
}

describe('FactoryPipelineTab (T2101)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the list read carries no scope in project scope and scope=instance in instance scope', async () => {
    await signIn()
    const hits: Array<string | null> = []
    server.use(
      http.get('*/api/v1/pipelines', ({ request }) => {
        hits.push(new URL(request.url).searchParams.get('scope'))
        return HttpResponse.json({ items: [STANDARD], next_cursor: null })
      }),
    )
    const { w } = await mountAt()
    expect(hits.length).toBeGreaterThan(0)
    expect(hits.every((scope) => scope === null)).toBe(true)

    const before = hits.length
    await w.get('[data-testid="scope-instance"]').trigger('click')
    await flushPromises()
    expect(hits.length).toBeGreaterThan(before)
    expect(hits.slice(before).every((scope) => scope === 'instance')).toBe(true)
  })

  it('changing scope re-reads and drops a selection the new scope does not list', async () => {
    await signIn()
    server.use(
      http.get('*/api/v1/pipelines', ({ request }) => {
        const scope = new URL(request.url).searchParams.get('scope')
        const items = scope === 'instance' ? [CODE_ONLY] : [STANDARD, RESEARCH]
        return HttpResponse.json({ items, next_cursor: null })
      }),
    )
    const { w } = await mountAt()
    expect(w.get('[data-testid="pipeline-option-def_standard"]').attributes('aria-pressed')).toBe(
      'true',
    )
    await w.get('[data-testid="scope-instance"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="pipeline-option-def_standard"]').exists()).toBe(false)
    expect(w.get('[data-testid="pipeline-option-def_code_only"]').attributes('aria-pressed')).toBe(
      'true',
    )
  })

  it('the picker holds option buttons with the mapped labels and the usage line', async () => {
    await signIn()
    mockHappy()
    const { w } = await mountAt()

    expect(w.get('[data-testid="pipeline-option-def_standard"]').text()).toBe('Standard')
    expect(w.get('[data-testid="pipeline-option-def_research"]').text()).toBe('Research first')
    expect(w.get('[data-testid="pipeline-option-def_code_only"]').text()).toBe('Code only')
    expect(w.get('[data-testid="pipeline-usage"]').text()).toBe('61 runs · 80% completed')

    const simple = w.findAll('button').find((b) => b.text() === 'Simple')
    expect(simple?.attributes('aria-pressed')).toBe('true')
    expect(w.get('[data-testid="pipeline-detailed-btn"]').exists()).toBe(true)

    await w.get('[data-testid="pipeline-option-def_research"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="pipeline-option-def_research"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(w.get('[data-testid="pipeline-option-def_standard"]').attributes('aria-pressed')).toBe(
      'false',
    )
    expect(w.find('[data-testid="pipeline-usage"]').exists()).toBe(false)
  })

  it('the new-pipeline modal validates the name, posts once and selects the new draft', async () => {
    await signIn()
    const posts: Array<{ key: string | null; body: unknown }> = []
    mockHappy({ withDraft: false })
    server.use(
      http.post('*/api/v1/pipelines', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key'), body: await request.json() })
        return HttpResponse.json(pipeline({ id: 'def_my_pipe', name: 'my-pipe', live: null }), {
          status: 201,
        })
      }),
    )
    const ui = useUiStore()
    const { w } = await mountAt()

    await w.get('[data-testid="new-pipeline-btn"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-pipeline-modal"]').exists()).toBe(true)

    await w.get('[data-testid="new-pipeline-name"]').setValue('Bad Name')
    await w.get('[data-testid="create-pipeline-submit"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-pipeline-error"]').text()).toBe(
      'Use lowercase letters, digits, and hyphens only.',
    )
    expect(posts).toHaveLength(0)

    await w.get('[data-testid="new-pipeline-name"]').setValue('my-pipe')
    await w.get('[data-testid="create-pipeline-submit"]').trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({ name: 'my-pipe' })
    expect(w.get('[data-testid="pipeline-option-def_my_pipe"]').attributes('aria-pressed')).toBe(
      'true',
    )
    expect(ui.toasts.at(-1)?.msg).toBe('Pipeline "my-pipe" opened as a draft')
    expect(w.find('[data-testid="new-pipeline-modal"]').exists()).toBe(false)
  })

  it('the modal is a dialog that Escape closes without creating anything', async () => {
    await signIn()
    let posts = 0
    mockHappy({ withDraft: false })
    server.use(
      http.post('*/api/v1/pipelines', () => {
        posts += 1
        return problem('unexpected', 500)
      }),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="new-pipeline-btn"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-pipeline-modal"]').attributes('role')).toBe('dialog')

    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }))
    await flushPromises()
    expect(w.find('[data-testid="new-pipeline-modal"]').exists()).toBe(false)
    expect(posts).toBe(0)
    w.unmount()
  })

  it('a failed or rejected create shows the detail or the fallback and re-enables', async () => {
    await signIn()
    mockHappy({ withDraft: false })
    server.use(
      http.post('*/api/v1/pipelines', () => problem('a pipeline of that name exists', 422)),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="new-pipeline-btn"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="new-pipeline-name"]').setValue('default')
    await w.get('[data-testid="create-pipeline-submit"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="new-pipeline-error"]').text()).toContain(
      'a pipeline of that name exists',
    )
    expect(w.get('[data-testid="create-pipeline-submit"]').attributes('disabled')).toBeUndefined()

    server.use(http.post('*/api/v1/pipelines', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="new-pipeline-btn"]').trigger('click')
    await flushPromises()
    await rejected.get('[data-testid="new-pipeline-name"]').setValue('other-pipe')
    await rejected.get('[data-testid="create-pipeline-submit"]').trigger('click')
    await flushPromises()
    expect(rejected.get('[data-testid="new-pipeline-error"]').text()).toBe(
      'Could not create pipeline',
    )
    expect(
      rejected.get('[data-testid="create-pipeline-submit"]').attributes('disabled'),
    ).toBeUndefined()
  })

  it('the draft strip reads Draft, the change line and the three buttons', async () => {
    await signIn()
    mockHappy({ withDraft: true })
    const { w } = await mountAt()

    const strip = w.get('[data-testid="pipeline-change-strip"]')
    expect(strip.text()).toContain('Draft')
    expect(strip.text()).toContain(
      '2 unpublished changes: added review_pack · code gate → never asks',
    )
    expect(w.get('[data-testid="draft-discard-btn"]').exists()).toBe(true)
    expect(w.get('[data-testid="draft-measure-btn"]').exists()).toBe(true)
    expect(w.get('[data-testid="draft-publish-btn"]').exists()).toBe(true)
  })

  it('a draft that changes nothing reads as no draft', async () => {
    await signIn()
    mockHappy()
    server.use(
      http.get('*/api/v1/pipelines/:id/draft', () =>
        HttpResponse.json(
          draftFor('def_standard', {
            change_count: 0,
            changes: {
              added_steps: [],
              steps_made_live: [],
              removed_steps: [],
              gate_policy_changes: [],
            },
          }),
        ),
      ),
    )
    const { w } = await mountAt()
    expect(w.find('[data-testid="pipeline-change-strip"]').exists()).toBe(false)
    expect(w.get('[data-testid="pipeline-live-strip"]').exists()).toBe(true)
  })

  it('publishing unmeasured asks first; the confirm posts unmeasured or cancels', async () => {
    await signIn()
    const posts: Array<{ body: unknown; key: string | null }> = []
    mockHappy({ withDraft: true })
    server.use(
      http.get('*/api/v1/pipelines/:id/draft', () =>
        posts.length
          ? new HttpResponse(null, { status: 404 })
          : HttpResponse.json(draftFor('def_standard')),
      ),
      http.post('*/api/v1/pipelines/:id/publish', async ({ request }) => {
        posts.push({ body: await request.json(), key: request.headers.get('Idempotency-Key') })
        return HttpResponse.json({ id: 'ver_3' })
      }),
    )
    const { w } = await mountAt()

    await w.get('[data-testid="draft-publish-btn"]').trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(0)
    expect(w.get('[data-testid="publish-confirm"]').text()).toBe(
      'Not measured. Publish anyway? The audit records it.',
    )
    expect(w.get('[data-testid="publish-unmeasured-btn"]').exists()).toBe(true)
    expect(w.get('[data-testid="publish-cancel-btn"]').exists()).toBe(true)

    await w.get('[data-testid="publish-cancel-btn"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="publish-confirm"]').exists()).toBe(false)
    expect(posts).toHaveLength(0)

    await w.get('[data-testid="draft-publish-btn"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="publish-unmeasured-btn"]').trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(1)
    expect(posts[0].body).toEqual({ unmeasured: true })
    expect(posts[0].key).toBeTruthy()
    expect(w.find('[data-testid="pipeline-change-strip"]').exists()).toBe(false)
  })

  it('measure toasts its inbox line; the held measurement publishes directly and drops on change', async () => {
    await signIn()
    const measures: Array<{ key: string | null }> = []
    const posts: Array<{ body: unknown }> = []
    mockHappy({ withDraft: true })
    server.use(
      http.post('*/api/v1/pipelines/:id/draft/measure', ({ request }) => {
        measures.push({ key: request.headers.get('Idempotency-Key') })
        return HttpResponse.json({
          id: 'meas_1',
          pipeline: 'def_standard',
          baseline: 'ver_2',
          etag: '"d-1"',
          state: 'queued',
        })
      }),
      http.post('*/api/v1/pipelines/:id/publish', async ({ request }) => {
        posts.push({ body: await request.json() })
        return HttpResponse.json({ id: 'ver_3' })
      }),
    )
    const ui = useUiStore()
    const { w } = await mountAt()

    await w.get('[data-testid="draft-measure-btn"]').trigger('click')
    await flushPromises()
    expect(measures).toHaveLength(1)
    expect(measures[0].key).toBeTruthy()
    expect(ui.toasts.at(-1)?.msg).toBe('Measurement started · the result lands in your Inbox')

    await w.get('[data-testid="draft-publish-btn"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="publish-confirm"]').exists()).toBe(false)
    expect(posts).toEqual([{ body: { measurement_id: 'meas_1' } }])

    const { w: fresh } = await mountAt()
    await fresh.get('[data-testid="draft-measure-btn"]').trigger('click')
    await flushPromises()
    await fresh.get('[data-testid="pipeline-option-def_research"]').trigger('click')
    await flushPromises()
    await fresh.get('[data-testid="draft-publish-btn"]').trigger('click')
    await flushPromises()
    expect(fresh.get('[data-testid="publish-confirm"]').exists()).toBe(true)
  })

  it('discard sends If-Match and swaps to the live strip; a refusal toasts the detail', async () => {
    await signIn()
    const deletes: Array<string | null> = []
    mockHappy({ withDraft: true })
    server.use(
      http.get('*/api/v1/pipelines/:id/draft', () =>
        deletes.length
          ? new HttpResponse(null, { status: 404 })
          : HttpResponse.json(draftFor('def_standard')),
      ),
      http.delete('*/api/v1/pipelines/:id/draft', ({ request }) => {
        deletes.push(request.headers.get('If-Match'))
        return new HttpResponse(null, { status: 200 })
      }),
    )
    const { w } = await mountAt()
    await w.get('[data-testid="draft-discard-btn"]').trigger('click')
    await flushPromises()
    expect(deletes).toEqual(['"d-1"'])
    expect(w.find('[data-testid="pipeline-change-strip"]').exists()).toBe(false)
    expect(w.get('[data-testid="pipeline-live-strip"]').exists()).toBe(true)

    mockHappy({ withDraft: true })
    server.use(
      http.delete('*/api/v1/pipelines/:id/draft', () =>
        problem('the gateway refused the discard', 500),
      ),
    )
    const ui = useUiStore()
    const { w: refused } = await mountAt()
    await refused.get('[data-testid="draft-discard-btn"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the discard')
    expect(refused.get('[data-testid="pipeline-change-strip"]').exists()).toBe(true)
    expect(refused.get('[data-testid="draft-discard-btn"]').attributes('disabled')).toBeUndefined()
  })

  it('a refused or rejected measure toasts the detail or its fallback and re-enables', async () => {
    await signIn()
    mockHappy({ withDraft: true })
    server.use(
      http.post('*/api/v1/pipelines/:id/draft/measure', () =>
        problem('the gateway refused the measure', 500),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="draft-measure-btn"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the measure')
    expect(w.get('[data-testid="draft-measure-btn"]').attributes('disabled')).toBeUndefined()

    server.use(http.post('*/api/v1/pipelines/:id/draft/measure', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="draft-measure-btn"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not start the measurement')
    expect(rejected.get('[data-testid="draft-measure-btn"]').attributes('disabled')).toBeUndefined()
  })

  it('a refused publish toasts the detail; a rejected one reads the fallback', async () => {
    await signIn()
    mockHappy({ withDraft: true })
    server.use(
      http.post('*/api/v1/pipelines/:id/publish', () =>
        problem('the gateway refused the publish', 500),
      ),
    )
    const ui = useUiStore()
    const { w } = await mountAt()
    await w.get('[data-testid="draft-publish-btn"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="publish-unmeasured-btn"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('the gateway refused the publish')
    expect(w.get('[data-testid="draft-publish-btn"]').attributes('disabled')).toBeUndefined()

    server.use(http.post('*/api/v1/pipelines/:id/publish', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    await rejected.get('[data-testid="draft-publish-btn"]').trigger('click')
    await flushPromises()
    await rejected.get('[data-testid="publish-unmeasured-btn"]').trigger('click')
    await flushPromises()
    expect(ui.toasts.at(-1)?.msg).toBe('Could not publish draft')
    expect(rejected.get('[data-testid="draft-publish-btn"]').attributes('disabled')).toBeUndefined()
  })

  it('the live strip reads the last change with the saved-by name and a quiet history link', async () => {
    await signIn()
    const withChange = pipeline({
      id: 'def_standard',
      name: 'default',
      last_change: {
        version: 'ver_2',
        saved_at: todayAt(9, 30),
        measurement_state: 'finished',
      },
    })
    mockHappy({ list: [withChange, RESEARCH], withDraft: false })
    const { w, router } = await mountAt()

    const strip = w.get('[data-testid="pipeline-live-strip"]')
    expect(strip.text()).toContain('Last change')
    expect(strip.text()).toContain('version ver_2 saved by Ann')
    expect(strip.text()).toContain('today 09:30 · measurement finished')
    expect(w.get('[data-testid="pipeline-history-btn"]').text()).toBe('History →')

    await w.get('[data-testid="pipeline-history-btn"]').trigger('click')
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/graphs')
    expect(w.find('[data-testid="pipeline-history-panel"]').exists()).toBe(false)
  })

  it('no last change reads its quiet line; an unknown saver leaves the id', async () => {
    await signIn()
    mockHappy({ withDraft: false })
    const { w } = await mountAt()
    expect(w.get('[data-testid="pipeline-live-strip"]').text()).toContain('No changes yet')

    const withChange = pipeline({
      id: 'def_standard',
      name: 'default',
      last_change: { version: 'ver_2', saved_at: todayAt(9, 30) },
    })
    mockHappy({ list: [withChange], withDraft: false })
    server.use(http.get('*/api/v1/people', () => HttpResponse.error()))
    const { w: bare } = await mountAt()
    expect(bare.get('[data-testid="pipeline-live-strip"]').text()).toContain(
      'version ver_2 saved by usr_ann_01',
    )
  })

  it('a failed or rejected pipelines read shows pipelines-error and neither strip', async () => {
    await signIn()
    server.use(http.get('*/api/v1/pipelines', () => problem('down', 500)))
    const { w } = await mountAt()
    expect(w.get('[data-testid="pipelines-error"]').text()).toBe('Could not load pipelines')
    expect(w.find('[data-testid="pipeline-change-strip"]').exists()).toBe(false)
    expect(w.find('[data-testid="pipeline-live-strip"]').exists()).toBe(false)

    server.use(http.get('*/api/v1/pipelines', () => HttpResponse.error()))
    const { w: rejected } = await mountAt()
    expect(rejected.get('[data-testid="pipelines-error"]').text()).toBe('Could not load pipelines')
  })

  it('a failed draft read other than 404 shows draft-error and no last-change strip', async () => {
    await signIn()
    mockHappy({ withDraft: false })
    server.use(http.get('*/api/v1/pipelines/:id/draft', () => problem('down', 500)))
    const { w } = await mountAt()
    expect(w.get('[data-testid="draft-error"]').text()).toBe('Could not load the draft')
    expect(w.find('[data-testid="pipeline-live-strip"]').exists()).toBe(false)
    expect(w.find('[data-testid="pipeline-change-strip"]').exists()).toBe(false)
  })

  it('a late draft answer for a previous pipeline never lands', async () => {
    await signIn()
    server.use(
      http.get('*/api/v1/pipelines', () =>
        HttpResponse.json({
          items: [
            pipeline({ id: 'def_slow', name: 'slow_one' }),
            pipeline({ id: 'def_fast', name: 'fast_one' }),
          ],
          next_cursor: null,
        }),
      ),
      http.get('*/api/v1/pipelines/:id/draft', ({ request }) => {
        const id = new URL(request.url).pathname.split('/pipelines/')[1]?.split('/')[0]
        if (id === 'def_slow') {
          return new Promise((resolve) =>
            setTimeout(
              () =>
                resolve(
                  HttpResponse.json(
                    draftFor('def_slow', {
                      changes: {
                        added_steps: [{ key: 'zz_slow_step', stage: 'build', who: 'builder' }],
                        steps_made_live: [],
                        removed_steps: [],
                        gate_policy_changes: [],
                      },
                    }),
                  ),
                ),
              120,
            ),
          ) as never
        }
        return new HttpResponse(null, { status: 404 })
      }),
      http.get('*/api/v1/pipelines/:id/versions', () => versionsOk()),
      http.get('*/api/v1/people', () => peopleOk()),
    )
    const { w } = await mountAt()

    await w.get('[data-testid="pipeline-option-def_fast"]').trigger('click')
    await flushPromises()
    await new Promise((r) => setTimeout(r, 200))
    await flushPromises()

    expect(w.get('[data-testid="pipeline-live-strip"]').exists()).toBe(true)
    expect(w.find('[data-testid="pipeline-change-strip"]').exists()).toBe(false)
  })

  it('+ Add a step opens the builder for the stage; created adds the step to the draft', async () => {
    await signIn()
    mockHappy()
    const base = draftFor('def_standard').definition
    server.use(
      http.get('*/api/v1/agents', () =>
        HttpResponse.json({
          items: [
            {
              id: 'def_dev',
              name: 'dev',
              scope: 'instance',
              template: 'dev',
              runtime: 'harness',
              saved_by: 'usr_max',
              saved_at: '2026-12-01T10:00:00Z',
              live: null,
              draft: null,
            },
          ],
          next_cursor: null,
        }),
      ),
      http.get('*/api/v1/agents/:id/config', () =>
        HttpResponse.json({
          agent: 'def_dev',
          fields: [{ name: 'model', value: 'glm-5.3', source: 'project' }],
          rules: [],
          what_will_run: [],
        }),
      ),
      http.post('*/api/v1/agents', () =>
        HttpResponse.json(
          {
            id: 'agt_lint-shim',
            name: 'lint-shim',
            scope: 'project',
            template: 'reviewer',
            runtime: 'builtin',
            saved_by: 'usr_dana',
            saved_at: '2026-12-24T10:00:00Z',
            live: null,
            draft: { base_version: 'av_0', etag: '"an-1"' },
          },
          { status: 201 },
        ),
      ),
      http.patch('*/api/v1/agents/:id/draft', () =>
        HttpResponse.json({
          base_version: 'av_0',
          scope: 'project',
          changes: [],
          etag: '"an-2"',
        }),
      ),
      http.get('*/api/v1/models', () =>
        HttpResponse.json({
          items: [
            {
              id: 'src_anthropic',
              kind: 'api_key',
              models: ['claude-sonnet-4-6'],
              projects: [{ id: 'prj_billing', name: 'Billing' }],
              spend_30d: { amount: 1, currency: 'USD' },
              set_by: 'usr_ann',
              set_at: '2026-12-01T10:00:00Z',
            },
          ],
          page: { next_cursor: null },
        }),
      ),
      http.get('*/api/v1/harnesses', () => HttpResponse.json({ items: [], next_cursor: null })),
      http.patch('*/api/v1/pipelines/:id/draft', async ({ request }) => {
        pipelinePatches.push({
          body: await request.json(),
          ifMatch: request.headers.get('If-Match'),
        })
        return HttpResponse.json({
          etag: '"d-2"',
          base_version: 'ver_2',
          change_count: 1,
          changes: {
            added_steps: [{ key: 'lint-shim', stage: 'build', who: 'reviewer' }],
            steps_made_live: [],
            removed_steps: [],
            gate_policy_changes: [],
          },
          definition: {
            ...base,
            stages: base.stages.map((st) =>
              st.stage === 'build'
                ? {
                    ...st,
                    steps: [...st.steps, { key: 'lint-shim', who: 'reviewer', shadow: true }],
                  }
                : st,
            ),
          },
        })
      }),
    )
    const pipelinePatches: Array<{ body: unknown; ifMatch: string | null }> = []
    const { w } = await mountAt()

    await w.get('[data-testid="add-step-build"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="agent-builder-modal"]').exists()).toBe(true)
    expect(w.get('[data-testid="builder-title"]').text()).toBe('New step · Build, after Code')

    await w.get('[data-testid="builder-input"]').setValue('Check the lint findings')
    await w.get('[data-testid="builder-send"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="builder-name"]').setValue('lint-shim')
    await w.get('[data-testid="builder-primary"]').trigger('click')
    await flushPromises()

    expect(pipelinePatches).toHaveLength(1)
    expect(pipelinePatches[0].body).toEqual({
      added_steps: [{ key: 'lint-shim', stage: 'build', who: 'reviewer' }],
    })
    expect(pipelinePatches[0].ifMatch).toBe('"d-1"')
    expect(w.get('[data-testid="step-lint-shim"]').attributes('aria-pressed')).toBe('true')
  })
})
