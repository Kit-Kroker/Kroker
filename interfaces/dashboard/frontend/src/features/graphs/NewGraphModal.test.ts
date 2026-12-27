import { describe, expect, it, beforeEach } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import NewGraphModal from './NewGraphModal.vue'
import type { components } from '../../api/generated/control-plane/schema'

// T1901 RED: the New graph modal (v14 §5.4; FR-FAC-010; P:2494-2524). The
// ui Modal carries the dialog; the name lowercases as typed and Enter
// creates; the start options pick Blank or a copy; Create posts with an
// idempotency key and routes to the factory's pipeline tab.

type Pipeline = components['schemas']['Pipeline']

const server = useMswServer()

beforeEach(() => {
  setActivePinia(createPinia())
})

const PIPELINES = [
  { id: 'def_standard', name: 'standard', scope: 'instance', live: null, stages: [] },
  { id: 'def_solo', name: 'solo', scope: 'instance', live: null, stages: [] },
] as Pipeline[]

async function makeRouter(): Promise<Router> {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/graphs', component: { template: '<div />' } },
      { path: '/factory', component: { template: '<div />' } },
    ],
  })
  await router.push('/graphs')
  await router.isReady()
  return router
}

async function mountModal(open = true) {
  const router = await makeRouter()
  const w = mount(NewGraphModal, {
    props: { open, pipelines: PIPELINES },
    global: { plugins: [router] },
  })
  await flushPromises()
  return { w, router }
}

const noteOf = (w: Awaited<ReturnType<typeof mountModal>>['w']) =>
  w.get('[data-testid="new-graph-note"]').text()

describe('NewGraphModal', () => {
  it('the dialog opens with the name field, the note and the start options', async () => {
    const { w } = await mountModal()
    expect(w.get('[data-testid="new-graph-modal"]').exists()).toBe(true)
    expect(w.text()).toContain('New graph')
    expect(w.get('[data-testid="new-graph-name"]').exists()).toBe(true)
    expect(noteOf(w)).toBe('The name the pipeline picker shows.')
    // footer text per the brief
    expect(w.text()).toContain('Opens in Factory as a draft. Runs can use it after Publish.')

    const options = w.findAll('[data-testid="new-graph-from"]')
    expect(options.map((o) => o.attributes('data-key'))).toEqual([
      'blank',
      'def_standard',
      'def_solo',
    ])
    expect(options.map((o) => o.attributes('aria-pressed'))).toEqual(['true', 'false', 'false'])
    expect(options[1].text()).toContain('standard')
    expect(options[0].text()).toContain('an empty definition') // only Blank carries it
    expect(options[1].text()).toContain('copy · 0 steps')
    expect((w.get('[data-testid="new-graph-create"]').element as HTMLButtonElement).disabled).toBe(
      true,
    ) // empty name
    expect(w.get('[data-testid="new-graph-cancel"]').exists()).toBe(true)
  })

  it('typing lowercases, and the note reports the problem', async () => {
    const { w } = await mountModal()
    const name = w.get('[data-testid="new-graph-name"]')
    await name.setValue('Hot Fix')
    expect((name.element as HTMLInputElement).value).toBe('hot fix')
    expect(noteOf(w)).toBe('Lowercase letters, digits and hyphens; starts with a letter or digit.')
    expect((w.get('[data-testid="new-graph-create"]').element as HTMLButtonElement).disabled).toBe(
      true,
    )

    await name.setValue('standard')
    expect(noteOf(w)).toBe('A graph named standard already exists.')
    expect((w.get('[data-testid="new-graph-create"]').element as HTMLButtonElement).disabled).toBe(
      true,
    )

    await name.setValue('hot-fix')
    expect(noteOf(w)).toBe('The name the pipeline picker shows.')
    expect((w.get('[data-testid="new-graph-create"]').element as HTMLButtonElement).disabled).toBe(
      false,
    )
  })

  it('create posts the name with the copy and routes to the factory’s pipeline', async () => {
    const posts: Array<{ key: string | null; body: unknown }> = []
    server.use(
      http.post('*/api/v1/pipelines', async ({ request }) => {
        posts.push({
          key: request.headers.get('Idempotency-Key'),
          body: await request.json(),
        })
        return HttpResponse.json(
          {
            id: 'def_release_guard',
            name: 'release-guard',
            scope: 'instance',
            live: null,
            stages: [],
          },
          { status: 201 },
        )
      }),
    )
    const { w, router } = await mountModal()
    await w.get('[data-testid="new-graph-from"][data-key="def_standard"]').trigger('click')
    expect(
      w.get('[data-testid="new-graph-from"][data-key="def_standard"]').attributes('aria-pressed'),
    ).toBe('true')
    expect(
      w.get('[data-testid="new-graph-from"][data-key="blank"]').attributes('aria-pressed'),
    ).toBe('false')
    await w.get('[data-testid="new-graph-name"]').setValue('hotfix')
    await w.get('[data-testid="new-graph-create"]').trigger('click')
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(posts[0].body).toEqual({ name: 'hotfix', copy_of: 'def_standard' })
    expect(router.currentRoute.value.path).toBe('/factory')
    expect(router.currentRoute.value.query).toMatchObject({
      tab: 'pipeline',
      pipeline: 'def_release_guard',
    })
    expect(w.emitted('close')).toHaveLength(1)
  })

  it('a blank create posts only the name', async () => {
    const bodies: unknown[] = []
    server.use(
      http.post('*/api/v1/pipelines', async ({ request }) => {
        bodies.push(await request.json())
        return HttpResponse.json(
          {
            id: 'def_release_guard',
            name: 'release-guard',
            scope: 'instance',
            live: null,
            stages: [],
          },
          { status: 201 },
        )
      }),
    )
    const { w } = await mountModal()
    await w.get('[data-testid="new-graph-name"]').setValue('fresh')
    await w.get('[data-testid="new-graph-create"]').trigger('click')
    await flushPromises()
    expect(bodies[0]).toEqual({ name: 'fresh' })
  })

  it('a refused create keeps the modal open and shows the detail in the note', async () => {
    server.use(
      http.post('*/api/v1/pipelines', () =>
        HttpResponse.json(
          { type: 'about:blank', title: 'Conflict', status: 409, detail: 'The name is taken.' },
          { status: 409 },
        ),
      ),
    )
    const { w, router } = await mountModal()
    await w.get('[data-testid="new-graph-name"]').setValue('taken')
    await w.get('[data-testid="new-graph-create"]').trigger('click')
    await flushPromises()
    expect(w.emitted('close')).toBeUndefined()
    expect(router.currentRoute.value.path).toBe('/graphs')
    expect(noteOf(w)).toBe('The name is taken.')
  })

  it('Enter on the name creates', async () => {
    const posts: unknown[] = []
    server.use(
      http.post('*/api/v1/pipelines', async ({ request }) => {
        posts.push(await request.json())
        return HttpResponse.json(
          {
            id: 'def_release_guard',
            name: 'release-guard',
            scope: 'instance',
            live: null,
            stages: [],
          },
          { status: 201 },
        )
      }),
    )
    const { w } = await mountModal()
    await w.get('[data-testid="new-graph-name"]').setValue('hotfix')
    await w.get('[data-testid="new-graph-name"]').trigger('keydown', { key: 'Enter' })
    await flushPromises()
    expect(posts).toHaveLength(1)
  })

  it('cancel closes without posting', async () => {
    const posts: unknown[] = []
    server.use(
      http.post('*/api/v1/pipelines', async ({ request }) => {
        posts.push(await request.json())
        return HttpResponse.json({ id: 'x' }, { status: 201 })
      }),
    )
    const { w } = await mountModal()
    await w.get('[data-testid="new-graph-cancel"]').trigger('click')
    expect(w.emitted('close')).toHaveLength(1)
    expect(posts).toHaveLength(0)
  })
})
