import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import ChatHeader from './ChatHeader.vue'

// T1503 (FR-CHT-001) RED: the chat header bar. Props: title, visibility
// ('project' | 'participants_only'), projectName, pinned, members
// (Principal[]). Emits pin. Stable hooks: chat-header, chat-title,
// chat-visibility-chip, chat-pin-btn, chat-member (one per participant).

const MEMBERS = [
  { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' },
  { id: 'usr_dana_01', kind: 'person', display_name: 'Dana Reed' },
  { id: 'kroker', kind: 'kroker', display_name: 'Kroker' },
]

const mountHeader = (
  props: Partial<{
    title: string
    visibility: 'project' | 'participants_only'
    projectName: string
    pinned: boolean
    members: typeof MEMBERS
  }> = {},
) =>
  mount(ChatHeader, {
    props: {
      title: 'Retry Linear webhooks',
      visibility: 'project',
      projectName: 'Billing',
      pinned: false,
      members: MEMBERS,
      ...props,
    },
  })

describe('ChatHeader', () => {
  it('renders the title, the project chip, and the pin button', () => {
    const w = mountHeader()
    expect(w.get('[data-testid="chat-title"]').text()).toBe('Retry Linear webhooks')
    expect(w.get('[data-testid="chat-visibility-chip"]').text()).toBe('Billing · project')
    expect(w.get('[data-testid="chat-pin-btn"]').text()).toBe('Pin')
    w.unmount()
  })

  it('the chip reads Only people here for a participants-only thread', () => {
    const w = mountHeader({ visibility: 'participants_only' })
    expect(w.get('[data-testid="chat-visibility-chip"]').text()).toBe('Only people here')
    w.unmount()
  })

  it('the pin button flips between Pin and Unpin with the pinned prop and emits pin', async () => {
    const w = mountHeader({ pinned: false })
    await w.get('[data-testid="chat-pin-btn"]').trigger('click')
    expect(w.emitted('pin')).toHaveLength(1)
    w.unmount()

    const pinned = mountHeader({ pinned: true })
    expect(pinned.get('[data-testid="chat-pin-btn"]').text()).toBe('Unpin')
    pinned.unmount()
  })

  it('renders one 26px member per participant with the avatar initials', () => {
    const w = mountHeader()
    const members = w.findAll('[data-testid="chat-member"]')
    expect(members).toHaveLength(3)
    expect(members.map((m) => m.text())).toEqual(['AM', 'DR', 'K'])
    w.unmount()
  })

  it('the title renders as an h1', () => {
    const w = mountHeader()
    expect(w.get('[data-testid="chat-title"]').element.tagName).toBe('H1')
    w.unmount()
  })
})
