import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import BrainRecentTab from './BrainRecentTab.vue'

// T2004 RED: Recent edits (v14 §6.2; FR-BRN-004, FR-BRN-012; FR-X-018;
// P:1704-1717). One row per edit with the revert rule; a revert requests on
// protected spaces and reverts directly elsewhere; the read races.

const server = useMswServer()

const PEOPLE = {
  items: [
    { id: 'usr_tess', email: 'tess@kroker.io', display_name: 'Tess', title: null, projects: [] },
  ],
  next_cursor: null,
}

const EDITS = {
  items: [
    {
      author: { id: 'ses_01', kind: 'agent_session', display_name: null },
      type: 'agent_edit',
      document: {
        id: 'doc_1',
        space: { id: 'spc_specs', name: 'Specs', protected: false },
        path: 'specs/export/plan.md',
        current_version: {
          id: 'ver_2',
          number: 2,
          author: { id: 'usr_tess', kind: 'person' },
          created_at: '2026-01-15T10:00:00Z',
        },
        updated_at: '2026-01-15T10:00:00Z',
      },
      version: {
        id: 'ver_2',
        number: 2,
        author: { id: 'ses_01', kind: 'agent_session' },
        created_at: '2026-01-15T10:00:00Z',
      },
      time: '2026-01-15T10:00:00Z',
    },
    {
      author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      type: 'edit',
      document: {
        id: 'doc_2',
        space: { id: 'spc_lab_rules', name: 'Lab rules', protected: true },
        path: 'lab/rules.md',
        current_version: {
          id: 'ver_1',
          number: 1,
          author: { id: 'usr_tess', kind: 'person' },
          created_at: '2026-01-14T10:00:00Z',
        },
        updated_at: '2026-01-14T10:00:00Z',
      },
      version: {
        id: 'ver_1',
        number: 1,
        author: { id: 'usr_tess', kind: 'person' },
        created_at: '2026-01-14T10:00:00Z',
      },
      time: '2026-01-14T10:00:00Z',
    },
    {
      author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      type: 'flagged_edit',
      document: {
        id: 'doc_1',
        space: { id: 'spc_specs', name: 'Specs', protected: false },
        path: 'specs/export/plan.md',
        current_version: {
          id: 'ver_3',
          number: 3,
          author: { id: 'usr_tess', kind: 'person' },
          created_at: '2026-01-15T12:00:00Z',
        },
        updated_at: '2026-01-15T12:00:00Z',
      },
      version: {
        id: 'ver_3',
        number: 3,
        author: { id: 'usr_tess', kind: 'person' },
        created_at: '2026-01-15T12:00:00Z',
      },
      time: '2026-01-15T12:00:00Z',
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
        projects: [{ project: { id: 'prj_billing', name: 'Billing' }, role }],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
    http.get('*/api/v1/people', () => HttpResponse.json(PEOPLE as never)),
  )
}

function mockEdits(over: { edits?: unknown } = {}) {
  let urls: string[] = []
  server.use(
    http.get('*/data/v1/brain/edits', ({ request }) => {
      const url = String(new URL(request.url))
      urls.push(url)
      return over.edits === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.edits ?? EDITS) as never)
    }),
  )
  return { urlsOf: () => urls }
}

describe('BrainRecentTab', () => {
  it('rows read who, tag, path, type note, version and when; a flagged edit marks', async () => {
    seed('owner')
    mockEdits()
    const w = mount(BrainRecentTab, {
      props: {
        projectId: 'prj_billing',
        authorFilter: 'everyone',
        canMutate: true,
        isProjectOwner: true,
      },
    })
    await flushPromises()

    const rows = w.findAll('[data-testid^="brain-edit-row-"]')
    expect(rows.map((r) => r.attributes('data-testid'))).toEqual([
      'brain-edit-row-ver_2',
      'brain-edit-row-ver_1',
      'brain-edit-row-ver_3',
    ])
    expect(rows[0].text()).toContain('ses_01') // no display name: the id
    expect(rows[0].get('[data-testid="edit-tag"]').text()).toBe('agent')
    expect(rows[0].get('[data-testid="edit-doc"]').text()).toContain('specs/export/plan.md')
    expect(rows[0].text()).toContain('agent_edit')
    expect(rows[0].text()).toContain('v2')
    // the person's plain edit carries no type note
    expect(rows[1].find('[data-testid="edit-type"]').exists()).toBe(false)
    // the flagged edit carries its note
    expect(rows[2].get('[data-testid="edit-type"]').text()).toContain('flagged_edit')
  })

  it('the revert button exists only for an agent edit and a manager, and posts the right route', async () => {
    seed('owner')
    mockEdits()
    const w = mount(BrainRecentTab, {
      props: {
        projectId: 'prj_billing',
        authorFilter: 'everyone',
        canMutate: true,
        isProjectOwner: true,
      },
    })
    await flushPromises()

    const posts: Array<{ url: string; key: string | null }> = []
    server.use(
      http.post('*/data/v1/brain/versions/ver_2/revert', ({ request }) => {
        posts.push({
          url: String(new URL(request.url)),
          key: request.headers.get('Idempotency-Key'),
        })
        return HttpResponse.json({ ok: true })
      }),
      http.post('*/data/v1/brain/versions/ver_9/revert-request', ({ request }) => {
        posts.push({
          url: String(new URL(request.url)),
          key: request.headers.get('Idempotency-Key'),
        })
        return HttpResponse.json({ ok: true })
      }),
    )
    const rows = w.findAll('[data-testid^="brain-edit-row-"]')
    // the agent edit in an open space reverts directly
    expect(rows[0].get('[data-testid="edit-revert-ver_2"]').text()).toBe('Revert this edit')
    // the person's edit has no revert at all
    expect(rows[1].find('[data-testid="edit-revert-ver_1"]').exists()).toBe(false)

    await rows[0].get('[data-testid="edit-revert-ver_2"]').trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(1)
    expect(posts[0].url).toContain('/brain/versions/ver_2/revert')
    expect(posts[0].key).toBeTruthy()

    // a protected-space agent edit asks the Owner
    const protectedAgent = {
      ...EDITS.items[0],
      author: { id: 'ses_02', kind: 'agent_session', display_name: null },
      version: {
        id: 'ver_9',
        number: 9,
        author: { id: 'ses_02', kind: 'agent_session' },
        created_at: '2026-01-15T11:00:00Z',
      },
      document: {
        ...EDITS.items[1].document,
        path: 'lab/rules.md',
      },
    }
    server.use(
      http.get('*/data/v1/brain/edits', () =>
        HttpResponse.json({ items: [protectedAgent], page: { next_cursor: null } }),
      ),
    )
    const w2 = mount(BrainRecentTab, {
      props: {
        projectId: 'prj_billing',
        authorFilter: 'everyone',
        canMutate: true,
        isProjectOwner: false,
      },
    })
    await flushPromises()
    const ask = w2.get('[data-testid="edit-revert-ver_9"]')
    expect(ask.text()).toBe('Ask the Owner to revert')
    await ask.trigger('click')
    await flushPromises()
    expect(posts).toHaveLength(2)
    expect(posts[1].url).toContain('/brain/versions/ver_9/revert-request')
  })

  it('a failed revert shows the problem detail and the rows stay', async () => {
    seed('owner')
    mockEdits()
    const w = mount(BrainRecentTab, {
      props: {
        projectId: 'prj_billing',
        authorFilter: 'everyone',
        canMutate: true,
        isProjectOwner: true,
      },
    })
    await flushPromises()
    server.use(
      http.post('*/data/v1/brain/versions/ver_2/revert', () =>
        HttpResponse.json({ detail: 'The revert conflicts with a newer edit.' }, { status: 409 }),
      ),
    )
    await w.get('[data-testid="edit-revert-ver_2"]').trigger('click')
    await flushPromises()
    expect(w.get('[data-testid="brain-edits-error"]').text()).toBe(
      'The revert conflicts with a newer edit.',
    )
    expect(w.findAll('[data-testid^="brain-edit-row-"]')).toHaveLength(3)
  })

  it('loading, empty, and a rejected read', async () => {
    seed('owner')
    server.use(
      http.get('*/data/v1/brain/edits', async () => {
        await new Promise((r) => setTimeout(r, 60))
        return HttpResponse.error()
      }),
    )
    const props = {
      projectId: 'prj_billing',
      authorFilter: 'everyone' as const,
      canMutate: true,
      isProjectOwner: true,
    }
    const w = mount(BrainRecentTab, { props })
    await flushPromises()
    expect(w.text()).toContain('Loading recent edits…')
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(w.text()).not.toContain('Loading recent edits…')
    expect(w.get('[data-testid="brain-edits-error"]').text()).toBe('Could not load recent edits')
    w.unmount()

    server.use(
      http.get('*/data/v1/brain/edits', () =>
        HttpResponse.json({ items: [], page: { next_cursor: null } }),
      ),
    )
    const empty = mount(BrainRecentTab, { props })
    await flushPromises()
    expect(empty.get('[data-testid="brain-edits-empty"]').text()).toBe(
      'No recent edits for this filter.',
    )
    empty.unmount()
  })

  it('a late answer for a previous project or filter never lands', async () => {
    seed('owner')
    // the FIRST read (prj_billing, everyone) is slow; the second is fast
    let call = 0
    server.use(
      http.get('*/data/v1/brain/edits', async () => {
        call += 1
        if (call === 1) {
          await new Promise((r) => setTimeout(r, 60))
          return HttpResponse.json({
            items: [
              {
                ...EDITS.items[0],
                version: {
                  id: 'ver_slow',
                  number: 99,
                  author: { id: 'ses_99', kind: 'agent_session' },
                  created_at: '2026-01-15T11:00:00Z',
                },
              },
            ],
            page: { next_cursor: null },
          })
        }
        return HttpResponse.json({
          items: [
            {
              ...EDITS.items[0],
              version: {
                id: 'ver_fast',
                number: 98,
                author: { id: 'ses_98', kind: 'agent_session' },
                created_at: '2026-01-15T11:00:00Z',
              },
            },
          ],
          page: { next_cursor: null },
        })
      }),
    )
    const w = mount(BrainRecentTab, {
      props: {
        projectId: 'prj_billing',
        authorFilter: 'everyone',
        canMutate: true,
        isProjectOwner: true,
      },
    })
    await flushPromises()
    await w.setProps({ projectId: 'prj_other', authorFilter: 'agents' })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    const ids = w
      .findAll('[data-testid^="brain-edit-row-"]')
      .map((r) => r.attributes('data-testid'))
    expect(ids).toEqual(['brain-edit-row-ver_fast'])
    expect(ids).not.toContain('brain-edit-row-ver_slow')
  })
})
