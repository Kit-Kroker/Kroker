import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import LabView from './LabView.vue'

// T2107 RED: the lab rules tab (v14 §17.4; FR-LAB-013). The version line,
// the numbered rules, the Owner's draft editor with its save and publish
// ladder, and the agent view's quiet read.

const server = useMswServer()

const DOCUMENT = {
  'rule.1': 'The hidden set never leaves the system zone.',
  'rule.2': 'The gates run before any validation run.',
  'rule.3': 'Flagged experiments are never parents.',
}

const PUBLISHED = {
  version: 3,
  document: DOCUMENT,
  published_at: '2026-01-10T10:00:00Z',
}

const DRAFT_TEXT =
  '# Lab rules\n\n1. The hidden set never leaves the system zone.\n2. The gates run before any validation run.\n3. Flagged experiments are never parents.'

async function signIn(
  role: 'owner' | 'tech_lead' = 'owner',
  kind: 'person' | 'agent_session' = 'person',
) {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal:
          kind === 'agent_session'
            ? { id: 'ses_agent', kind: 'agent_session', display_name: 'agent' }
            : { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          { project: { id: 'prj_billing', name: 'Billing' }, description: 'Billing', role },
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
    rulesFail?: boolean
    draftFail?: boolean
    patchFail?: 'error' | 'network' | 'stale'
  } = {},
) {
  let draftReads = 0
  server.use(
    http.get('*/data/v1/lab/experiments', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/islands', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/case-sets', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/finalists', () =>
      HttpResponse.json({ items: [], page: { next_cursor: null } }),
    ),
    http.get('*/data/v1/lab/rules', () =>
      opts.rulesFail ? HttpResponse.error() : HttpResponse.json(PUBLISHED),
    ),
    http.get('*/data/v1/lab/health', () =>
      HttpResponse.json({ as_of: '2026-01-15T12:00:00Z', tiles: [] }),
    ),
    http.get('*/api/v1/people', () => HttpResponse.json({ items: [], next_cursor: null })),
    http.get('*/api/v1/lab/rules/draft', () => {
      draftReads += 1
      if (opts.draftFail) {
        return HttpResponse.json({ detail: 'down', title: 'internal' }, { status: 500 })
      }
      return HttpResponse.json({
        text: DRAFT_TEXT,
        etag: '"lr-1"',
        updated_by: 'usr_dana',
        opened_at: '2026-01-14T10:00:00Z',
      })
    }),
    http.patch('*/api/v1/lab/rules/draft', async ({ request }) => {
      if (opts.patchFail === 'error') {
        return HttpResponse.json(
          { detail: 'a blank draft is no draft', title: 'validation' },
          { status: 422 },
        )
      }
      if (opts.patchFail === 'network') return HttpResponse.error()
      if (opts.patchFail === 'stale') {
        return HttpResponse.json({ detail: 'stale', title: 'stale_if_match' }, { status: 412 })
      }
      void request
      return HttpResponse.json({
        text: DRAFT_TEXT,
        etag: '"lr-2"',
        updated_by: 'usr_dana',
        opened_at: '2026-01-14T10:00:00Z',
      })
    }),
  )
  return { draftReads: () => draftReads }
}

async function mountLab() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lab', component: LabView },
      { path: '/inbox', component: { template: '<div />' } },
      { path: '/brain', component: { template: '<div />' } },
    ],
  })
  void router.push('/lab')
  await router.isReady()
  const w = mount(LabView, { global: { plugins: [router] } })
  await flushPromises()
  return w
}

describe('LabRulesTab (T2107)', () => {
  beforeEach(() => {
    setActivePinia(createPinia())
  })

  it('the version line and the numbered rules read in served order', async () => {
    await signIn()
    mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()

    expect(w.get('[data-testid="lab-rules-line"]').text()).toBe(
      'lab-rules/rules.md · v3 · read-only to every agent role',
    )
    const rows = w.findAll('[data-testid="lab-rule-row"]').map((r) => r.text())
    expect(rows).toHaveLength(3)
    expect(rows[0]).toContain('1')
    expect(rows[0]).toContain('The hidden set never leaves the system zone.')
    expect(rows[1]).toContain('2')
    expect(rows[2]).toContain('Flagged experiments are never parents.')
    expect(w.get('[data-testid="lab-rules-tab"]').text()).not.toContain('rule.1')
  })

  it('a failed rules read reads its empty line', async () => {
    await signIn()
    mockReads({ rulesFail: true })
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-rules-empty"]').text()).toBe('Lab rules are not available.')
  })

  it('the draft editor opens only for a company owner, reading the draft then', async () => {
    await signIn()
    const reads = mockReads()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    expect(reads.draftReads()).toBe(0)

    await w.get('[data-testid="lab-rules-edit"]').trigger('click')
    await flushPromises()
    expect(reads.draftReads()).toBe(1)
    const editor = w.get('[data-testid="lab-rules-owner-draft"]')
    expect(
      (editor.get('[data-testid="lab-rules-editor"]').element as HTMLTextAreaElement).value,
    ).toBe(DRAFT_TEXT)
    expect(editor.get('[data-testid="lab-rules-save"]').text()).toBe('Save draft')
    expect(editor.get('[data-testid="lab-rules-publish"]').exists()).toBe(true)
    await editor.get('[data-testid="lab-rules-close"]').trigger('click')
    await flushPromises()
    expect(w.find('[data-testid="lab-rules-owner-draft"]').exists()).toBe(false)

    await signIn('tech_lead')
    mockReads()
    const lead = await mountLab()
    await lead.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    expect(lead.find('[data-testid="lab-rules-edit"]').exists()).toBe(false)

    await signIn('owner', 'agent_session')
    mockReads()
    const agent = await mountLab()
    await agent.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    expect(agent.find('[data-testid="lab-rules-edit"]').exists()).toBe(false)
  })

  it('save patches the text with If-Match and toasts; a stale write reloads the draft', async () => {
    await signIn()
    const patches: Array<{ ifMatch: string | null; body: unknown }> = []
    let draftReads = 0
    server.use(
      http.get('*/api/v1/lab/rules/draft', () => {
        draftReads += 1
        return HttpResponse.json({
          text: DRAFT_TEXT,
          etag: '"lr-1"',
          updated_by: 'usr_dana',
          opened_at: '2026-01-14T10:00:00Z',
        })
      }),
      http.patch('*/api/v1/lab/rules/draft', async ({ request }) => {
        patches.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        if (patches.length === 1) {
          return HttpResponse.json({ detail: 'stale', title: 'stale_if_match' }, { status: 412 })
        }
        return HttpResponse.json({
          text: DRAFT_TEXT,
          etag: '"lr-2"',
          updated_by: 'usr_dana',
          opened_at: '2026-01-14T10:00:00Z',
        })
      }),
    )
    const ui = useUiStore()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="lab-rules-edit"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="lab-rules-editor"]').setValue(`${DRAFT_TEXT}\n\n4. Be kind.`)
    await w.get('[data-testid="lab-rules-save"]').trigger('click')
    await flushPromises()

    expect(patches).toHaveLength(1)
    expect(patches[0].ifMatch).toBe('"lr-1"')
    expect(patches[0].body).toEqual({ text: `${DRAFT_TEXT}\n\n4. Be kind.` })
    expect(draftReads).toBe(2)
    expect(ui.toasts.at(-1)?.msg).toBe('Rules draft changed elsewhere — reloaded')

    await w.get('[data-testid="lab-rules-save"]').trigger('click')
    await flushPromises()
    expect(patches).toHaveLength(2)
    expect(ui.toasts.at(-1)?.msg).toBe('Lab rules draft saved')
  })

  it('publish waits for an unchanged textarea, posts once and closes the editor', async () => {
    await signIn()
    const posts: Array<{ key: string | null }> = []
    server.use(
      http.get('*/api/v1/lab/rules/draft', () =>
        HttpResponse.json({
          text: DRAFT_TEXT,
          etag: '"lr-1"',
          updated_by: 'usr_dana',
          opened_at: '2026-01-14T10:00:00Z',
        }),
      ),
      http.post('*/api/v1/lab/rules/publish', async ({ request }) => {
        posts.push({ key: request.headers.get('Idempotency-Key') })
        await new Promise((r) => setTimeout(r, 40))
        return HttpResponse.json(PUBLISHED)
      }),
    )
    const ui = useUiStore()
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="lab-rules-edit"]').trigger('click')
    await flushPromises()

    const editor = w.get('[data-testid="lab-rules-owner-draft"]')
    await editor.get('[data-testid="lab-rules-editor"]').setValue(`${DRAFT_TEXT} edited`)
    await flushPromises()
    expect(editor.get('[data-testid="lab-rules-publish"]').attributes('disabled')).toBeDefined()

    await editor.get('[data-testid="lab-rules-editor"]').setValue(DRAFT_TEXT)
    await flushPromises()
    expect(editor.get('[data-testid="lab-rules-publish"]').attributes('disabled')).toBeUndefined()

    const publish = editor.get('[data-testid="lab-rules-publish"]')
    await publish.trigger('click')
    expect(editor.get('[data-testid="lab-rules-publish"]').attributes('disabled')).toBeDefined()
    await publish.trigger('click')
    await new Promise((r) => setTimeout(r, 120))
    await flushPromises()

    expect(posts).toHaveLength(1)
    expect(posts[0].key).toBeTruthy()
    expect(ui.toasts.at(-1)?.msg).toBe('Lab rules published')
    const tab = w.findComponent({ name: 'LabRulesTab' })
    expect(tab?.emitted('published')).toHaveLength(1)
    expect(w.find('[data-testid="lab-rules-owner-draft"]').exists()).toBe(false)
  })

  it('the refusals and rejections read their lines; a failed draft read blocks the editor', async () => {
    await signIn()
    mockReads({ patchFail: 'error' })
    const w = await mountLab()
    await w.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="lab-rules-edit"]').trigger('click')
    await flushPromises()
    await w.get('[data-testid="lab-rules-editor"]').setValue(`${DRAFT_TEXT} edited`)
    await w.get('[data-testid="lab-rules-save"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="lab-rules-error"]').text()).toContain('a blank draft is no draft')

    mockReads({ patchFail: 'network' })
    const rejected = await mountLab()
    await rejected.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    await rejected.get('[data-testid="lab-rules-edit"]').trigger('click')
    await flushPromises()
    await rejected.get('[data-testid="lab-rules-editor"]').setValue(`${DRAFT_TEXT} edited`)
    await rejected.get('[data-testid="lab-rules-save"]').trigger('click')
    await flushPromises()
    expect(rejected.get('[data-testid="lab-rules-error"]').text()).toBe('Could not save the draft')

    mockReads({ draftFail: true })
    const noDraft = await mountLab()
    await noDraft.get('[data-testid="lab-tab-rules"]').trigger('click')
    await flushPromises()
    await noDraft.get('[data-testid="lab-rules-edit"]').trigger('click')
    await flushPromises()
    expect(noDraft.get('[data-testid="lab-rules-error"]').text()).toBe('Could not load the draft')
    expect(noDraft.find('[data-testid="lab-rules-editor"]').exists()).toBe(false)
  })
})
