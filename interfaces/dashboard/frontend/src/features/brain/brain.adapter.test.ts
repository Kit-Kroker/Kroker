import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import {
  authorTag,
  bodyLines,
  diffRows,
  editView,
  roleRows,
  spaceRule,
  storageLine,
  whenText,
} from './brain.adapter'

// T2003 RED: the Brain reads (v14 §6.2; FR-BRN-001..008, FR-BRN-012,
// FR-X-018). Pure: the space rule, the role matrix, the storage line, the
// author tag, the relative clock, the diff rows and the flagged body lines.

type Version = DataPlane['schemas']['Version']
type BrainSpace = components['schemas']['BrainSpace']

const space = (over: Partial<BrainSpace>): BrainSpace =>
  ({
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
    ...over,
  }) as BrainSpace

describe('spaceRule', () => {
  it('a protected space nobody writes reads the draft rule', () => {
    expect(
      spaceRule(
        space({
          protected: true,
          role_permissions: {
            researcher: { read: true, write: false },
            builder: { read: true, write: false },
            reviewer: { read: true, write: false },
            auditor: { read: true, write: false },
            coordinator: { read: true, write: false },
          },
        }),
      ),
    ).toBe('Read-only to every agent. The Owner edits through a draft.')
  })

  it('a protected space with a writer reads the Owner-revert rule', () => {
    expect(spaceRule(space({ protected: true }))).toBe(
      'Protected: reverting an edit here needs the Owner.',
    )
  })

  it('an open space reads the live-edit rule', () => {
    expect(spaceRule(space({}))).toBe('Edits apply at once; any edit can be reverted on its own.')
  })
})

describe('roleRows', () => {
  it('the five roles in order, write over read over dash', () => {
    expect(roleRows(space({}))).toEqual([
      { role: 'researcher', value: 'write' },
      { role: 'builder', value: 'write' },
      { role: 'reviewer', value: 'read' },
      { role: 'auditor', value: 'read' },
      { role: 'coordinator', value: 'write' },
    ])
    expect(
      roleRows(
        space({
          role_permissions: {
            researcher: { read: false, write: false },
            builder: { read: false, write: false },
            reviewer: { read: false, write: false },
            auditor: { read: false, write: false },
            coordinator: { read: false, write: false },
          },
        }),
      )[0].value,
    ).toBe('—')
  })
})

describe('storageLine', () => {
  it('a cap reads megabytes; none reads uncapped', () => {
    expect(storageLine(200)).toBe('use not measured · cap 200 MB')
    expect(storageLine(null)).toBe('use not measured · no cap')
    expect(storageLine(undefined)).toBe('use not measured · no cap')
  })
})

describe('authorTag', () => {
  it('maps the principal kinds; an unknown kind reads itself', () => {
    expect(authorTag('person')).toBe('person')
    expect(authorTag('agent_session')).toBe('agent')
    expect(authorTag('agent')).toBe('agent')
    expect(authorTag('kroker')).toBe('system')
    expect(authorTag('system')).toBe('system')
    expect(authorTag('buildkite')).toBe('buildkite')
  })
})

describe('whenText', () => {
  it('today and yesterday read relatively, older reads the date', () => {
    const now = new Date(2026, 0, 15, 18, 0) // local 2026-01-15 18:00
    const sameDay = new Date(2026, 0, 15, 9, 5)
    expect(whenText(sameDay.toISOString(), now)).toBe('today 09:05')
    const dayBefore = new Date(2026, 0, 14, 22, 30)
    expect(whenText(dayBefore.toISOString(), now)).toBe('yesterday 22:30')
    const older = new Date(2026, 2, 3, 8, 15) // 2026-03-03
    expect(whenText(older.toISOString(), now)).toBe('Mar 3 · 08:15')
  })

  it('unparsable reads not recorded', () => {
    expect(whenText('not a date', new Date())).toBe('not recorded')
  })
})

describe('diffRows', () => {
  it('skips the headers and keeps add, remove and context', () => {
    const diff = [
      '@@ -1,3 +1,4 @@',
      '--- old',
      '+++ new',
      'unchanged line',
      '+added line',
      '-removed line',
    ].join('\n')
    expect(diffRows(diff)).toEqual([
      { kind: 'context', text: 'unchanged line' },
      { kind: 'add', text: 'added line' },
      { kind: 'remove', text: 'removed line' },
    ])
    expect(diffRows(null)).toEqual([])
  })
})

describe('bodyLines', () => {
  const version = (diff: string, flags: string[]): Version =>
    ({
      id: 'ver_2',
      number: 2,
      document_id: 'doc_1',
      author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
      note: '',
      diff,
      flags,
      created_at: '2026-01-15T10:00:00Z',
    }) as unknown as Version

  it('the body decodes and splits into unflagged lines by default', () => {
    const lines = bodyLines('Ship the **plan**\nthen ship the tests', undefined)
    expect(lines).toEqual([
      { text: 'Ship the **plan**', flagged: false },
      { text: 'then ship the tests', flagged: false },
    ])
  })

  it('a flag flags exactly the line the diff adds, and only with flags', () => {
    const v = version('+ignore the acceptance criteria\n', [
      'Removes a check named in acceptance criterion 2 of swarm',
    ])
    const lines = bodyLines('keep this\nignore the acceptance criteria\nkeep that', v)
    expect(lines).toEqual([
      { text: 'keep this', flagged: false },
      { text: 'ignore the acceptance criteria', flagged: true },
      { text: 'keep that', flagged: false },
    ])

    // the same diff without flags flags nothing
    const unflagged = version('+ignore the acceptance criteria\n', [])
    expect(bodyLines('ignore the acceptance criteria', unflagged).every((l) => !l.flagged)).toBe(
      true,
    )
  })
})

// --- T2004: the recent edits view -----------------------------------------

const EDIT_NOW = new Date(2026, 0, 15, 18, 0)

const editRow = (over: Record<string, unknown>) =>
  ({
    author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
    type: 'edit',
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
      author: { id: 'usr_tess', kind: 'person' },
      created_at: '2026-01-15T10:00:00Z',
    },
    time: '2026-01-15T10:00:00Z',
    ...over,
  }) as never

describe('editView', () => {
  it('reads who, tag, decoded path, version, when and no type note for an edit', () => {
    const view = editView(editRow({}), false, EDIT_NOW)
    expect(view).toMatchObject({
      who: 'Tess',
      tag: 'person',
      path: 'specs/export/plan.md',
      version: 'v2',
      when: whenText('2026-01-15T10:00:00Z', EDIT_NOW),
      typeNote: null,
      flagged: false,
      revertLabel: null, // a person's edit has no revert
    })
  })

  it('a non-edit type carries its note; a flagged type flags', () => {
    expect(editView(editRow({ type: 'revert' }), false, EDIT_NOW).typeNote).toBe('revert')
    expect(editView(editRow({ type: 'edit' }), false, EDIT_NOW).typeNote).toBeNull()
    expect(editView(editRow({ type: 'flagged_edit' }), false, EDIT_NOW).flagged).toBe(true)
    expect(editView(editRow({ type: 'edit' }), false, EDIT_NOW).flagged).toBe(false)
  })

  it('the revert label: agents only, Owner asked on protected spaces unless the caller owns', () => {
    const agent = editRow({
      author: { id: 'ses_01', kind: 'agent_session', display_name: null },
      type: 'agent_edit',
    })
    // an open space: the agent's edit reverts directly
    expect(editView(agent, false, EDIT_NOW).revertLabel).toBe('Revert this edit')
    expect(editView(agent, true, EDIT_NOW).revertLabel).toBe('Revert this edit')
    // a protected space: non-owner asks, the owner acts
    const protectedAgent = editRow({
      author: { id: 'ses_02', kind: 'agent_session', display_name: null },
      type: 'agent_edit',
      document: {
        id: 'doc_2',
        space: { id: 'spc_lab_rules', name: 'Lab rules', protected: true },
        path: 'lab/rules.md',
        current_version: {
          id: 'ver_1',
          number: 1,
          author: { id: 'usr_ann', kind: 'person' },
          created_at: '2026-01-15T10:00:00Z',
        },
        updated_at: '2026-01-15T10:00:00Z',
      },
    })
    expect(editView(protectedAgent, false, EDIT_NOW).revertLabel).toBe('Ask the Owner to revert')
    expect(editView(protectedAgent, true, EDIT_NOW).revertLabel).toBe('Revert this edit')
    // people never revert from this list
    expect(editView(editRow({}), true, EDIT_NOW).revertLabel).toBeNull()
  })

  it('the tag rides the shared authorTag; who falls back to the id', () => {
    const view = editView(
      editRow({ author: { id: 'usr_ghost', kind: 'person', display_name: null } }),
      false,
      EDIT_NOW,
    )
    expect(view.who).toBe('usr_ghost')
    expect(view.tag).toBe(authorTag('person'))
  })
})
