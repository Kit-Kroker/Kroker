import { afterEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useMswServer } from '../../api/msw.node'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import ChatDock from './ChatDock.vue'

// T1506 RED: the chat dock (Mod+J; v14 §2.2; FR-CHT-010; P:2525-2583).
// Root section[data-testid=chat-dock] with aria-label 'Chat'; the title is
// the shown thread's title from the sidebar list, or exactly 'Chat';
// 'Open full' closes the dock and routes to the thread; the × closes it
// (aria-label 'Close chat'); the body holds the COMPACT chat view and no
// full chat header. Geometry (P:2526-2532) is the fidelity tier's job.

type Thread = components['schemas']['Thread']

const server = useMswServer()

const THREAD: Thread = {
  id: 'thr_first',
  project_id: 'prj_billing_01',
  title: 'Retry Linear webhooks',
  visibility: 'project',
  pinned: false,
  participants: [],
  run_id: null,
  created_at: '2026-01-15T08:00:00Z',
  last_message_at: '2026-01-15T09:00:00Z',
}

const mounted: Array<{ unmount(): void }> = []
afterEach(() => {
  for (const w of mounted.splice(0)) w.unmount()
})

function mountDock(
  opts: { open?: boolean; threadId?: string | null; threads?: Thread[]; attach?: boolean } = {},
) {
  const pinia = createPinia()
  setActivePinia(pinia)
  // the dock shows only for a signed-in principal who may write; the
  // composer inside the compact view needs the same
  const auth = useAuthStore()
  auth.status = 'authenticated'
  auth.me = {
    principal: { id: 'usr_pat_01', kind: 'person', display_name: 'Pat' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: 'var(--accent)' },
        description: 'Billing service',
        role: 'developer',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  }
  const ui = useUiStore()
  const shell = useShellStore()
  shell.threads = opts.threads ?? [THREAD]
  ui.chatDockOpen = opts.open ?? true
  ui.chatDockThreadId = opts.threadId === undefined ? null : opts.threadId

  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/chat/:id?', component: { template: '<div />' } },
      { path: '/home', component: { template: '<div />' } },
    ],
  })

  const wrapper = mount(ChatDock, {
    global: { plugins: [pinia, router] },
    attachTo: opts.attach ? document.body : undefined,
  })
  mounted.push(wrapper)
  return { wrapper, router, ui }
}

describe('ChatDock', () => {
  it('renders nothing while the dock is closed', () => {
    const { wrapper } = mountDock({ open: false })
    expect(wrapper.find('[data-testid="chat-dock"]').exists()).toBe(false)
    wrapper.unmount()
    mounted.pop()
  })

  it('the open dock carries aria-label Chat and shows the thread title', () => {
    const { wrapper } = mountDock()
    const root = wrapper.get('[data-testid="chat-dock"]')
    expect(root.attributes('aria-label')).toBe('Chat')
    expect(root.element.tagName).toBe('SECTION')
    expect(wrapper.get('[data-testid="chat-dock-title"]').text()).toBe('Retry Linear webhooks')
    wrapper.unmount()
    mounted.pop()
  })

  it('a thread without a title, and no thread at all, read Chat', () => {
    const titled = mountDock({ threads: [{ ...THREAD, title: null }] })
    expect(titled.wrapper.get('[data-testid="chat-dock-title"]').text()).toBe('Chat')
    titled.wrapper.unmount()
    mounted.pop()

    const empty = mountDock({ threads: [] })
    expect(empty.wrapper.get('[data-testid="chat-dock-title"]').text()).toBe('Chat')
    empty.wrapper.unmount()
    mounted.pop()
  })

  it("'Open full' closes the dock and lands on /chat/<id>, or on /chat", async () => {
    const { wrapper, router, ui } = mountDock()
    await wrapper.get('[data-testid="chat-dock-open-full"]').trigger('click')
    await flushPromises()
    expect(ui.chatDockOpen).toBe(false)
    expect(router.currentRoute.value.path).toBe('/chat/thr_first')
    wrapper.unmount()
    mounted.pop()

    const bare = mountDock({ threads: [] })
    await bare.wrapper.get('[data-testid="chat-dock-open-full"]').trigger('click')
    await flushPromises()
    expect(bare.router.currentRoute.value.path).toBe('/chat')
    expect(bare.ui.chatDockOpen).toBe(false)
    bare.wrapper.unmount()
    mounted.pop()
  })

  it('the × button closes the dock and carries aria-label Close chat', async () => {
    const { wrapper, ui } = mountDock()
    const close = wrapper.get('[data-testid="chat-dock-close"]')
    expect(close.attributes('aria-label')).toBe('Close chat')
    expect(close.text()).toBe('×')
    await close.trigger('click')
    expect(ui.chatDockOpen).toBe(false)
    wrapper.unmount()
    mounted.pop()
  })

  it('the body holds the compact chat view and no full chat header', async () => {
    const { wrapper } = mountDock()
    await flushPromises()
    // the compact ChatView lives inside the dock
    expect(wrapper.find('[data-testid="p7-chat-view"]').exists()).toBe(true)
    // the dock shows thread and composer with its hint
    expect(wrapper.find('[data-testid="chat-messages"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="chat-composer"]').exists()).toBe(true)
    expect(wrapper.find('[data-testid="chat-composer-hint"]').exists()).toBe(true)
    // the full chat header is NOT rendered inside the dock
    expect(wrapper.find('[data-testid="chat-header"]').exists()).toBe(false)
    wrapper.unmount()
    mounted.pop()
  })
})

// T2204 K5 (NFR-P7-12): opening the dock moves focus to its message input;
// Escape on the dock closes it and focus returns to where it was.
describe('ChatDock keyboard (T2204)', () => {
  it('opening the dock focuses the composer input', async () => {
    const { wrapper } = mountDock({ open: true, attach: true })
    await flushPromises()
    const input = wrapper.find('[data-testid="chat-composer-input"]')
    expect(input.exists()).toBe(true)
    expect(document.activeElement).toBe(input.element)
    wrapper.unmount()
    mounted.pop()
  })

  it('closing the dock returns focus to where it was', async () => {
    const opener = document.createElement('button')
    document.body.appendChild(opener)
    const { wrapper, ui } = mountDock({ open: false, attach: true })
    opener.focus()
    ui.toggleChatDock('thr_1')
    await flushPromises()
    expect(document.activeElement).not.toBe(opener)
    ui.closeChatDock()
    await flushPromises()
    expect(document.activeElement).toBe(opener)
    wrapper.unmount()
    mounted.pop()
    opener.remove()
  })
})
