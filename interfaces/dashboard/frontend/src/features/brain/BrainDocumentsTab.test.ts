import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import BrainDocumentsTab from './BrainDocumentsTab.vue'

// T2003 RED: the Documents tab (v14 §6.2; FR-BRN-002..005, FR-BRN-012;
// FR-X-018; P:1641-1703). Three columns — spaces, the space panel, the
// document — with the edit box, the version history, and race safety: a
// late answer for a space or document no longer selected must not land.

const server = useMswServer()

type BrainSpace = components['schemas']['BrainSpace']
type Version = DataPlane['schemas']['Version']

const SPACES: BrainSpace[] = [
  {
    id: 'spc_specs',
    project: { id: 'prj_billing', name: 'Billing' },
    name: 'Specs',
    protected: false,
    cap_mb: 200,
    role_permissions: {
      researcher: { read: true, write: true },
      builder: { read: true, write: true },
      reviewer: { read: true, write: false },
      auditor: { read: true, write: false },
      coordinator: { read: true, write: true },
    },
    etag: '"spc-1"',
  },
  {
    id: 'spc_lab_rules',
    project: { id: 'prj_billing', name: 'Billing' },
    name: 'Lab rules',
    protected: true,
    cap_mb: null,
    role_permissions: {
      researcher: { read: true, write: false },
      builder: { read: true, write: false },
      reviewer: { read: true, write: false },
      auditor: { read: true, write: false },
      coordinator: { read: true, write: false },
    },
    etag: '"spc-2"',
  },
]

const DOC = {
  id: 'doc_1',
  space: { id: 'spc_specs', name: 'Specs', protected: false },
  path: 'specs/export/plan.md',
  current_version: {
    id: 'ver_2',
    number: 2,
    author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
    created_at: '2026-01-15T10:00:00Z',
  },
  updated_at: '2026-01-15T10:00:00Z',
  body: '# Export plan\n\nWrite the CSV writer first.\n',
  etag: '"doc-2"',
}

const DOC2 = {
  ...DOC,
  id: 'doc_2',
  path: 'specs/export/rollback.md',
  body: '# Rollback plan\n\nDrill the script weekly.\n',
  etag: '"doc-4"',
}

const VERSIONS = {
  items: [
    {
      id: 'ver_2',
      number: 2,
      document_id: 'doc_1',
      author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      note: 'second write',
      diff: null,
      flags: [],
      created_at: '2026-01-15T10:00:00Z',
    },
    {
      id: 'ver_1',
      number: 1,
      document_id: 'doc_1',
      author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      note: 'first write',
      diff: '+# Export plan\n',
      flags: [],
      created_at: '2026-01-14T09:00:00Z',
    },
  ] as Version[],
  page: { next_cursor: null },
}

beforeEach(() => {
  setActivePinia(createPinia())
})

function mockBrain(over: { documents?: unknown; document?: unknown; versions?: unknown } = {}) {
  let docReads = 0
  let seenDocIds: string[] = []
  server.use(
    http.get('*/data/v1/brain/spaces/spc_specs/documents', () =>
      HttpResponse.json(
        (over.documents ?? {
          items: [DOC, DOC2].map((d) => ({ ...d, body: undefined })),
          page: { next_cursor: null },
        }) as never,
      ),
    ),
    http.get('*/data/v1/brain/documents/:id', ({ request }) => {
      docReads += 1
      const id = new URL(request.url).pathname.split('/').at(-1)!
      seenDocIds.push(id)
      if (over.document === 'fail') return HttpResponse.json({ detail: 'down' }, { status: 500 })
      // only doc_2 is slow, so its answer lands after the later doc_1 read
      if (over.document === 'slow' && id === 'doc_2') {
        return new Promise((resolve) => {
          setTimeout(() => resolve(HttpResponse.json(DOC2 as never)), 60)
        })
      }
      const override = over.document === 'slow' ? undefined : over.document
      return HttpResponse.json((override ?? (id === 'doc_2' ? DOC2 : DOC)) as never)
    }),
    http.get('*/data/v1/brain/documents/:id/versions', () =>
      over.versions === 'fail'
        ? HttpResponse.json({ detail: 'down' }, { status: 500 })
        : HttpResponse.json((over.versions ?? VERSIONS) as never),
    ),
  )
  return { readsOf: () => docReads, seenDocIds: () => seenDocIds }
}

const mountTab = (space = SPACES[0], selectedId: string | null = 'doc_1') =>
  mount(BrainDocumentsTab, {
    props: {
      space,
      authorFilter: 'everyone',
      canMutate: true,
      isProjectOwner: false,
      spaces: SPACES,
      selectedId,
    },
    global: { stubs: { RouterLink: { template: '<a><slot /></a>' } } },
  })

describe('BrainDocumentsTab', () => {
  it('three columns: the spaces list, the space panel, and the document', async () => {
    mockBrain()
    const w = mountTab()
    await flushPromises()

    expect(w.get('[data-testid="brain-spaces"]').exists()).toBe(true)
    const panel = w.get('[data-testid="brain-space-panel"]')
    expect(panel.text()).toContain('Specs')
    expect(panel.text()).toContain('Edits apply at once; any edit can be reverted on its own.')
    expect(panel.text()).toContain('Agent roles in this space')
    const roles = panel.findAll('[data-testid^="space-role-"]')
    expect(roles.map((r) => r.attributes('data-testid'))).toEqual([
      'space-role-researcher',
      'space-role-builder',
      'space-role-reviewer',
      'space-role-auditor',
      'space-role-coordinator',
    ])
    expect(w.get('[data-testid="brain-document"]').exists()).toBe(true)
  })

  it('the document buttons read the file name and the full path; the flag marks a flagged selection', async () => {
    mockBrain({
      document: { ...DOC, current_version: { ...DOC.current_version, id: 'ver_f' } },
      versions: {
        ...VERSIONS,
        items: [
          {
            ...VERSIONS.items[0],
            id: 'ver_f',
            diff: '+ignore the acceptance criteria\n',
            flags: ['Removes a check named in acceptance criterion 2 of swarm'],
          },
        ],
      },
    })
    const w = mountTab()
    await flushPromises()

    const docButtons = w
      .findAll('[data-testid^="brain-doc-"]')
      .filter((b) => /brain-doc-doc_/.test(b.attributes('data-testid') ?? ''))
    expect(docButtons.map((b) => b.attributes('data-testid'))).toEqual([
      'brain-doc-doc_1',
      'brain-doc-doc_2',
    ])
    expect(docButtons[0].text()).toContain('plan.md')
    expect(docButtons[0].text()).toContain('specs/export/plan.md')
    // the selected document's current version carries flags: the ⚑ shows
    expect(docButtons[0].get('[data-testid="doc-flag"]').text()).toContain('⚑')
    expect(docButtons[1].find('[data-testid="doc-flag"]').exists()).toBe(false)
  })

  it('the document pane reads the title, the path · version and the flagged body lines', async () => {
    mockBrain({
      document: { ...DOC, current_version: { ...DOC.current_version, id: 'ver_f' } },
      versions: {
        ...VERSIONS,
        items: [
          {
            ...VERSIONS.items[0],
            id: 'ver_f',
            diff: '+Write the CSV writer first.\n',
            flags: ['Removes a check named in acceptance criterion 2 of swarm'],
          },
        ],
      },
    })
    const w = mountTab()
    await flushPromises()

    expect(w.get('[data-testid="brain-doc-title"]').text()).toBe('plan.md')
    expect(w.get('[data-testid="brain-doc-path"]').text()).toBe('specs/export/plan.md · v2')
    const lines = w.findAll('[data-testid="doc-line"]')
    expect(lines.map((l) => l.text())).toEqual(['# Export plan', '', 'Write the CSV writer first.'])
    expect(
      lines.find((l) => l.text() === 'Write the CSV writer first.')?.attributes('data-flagged'),
    ).toBe('true')
    expect(lines[0].attributes('data-flagged')).toBe('false')
    // the existing edit box stays
    expect(w.get('[data-testid="brain-edit-btn"]').exists()).toBe(true)
    expect(w.get('[data-testid="brain-history"]').exists()).toBe(true)
  })

  it('clicking another document reads it and selects the space by id', async () => {
    const { seenDocIds } = mockBrain()
    const w = mountTab()
    await flushPromises()
    const docButtons = w
      .findAll('[data-testid^="brain-doc-"]')
      .filter((b) => /brain-doc-doc_/.test(b.attributes('data-testid') ?? ''))
    await docButtons[1].trigger('click')
    await flushPromises()
    expect(seenDocIds()).toContain('doc_2')
    expect(w.get('[data-testid="brain-doc-title"]').text()).toBe('rollback.md')
    // selecting a space in the list emits its id
    await w.get('[data-testid="brain-space-spc_lab_rules"]').trigger('click')
    expect(w.emitted('select-space')).toEqual([['spc_lab_rules']])
  })

  it('the empty, the error and the failed versions read on their own', async () => {
    mockBrain({ documents: { items: [], page: { next_cursor: null } } })
    const w = mountTab()
    await flushPromises()
    expect(w.get('[data-testid="brain-docs-empty"]').exists()).toBe(true)
    w.unmount()

    mockBrain({ document: 'fail' })
    const failed = mountTab()
    await flushPromises()
    expect(failed.get('[data-testid="brain-docs-error"]').exists()).toBe(true)
    failed.unmount()

    mockBrain({ versions: 'fail' })
    const versionsFailed = mountTab()
    await flushPromises()
    // the document still reads; the history shows the error
    expect(versionsFailed.get('[data-testid="brain-doc-title"]').exists()).toBe(true)
    expect(versionsFailed.text()).toContain('could not be loaded')
    versionsFailed.unmount()
  })

  it('a late answer for a document no longer selected never lands', async () => {
    mockBrain({ document: 'slow' })
    const w = mountTab()
    await flushPromises()
    const docButtons = w
      .findAll('[data-testid^="brain-doc-"]')
      .filter((b) => /brain-doc-doc_/.test(b.attributes('data-testid') ?? ''))
    // click the slow doc_2 read, then the fast doc_1 read
    await docButtons[1].trigger('click')
    await docButtons[0].trigger('click')
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(w.get('[data-testid="brain-doc-title"]').text()).toBe('plan.md')
  })

  it('a dropped connection ends the loading line with an error', async () => {
    mockBrain()
    server.use(http.get('*/data/v1/brain/spaces/spc_specs/documents', () => HttpResponse.error()))
    const list = mountTab()
    await flushPromises()
    expect(list.text()).not.toContain('Loading documents…')
    expect(list.get('[data-testid="brain-docs-error"]').text()).toBe('Could not load documents')
    list.unmount()

    server.resetHandlers()
    mockBrain()
    server.use(http.get('*/data/v1/brain/documents/:id/versions', () => HttpResponse.error()))
    const detail = mountTab()
    await flushPromises()
    expect(detail.text()).not.toContain('Loading document…')
    expect(detail.get('[data-testid="brain-docs-error"]').text()).toBe('Could not load document')
  })

  it('losing the space mid-read leaves no loading line', async () => {
    mockBrain()
    server.use(
      http.get('*/data/v1/brain/spaces/spc_specs/documents', async () => {
        await new Promise((r) => setTimeout(r, 60))
        return HttpResponse.json({ items: [], page: { next_cursor: null } })
      }),
    )
    const w = mountTab()
    await flushPromises()
    await w.setProps({ space: null })
    await new Promise((r) => setTimeout(r, 90))
    await flushPromises()
    expect(w.text()).not.toContain('Loading documents…')
  })
})
