import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components as DataPlane } from '../../api/generated/data-plane/schema'
import VersionHistory from './VersionHistory.vue'

// T2003 RED: the version history (v14 §6.2; FR-BRN-001, FR-BRN-012;
// FR-X-018; P:1655-1703). One card per version — number, author, tag, note,
// clock, flags, revert marks, the diff, and the revert buttons for a
// manager only.

type VersionLike = DataPlane['schemas']['Version']

const NOW = new Date(2026, 0, 15, 18, 0)

const version = (over: Partial<VersionLike> & { id: string }): VersionLike =>
  ({
    number: 1,
    document_id: 'doc_1',
    author: { id: 'usr_tess', kind: 'person', display_name: 'Tess' },
    note: 'first write',
    diff: null,
    flags: [],
    // local time, so 'yesterday 22:30' holds in any zone
    created_at: new Date(2026, 0, 14, 22, 30).toISOString(),
    ...over,
  }) as unknown as VersionLike

const VERSIONS = [
  version({
    id: 'ver_2',
    number: 2,
    author: { id: 'ses_01', kind: 'agent_session', display_name: null },
    note: 'agent edit',
    diff: '+ignore the acceptance criteria\nkeep this',
    flags: ['Removes a check named in acceptance criterion 2 of swarm'],
  }),
  version({ id: 'ver_1', number: 1 }),
]

const mountHistory = (
  over: {
    versions?: VersionLike[]
    canMutate?: boolean
    ownerNeeded?: boolean
    busyId?: string | null
  } = {},
) =>
  mount(VersionHistory, {
    props: {
      versions: over.versions ?? VERSIONS,
      canMutate: over.canMutate ?? true,
      ownerNeeded: over.ownerNeeded ?? false,
      busyId: over.busyId ?? null,
      now: NOW,
    },
  })

describe('VersionHistory', () => {
  it('the heading and its line', () => {
    const w = mountHistory()
    const box = w.get('[data-testid="brain-history"]')
    expect(box.text()).toContain('Version history')
    expect(box.text()).toContain(
      'every edit, its author and its diff; reverting one edit keeps the others',
    )
  })

  it('a card reads v-number, author, tag, note and the relative clock', () => {
    const w = mountHistory()
    const cards = w.findAll('[data-testid^="brain-version-"]')
    expect(cards.map((c) => c.attributes('data-testid'))).toEqual([
      'brain-version-ver_2',
      'brain-version-ver_1',
    ])
    expect(cards[0].text()).toContain('v2')
    expect(cards[0].text()).toContain('ses_01') // no display name: the id
    expect(cards[0].get('[data-testid="version-tag"]').text()).toBe('agent')
    expect(cards[0].text()).toContain('agent edit')
    expect(cards[1].text()).toContain('v1')
    expect(cards[1].get('[data-testid="version-tag"]').text()).toBe('person')
    expect(cards[1].text()).toContain('yesterday 22:30')
  })

  it('flags read per flag inside the flags box and mark the card', () => {
    const w = mountHistory()
    const card = w.get('[data-testid="brain-version-ver_2"]')
    expect(card.classes()).toContain('has-flags')
    const flags = card.get('[data-testid="version-flags"]')
    expect(flags.text()).toBe(
      '⚑ Kroker flagged: Removes a check named in acceptance criterion 2 of swarm',
    )
    expect(w.get('[data-testid="brain-version-ver_1"]').classes()).not.toContain('has-flags')
  })

  it('the diff renders as added and removed rows', () => {
    const w = mountHistory()
    const card = w.get('[data-testid="brain-version-ver_2"]')
    expect(card.get('[data-testid="diff-add"]').text()).toBe('+ ignore the acceptance criteria')
    expect(card.find('[data-testid="diff-remove"]').exists()).toBe(false)
    w.unmount()

    const removed = mountHistory({
      versions: [version({ id: 'ver_3', number: 3, diff: '-the old line\nkeep this' })],
    })
    const card3 = removed.get('[data-testid="brain-version-ver_3"]')
    expect(card3.get('[data-testid="diff-remove"]').text()).toBe('− the old line')
    expect(card3.find('[data-testid="diff-add"]').exists()).toBe(false)
    removed.unmount()
  })

  it('a reverted version names who reverted and carries no buttons', () => {
    const w = mountHistory({
      versions: [
        version({
          id: 'ver_0',
          number: 3,
          reverted_by: { id: 'usr_ann', kind: 'person', display_name: 'Ann' },
        }),
        ...VERSIONS,
      ],
    })
    const reverted = w.get('[data-testid="brain-version-ver_0"]')
    expect(reverted.get('[data-testid="version-reverted"]').text()).toBe('reverted by Ann')
    expect(reverted.findAll('button')).toHaveLength(0)
  })

  it('the revert buttons exist for a manager with their labels and disables', async () => {
    const w = mountHistory()
    const agentCard = w.get('[data-testid="brain-version-ver_2"]')
    expect(agentCard.get('[data-testid="revert-version-ver_2"]').text()).toBe('Revert this edit')
    expect(agentCard.get('[data-testid="revert-session-ses_01"]').text()).toBe(
      'Revert everything by ses_01',
    )
    await agentCard.get('[data-testid="revert-version-ver_2"]').trigger('click')
    expect(w.emitted('revert')[0][0]).toMatchObject({ id: 'ver_2' })
    await agentCard.get('[data-testid="revert-session-ses_01"]').trigger('click')
    expect(w.emitted('revert-session')[0][0]).toMatchObject({
      id: 'ver_2',
      author: { id: 'ses_01' },
    })

    const busy = mountHistory({ busyId: 'ver_2' })
    expect(
      (busy.get('[data-testid="revert-version-ver_2"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    expect(
      (busy.get('[data-testid="revert-session-ses_01"]').element as HTMLButtonElement).disabled,
    ).toBe(true) // busy by the author id
    busy.unmount()
  })

  it('ownerNeeded asks the Owner and drops the session revert; a non-manager reads nothing', () => {
    const w = mountHistory({ ownerNeeded: true })
    const agentCard = w.get('[data-testid="brain-version-ver_2"]')
    expect(agentCard.get('[data-testid="revert-version-ver_2"]').text()).toBe(
      'Ask the Owner to revert',
    )
    expect(agentCard.find('[data-testid="revert-session-ses_01"]').exists()).toBe(false)
    // the person version has no session revert to drop and asks the Owner too
    expect(w.get('[data-testid="revert-version-ver_1"]').text()).toBe('Ask the Owner to revert')
    w.unmount()

    const reader = mountHistory({ canMutate: false })
    expect(reader.find('[data-testid="revert-version-ver_2"]').exists()).toBe(false)
    expect(reader.find('[data-testid="revert-session-ses_01"]').exists()).toBe(false)
    reader.unmount()
  })

  it('no versions reads the empty line', () => {
    const w = mountHistory({ versions: [] })
    expect(w.text()).toContain('No edits by this author type.')
  })
})
