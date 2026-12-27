import { describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import ConsoleSidebar from './ConsoleSidebar.vue'

const baseProps = {
  projects: [
    { id: 'prj_billing_01', name: 'Billing', description: 'Invoices and gateway' },
    { id: 'prj_search_01', name: 'Search', description: 'Search and recall' },
  ],
  selectedProjectId: 'prj_billing_01',
  canCreateProject: true,
  navItems: [
    { id: 'inbox', label: 'Inbox', to: '/inbox', badge: 3, active: true },
    { id: 'factory', label: 'Factory', to: '/factory' },
    { id: 'lab', label: 'Lab', to: '/lab', indented: true },
  ],
  agentsOnline: 2,
  chats: [
    { id: 'c_run', title: 'Background refactor', status: 'running', needsYou: false },
    {
      id: 'c_wait',
      title: 'Approve rate limits',
      subtitle: 'BIL-42',
      status: 'waiting',
      needsYou: true,
    },
    { id: 'c_done', title: 'Old migration', status: 'completed', closed: true },
  ],
  theme: 'dark' as const,
  settingsLabel: 'Instance settings',
}

describe('ConsoleSidebar', () => {
  it('renders sidebar shell, badges, and indented Lab item', () => {
    // clause: CONSOLE_SIDEBAR-1
    const w = mount(ConsoleSidebar, { props: baseProps })
    expect(w.find('aside.cmp-console-sidebar').exists()).toBe(true)
    expect(w.find('[data-testid="nav-badge-inbox"]').text()).toBe('3')
    expect(w.find('[data-testid="sidebar-nav-lab"]').classes()).toContain('is-indented')
  })

  it('opens project switcher menu and emits selected project', async () => {
    // clause: CONSOLE_SIDEBAR-2
    const w = mount(ConsoleSidebar, { props: baseProps })
    await w.find('[data-testid="project-switcher"]').trigger('click')
    expect(w.find('[data-testid="project-menu"]').exists()).toBe(true)
    expect(w.find('[data-testid="new-project-action"]').exists()).toBe(true)

    await w.find('[data-testid="project-option-all"]').trigger('click')
    expect(w.emitted('selectProject')).toEqual([[null]])
    expect(w.find('[data-testid="project-menu"]').exists()).toBe(false)
  })

  it('groups chats, sorts needs-me first in Today, and filters by search', async () => {
    // clause: CONSOLE_SIDEBAR-3
    const w = mount(ConsoleSidebar, { props: baseProps })
    expect(w.find('[data-testid="chat-group-pinned"]').text()).toContain(
      'Pin a chat from its header',
    )
    const todayRows = w.findAll('[data-testid="chat-group-today"] .chat-row')
    expect(todayRows.map((r) => r.attributes('data-testid'))).toEqual([
      'chat-row-c_wait',
      'chat-row-c_run',
    ])
    expect(todayRows[0].find('.you-badge').text()).toBe('you')
    expect(w.find('[data-testid="chat-group-earlier"]').text()).toContain('Old migration')

    await w.find('[data-testid="chat-search"]').setValue('BIL-42')
    expect(w.findAll('.chat-row')).toHaveLength(1)

    await w.find('[data-testid="chat-search"]').setValue('does-not-exist')
    expect(w.find('[data-testid="chat-search-empty"]').text()).toBe('No chat matches.')
  })

  it('maps outcomes to status pips and renders unknown status chip', () => {
    // clause: CONSOLE_SIDEBAR-4
    // T1401: chat threads without a run carry the status 'chat' — a known
    // pending state without the unknown chip; 'queued' keeps its own pip.
    const w = mount(ConsoleSidebar, {
      props: {
        ...baseProps,
        chats: [
          { id: 'c1', title: 'Queued', status: 'queued' },
          { id: 'c2', title: 'Escalated', status: 'escalated' },
          { id: 'c3', title: 'Unknown', status: 'custom_hold' },
          { id: 'c4', title: 'Plain chat', status: 'chat' },
        ],
      },
    })
    expect(w.find('[data-testid="chat-row-c1"] .cmp-status-pip').classes()).toContain(
      'cmp-status-pip-queued',
    )
    expect(w.find('[data-testid="chat-row-c2"] .cmp-status-pip').classes()).toContain(
      'cmp-status-pip-failed',
    )
    expect(w.find('[data-testid="chat-row-c3"] .cmp-status-pip').classes()).toContain(
      'cmp-status-pip-pending',
    )
    expect(w.find('[data-testid="chat-row-c3"] .chat-unknown-status').text()).toBe('custom_hold')
    expect(w.find('[data-testid="chat-row-c4"] .cmp-status-pip').classes()).toContain(
      'cmp-status-pip-pending',
    )
    expect(w.find('[data-testid="chat-row-c4"] .chat-unknown-status').exists()).toBe(false)
  })

  it('the switcher face shows the company and the selected project', () => {
    // clause: CONSOLE_SIDEBAR-2
    const w = mount(ConsoleSidebar, {
      props: { ...baseProps, companyName: 'Acme' },
    })
    expect(w.find('.switcher-label').text()).toBe('Kroker · Acme')
    expect(w.find('.switcher-project-name').text()).toBe('Billing')

    const all = mount(ConsoleSidebar, { props: { ...baseProps, selectedProjectId: null } })
    expect(all.find('.switcher-label').text()).toBe('Kroker')
    expect(all.find('.switcher-project-name').text()).toBe('All projects')
  })

  it('new chat is first, active when newChatActive, and emits newChat', async () => {
    // clause: CONSOLE_SIDEBAR-7
    const w = mount(ConsoleSidebar, {
      props: {
        ...baseProps,
        newChatActive: true,
        navItems: [
          { id: 'inbox', label: 'Inbox', to: '/inbox', glyph: '◉' },
          { id: 'work', label: 'Work', to: '/work', glyph: '▦' },
        ],
      },
    })
    const newChat = w.find('[data-testid="new-chat"]')
    expect(newChat.classes()).toContain('is-active')
    expect(newChat.find('.nav-glyph').text()).toBe('+')
    await newChat.trigger('click')
    expect(w.emitted('newChat')).toHaveLength(1)
    // the inbox row renders its glyph
    expect(w.find('[data-testid="sidebar-nav-inbox"] .nav-glyph').text()).toBe('◉')
    expect(w.find('[data-testid="sidebar-nav-work"] .nav-glyph').text()).toBe('▦')
  })

  it('the inbox badge is a waiting badge', () => {
    // clause: CONSOLE_SIDEBAR-7
    const w = mount(ConsoleSidebar, {
      props: {
        ...baseProps,
        navItems: [{ id: 'inbox', label: 'Inbox', to: '/inbox', badge: 2, waiting: true }],
      },
    })
    expect(w.find('[data-testid="nav-badge-inbox"]').classes()).toContain('is-waiting')
  })

  it('agents online shows a square marker, not a bullet character', () => {
    // clause: CONSOLE_SIDEBAR-5
    const w = mount(ConsoleSidebar, { props: { ...baseProps, agentsOnline: 2 } })
    expect(w.find('[data-testid="agents-online"] .online-square').exists()).toBe(true)
    expect(w.find('[data-testid="agents-online"]').text()).not.toContain('●')
    expect(w.find('[data-testid="agents-online"]').text()).toContain('2 agents online')
  })

  it('the search promises to filter chats', () => {
    // clause: CONSOLE_SIDEBAR-8
    const w = mount(ConsoleSidebar, { props: { ...baseProps } })
    expect(w.find('[data-testid="chat-search"]').attributes('placeholder')).toBe('Search chats…')
    expect(w.find('.search-icon').text()).toBe('⌕')
  })

  it('the project menu has a heading and describes All projects', async () => {
    // clause: CONSOLE_SIDEBAR-3
    const w = mount(ConsoleSidebar, { props: { ...baseProps } })
    await w.find('[data-testid="project-switcher"]').trigger('click')
    expect(w.find('.menu-heading').text()).toBe('Projects')
    const all = w.find('[data-testid="project-option-all"]')
    expect(all.find('.project-name').text()).toBe('All projects')
    expect(all.find('.project-desc').text()).toBe('Everything you can see')
  })

  it('chat group titles carry a mono count of their rows', () => {
    // clause: CONSOLE_SIDEBAR-9
    const w = mount(ConsoleSidebar, { props: { ...baseProps } })
    const today = w.find('[data-testid="chat-group-today"] .chat-group-title')
    expect(today.find('.chat-group-count').text()).toBe('2')
  })

  it('the footer carries a gear and a theme glyph with names', () => {
    // clause: CONSOLE_SIDEBAR-6
    const w = mount(ConsoleSidebar, {
      props: { ...baseProps, settingsLabel: 'Instance settings' },
    })
    const gear = w.find('[data-testid="sidebar-settings"]')
    expect(gear.text()).toBe('⚙')
    expect(gear.attributes('aria-label')).toBe('Instance settings')
    expect(gear.attributes('title')).toBe('Instance settings')
    const theme = w.find('[data-testid="sidebar-theme-toggle"]')
    expect(theme.text()).toBe('☾')
    expect(theme.attributes('aria-label')).toBe('Switch to light theme')

    const light = mount(ConsoleSidebar, {
      props: { ...baseProps, theme: 'light', settingsLabel: 'Instance settings' },
    })
    expect(light.find('[data-testid="sidebar-theme-toggle"]').text()).toBe('☀')
    expect(light.find('[data-testid="sidebar-theme-toggle"]').attributes('aria-label')).toBe(
      'Switch to dark theme',
    )
  })

  it('renders agents online count and emits click', async () => {
    // clause: CONSOLE_SIDEBAR-5
    const w = mount(ConsoleSidebar, { props: baseProps })
    const btn = w.find('[data-testid="agents-online"]')
    expect(btn.text()).toContain('2 agents online')
    await btn.trigger('click')
    expect(w.emitted('openConnectedAgents')).toHaveLength(1)
  })

  it('renders footer project icons, settings gear, and theme toggle', async () => {
    // clause: CONSOLE_SIDEBAR-6
    const w = mount(ConsoleSidebar, { props: baseProps })
    expect(w.find('[data-testid="project-icon-prj_billing_01"]').classes()).toContain('is-current')
    expect(w.find('[data-testid="project-icon-all"]').text()).toBe('∗')
    expect(w.find('[data-testid="project-icon-new"]').text()).toBe('+')
    // the settings affordance is now a gear: the label moves to the name
    expect(w.find('[data-testid="sidebar-settings"]').text()).toBe('⚙')
    expect(w.find('[data-testid="sidebar-settings"]').attributes('aria-label')).toBe(
      'Instance settings',
    )

    await w.find('[data-testid="sidebar-theme-toggle"]').trigger('click')
    expect(w.emitted('toggleTheme')).toHaveLength(1)
  })
})

// T2204 K4 (NFR-P7-12): the project switcher is keyboard-closeable and the
// focus returns to the switcher button.
describe('ConsoleSidebar project switcher keyboard (T2204)', () => {
  it('Escape closes the switcher menu and focus returns to the switcher', async () => {
    // clause: CONSOLE_SIDEBAR-6
    const w = mount(ConsoleSidebar, { props: baseProps, attachTo: document.body })
    const switcher = w.get('[data-testid="project-switcher"]')
    await switcher.trigger('click')
    await flushPromises()
    const menu = document.querySelector('[data-testid="project-menu"]')
    expect(menu, 'the switcher menu opens').not.toBeNull()
    ;(switcher.element as HTMLElement).focus()
    switcher.element.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    expect(w.find('[data-testid="project-menu"]').exists()).toBe(false)
    expect(document.activeElement?.getAttribute('data-testid')).toBe('project-switcher')
    w.unmount()
  })
})
