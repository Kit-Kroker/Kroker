import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import ChatMessage from './ChatMessage.vue'

// T1503 (FR-CHT-001) RED: one chat message. Props: message; the default
// slot holds an attached card. Stable hooks: chat-message (root, class
// msg-<kind>), chat-avatar (not rendered for system), and the body/head
// structure. Kinds: person, kroker, agent, system; a card message is a
// Kroker message.

type Message = components['schemas']['Message']

const ANN = { id: 'usr_ann_01', kind: 'person' as const, display_name: 'Ann Martin' }
const KROKER = { id: 'kroker', kind: 'kroker' as const }

const mountMessage = (message: Message, slot = '') =>
  mount(ChatMessage, {
    props: { message },
    slots: slot ? { default: slot } : undefined,
  })

describe('ChatMessage', () => {
  it('a person message shows the avatar initials, the name, and both lines', () => {
    const w = mountMessage({
      id: 'msg_1',
      thread_id: 'thr_1',
      kind: 'person',
      principal: ANN,
      text: 'First line\nSecond line',
      created_at: '2026-01-15T09:02:00Z',
    })
    expect(w.find('[data-testid="chat-message"]').classes()).toContain('msg-person')
    expect(w.get('[data-testid="chat-avatar"]').text()).toBe('AM')
    expect(w.text()).toContain('Ann Martin')
    // the two lines survive: pre-line keeps the break in the text
    expect(w.get('[data-testid="chat-message"]').text()).toContain('First line')
    expect(w.get('[data-testid="chat-message"]').text()).toContain('Second line')
    w.unmount()
  })

  it('a kroker message names Kroker with the K avatar even without a principal', () => {
    const w = mountMessage({
      id: 'msg_2',
      thread_id: 'thr_1',
      kind: 'kroker',
      principal: null,
      text: 'Here is the plan.',
      created_at: '2026-01-15T09:04:00Z',
    })
    expect(w.find('[data-testid="chat-message"]').classes()).toContain('msg-kroker')
    expect(w.get('[data-testid="chat-avatar"]').text()).toBe('K')
    expect(w.text()).toContain('Kroker')
    w.unmount()
  })

  it('an agent message names agent, harness and task in the role slot', () => {
    const w = mountMessage({
      id: 'msg_3',
      thread_id: 'thr_1',
      kind: 'agent',
      principal: { id: 'ses_dev_01', kind: 'agent_session', display_name: 'dev agent' },
      text: 'Patch is up.',
      created_at: '2026-01-15T09:07:00Z',
      agent: { agent: 'dev agent', harness: 'opencode', task: 'T-04' },
    })
    expect(w.find('[data-testid="chat-message"]').classes()).toContain('msg-agent')
    expect(w.text()).toContain('dev agent · opencode · T-04')
    w.unmount()
  })

  it('a system message renders the bullet line without an avatar', () => {
    const w = mountMessage({
      id: 'msg_4',
      thread_id: 'thr_1',
      kind: 'system',
      principal: null,
      text: 'Run r-4182 started from the confirmed card.',
      created_at: '2026-01-15T09:08:00Z',
    })
    expect(w.find('[data-testid="chat-message"]').classes()).toContain('msg-system')
    expect(w.find('[data-testid="chat-avatar"]').exists()).toBe(false)
    expect(w.text()).toContain('•')
    expect(w.text()).toContain('Run r-4182 started from the confirmed card.')
    w.unmount()
  })

  it('a card message is a Kroker message rendering the card in its slot', () => {
    const w = mountMessage(
      {
        id: 'msg_5',
        thread_id: 'thr_1',
        kind: 'card',
        principal: KROKER,
        text: 'Here is the plan.',
        created_at: '2026-01-15T09:04:00Z',
        card: {
          id: 'crd_1',
          thread_id: 'thr_1',
          kind: 'queue_work',
          title: 'Queue work',
          rows: [],
          action: { kind: 'queue_work', arguments: {} },
          state: 'proposed',
          confirmed_by: null,
          confirmed_at: null,
        },
      },
      '<div data-testid="slotted-card">CARD</div>',
    )
    expect(w.find('[data-testid="chat-message"]').classes()).toContain('msg-card')
    expect(w.get('[data-testid="chat-avatar"]').text()).toBe('K')
    expect(w.get('[data-testid="slotted-card"]').text()).toBe('CARD')
    w.unmount()
  })

  it('the time renders as local 24-hour HH:MM', () => {
    const w = mountMessage({
      id: 'msg_6',
      thread_id: 'thr_1',
      kind: 'person',
      principal: ANN,
      text: 'hello',
      created_at: '2026-01-15T09:02:00Z',
    })
    const at = new Date('2026-01-15T09:02:00Z')
    const hh = String(at.getHours()).padStart(2, '0')
    const mm = String(at.getMinutes()).padStart(2, '0')
    expect(w.text()).toContain(`${hh}:${mm}`)
    expect(w.text()).not.toContain('T09:02')
    w.unmount()
  })
})
