import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import ChatCard from './ChatCard.vue'

// T1504 RED: the Kroker card in the thread (v14 §2.2; P:778-785). The wire
// card carries kind, title?, rows, action, state, confirmed_by,
// confirmed_at — no confirm label, no warning, no failure copy: those are
// client words keyed by the closed kind enum or absent (FR-X-018).

type Card = components['schemas']['Card']

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }

function makeCard(kind: Card['kind'], overrides: Partial<Card> = {}): Card {
  return {
    id: 'crd_1',
    thread_id: 'thr_1',
    kind,
    title: 'Queue work: Retry the Linear export',
    rows: ['Graph: default', 'Mode: chain'],
    action: { kind, arguments: {} },
    state: 'proposed',
    confirmed_by: null,
    confirmed_at: null,
    ...overrides,
  }
}

const mountCard = (card: Card, props: Record<string, unknown> = {}) =>
  mount(ChatCard, { props: { card, canConfirm: true, ...props } })

describe('ChatCard', () => {
  it('renders the wire title, or the kind name when the title is absent', () => {
    const named = mountCard(makeCard('queue_work'))
    expect(named.get('[data-testid="chat-card-title"]').text()).toBe(
      'Queue work: Retry the Linear export',
    )
    named.unmount()

    const fallbacks: Array<[Card['kind'], string]> = [
      ['queue_work', 'Queue work'],
      ['create_graph', 'Create graph'],
      ['save_version', 'Save version'],
      ['approve_deny_tool', 'Approve / deny tool'],
      ['apply_proposal', 'Apply proposal'],
      ['navigate', 'Navigate'],
    ]
    for (const [kind, name] of fallbacks) {
      const w = mountCard(makeCard(kind, { title: null }))
      expect(w.get('[data-testid="chat-card-title"]').text(), kind).toBe(name)
      w.unmount()
    }
  })

  it('splits keyed rows into key and value, and keeps unkeyed rows whole', () => {
    const w = mountCard(
      makeCard('queue_work', {
        rows: ['Graph: default', 'no colon in this one at all', 'Run: run_cards_01 · code · T-04'],
      }),
    )
    const rows = w.findAll('[data-testid="chat-card-row"]')
    expect(rows).toHaveLength(3)
    expect(rows[0].find('[data-testid="chat-card-row-key"]').text()).toBe('Graph')
    expect(rows[0].find('[data-testid="chat-card-row-value"]').text()).toBe('default')
    expect(rows[1].find('[data-testid="chat-card-row-key"]').text()).toBe('')
    expect(rows[1].find('[data-testid="chat-card-row-value"]').text()).toBe(
      'no colon in this one at all',
    )
    expect(rows[2].find('[data-testid="chat-card-row-key"]').text()).toBe('Run')
    expect(rows[2].find('[data-testid="chat-card-row-value"]').text()).toBe(
      'run_cards_01 · code · T-04',
    )
    w.unmount()
  })

  it('labels the confirm button by kind', () => {
    const labels: Array<[Card['kind'], string]> = [
      ['queue_work', 'Queue run'],
      ['create_graph', 'Create'],
      ['save_version', 'Save'],
      ['apply_proposal', 'Measure on benchmark'],
      ['navigate', 'Open'],
    ]
    for (const [kind, label] of labels) {
      const w = mountCard(makeCard(kind))
      expect(w.get('[data-testid="chat-card-confirm"]').text(), kind).toBe(label)
      w.unmount()
    }
  })

  it('the pending footer shows only for a proposed card a judge can act on', () => {
    const w = mountCard(makeCard('queue_work'))
    expect(w.get('[data-testid="chat-card-actions"]').exists()).toBe(true)
    expect(w.get('[data-testid="chat-card-cancel"]').text()).toBe('Cancel')
    w.unmount()

    const done = mountCard(makeCard('queue_work', { state: 'confirmed' }))
    expect(done.find('[data-testid="chat-card-actions"]').exists()).toBe(false)
    done.unmount()

    const viewer = mountCard(makeCard('queue_work'), { canConfirm: false })
    expect(viewer.find('[data-testid="chat-card-actions"]').exists()).toBe(false)
    // title and rows still render
    expect(viewer.get('[data-testid="chat-card-title"]').exists()).toBe(true)
    expect(viewer.findAll('[data-testid="chat-card-row"]')).toHaveLength(2)
    viewer.unmount()
  })

  it('a confirmed card shows who decided and when, with no footer', () => {
    const w = mountCard(
      makeCard('save_version', {
        state: 'confirmed',
        confirmed_by: ANN,
        confirmed_at: '2026-01-15T09:05:00Z',
      }),
    )
    const strip = w.get('[data-testid="chat-card-confirmed"]')
    const at = new Date('2026-01-15T09:05:00Z')
    const hh = String(at.getHours()).padStart(2, '0')
    const mm = String(at.getMinutes()).padStart(2, '0')
    expect(strip.text()).toBe(`✓ Confirmed by Ann Martin · ${hh}:${mm}`)
    expect(w.find('[data-testid="chat-card-actions"]').exists()).toBe(false)
    w.unmount()

    const undated = mountCard(
      makeCard('save_version', {
        state: 'confirmed',
        confirmed_by: ANN,
        confirmed_at: null,
      }),
    )
    expect(undated.get('[data-testid="chat-card-confirmed"]').text()).toBe(
      '✓ Confirmed by Ann Martin',
    )
    undated.unmount()
  })

  it('a cancelled card reads exactly Cancelled', () => {
    const w = mountCard(makeCard('navigate', { state: 'cancelled' }))
    expect(w.get('[data-testid="chat-card-cancelled"]').text()).toBe('Cancelled')
    expect(w.find('[data-testid="chat-card-actions"]').exists()).toBe(false)
    w.unmount()
  })

  it('an error strip reads ✕ and the message, and the buttons stay', () => {
    const w = mountCard(makeCard('queue_work'), { errorMessage: 'The run is already running.' })
    expect(w.get('[data-testid="chat-card-error"]').text()).toBe('✕ The run is already running.')
    expect(w.get('[data-testid="chat-card-confirm"]').exists()).toBe(true)
    expect(w.get('[data-testid="chat-card-cancel"]').exists()).toBe(true)
    w.unmount()
  })

  it('there is no warning anywhere (FR-X-018)', () => {
    const w = mountCard(makeCard('create_graph', { state: 'proposed' }))
    expect(w.find('[data-testid="chat-card-warning"]').exists()).toBe(false)
    expect(w.text()).not.toContain('not saved yet')
    w.unmount()
  })

  it('clicks emit confirm / cancel with the card id; busy buttons emit nothing', async () => {
    const w = mountCard(makeCard('queue_work'))
    await w.get('[data-testid="chat-card-confirm"]').trigger('click')
    await w.get('[data-testid="chat-card-cancel"]').trigger('click')
    expect(w.emitted('confirm')).toEqual([['crd_1']])
    expect(w.emitted('cancel')).toEqual([['crd_1']])
    w.unmount()

    const busy = mountCard(makeCard('queue_work'), { busy: true })
    expect(
      (busy.get('[data-testid="chat-card-confirm"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    expect(
      (busy.get('[data-testid="chat-card-cancel"]').element as HTMLButtonElement).disabled,
    ).toBe(true)
    await busy.get('[data-testid="chat-card-confirm"]').trigger('click')
    await busy.get('[data-testid="chat-card-cancel"]').trigger('click')
    expect(busy.emitted('confirm')).toBeUndefined()
    expect(busy.emitted('cancel')).toBeUndefined()
    busy.unmount()
  })

  it('the tool card carries no confirm: it is answered on its decision (FR-CHT-003)', () => {
    // title: null — the kind-name fallback is what is under test here
    const w = mountCard(makeCard('approve_deny_tool', { state: 'proposed', title: null }))
    expect(w.find('[data-testid="chat-card-actions"]').exists()).toBe(false)
    expect(w.find('[data-testid="chat-card-confirm"]').exists()).toBe(false)
    expect(w.find('[data-testid="chat-card-cancel"]').exists()).toBe(false)
    // title and rows still render
    expect(w.get('[data-testid="chat-card-title"]').text()).toBe('Approve / deny tool')
    expect(w.findAll('[data-testid="chat-card-row"]')).toHaveLength(2)
    w.unmount()
  })
})
