import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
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

  it('renders agents online count and emits click', async () => {
    // clause: CONSOLE_SIDEBAR-5
    const w = mount(ConsoleSidebar, { props: baseProps })
    const btn = w.find('[data-testid="agents-online"]')
    expect(btn.text()).toContain('2 agents online')
    await btn.trigger('click')
    expect(w.emitted('openConnectedAgents')).toHaveLength(1)
  })

  it('renders footer project icons, settings label, and theme toggle', async () => {
    // clause: CONSOLE_SIDEBAR-6
    const w = mount(ConsoleSidebar, { props: baseProps })
    expect(w.find('[data-testid="project-icon-prj_billing_01"]').classes()).toContain('is-current')
    expect(w.find('[data-testid="project-icon-all"]').text()).toBe('∗')
    expect(w.find('[data-testid="project-icon-new"]').text()).toBe('+')
    expect(w.find('[data-testid="sidebar-settings"]').text()).toBe('Instance settings')

    await w.find('[data-testid="sidebar-theme-toggle"]').trigger('click')
    expect(w.emitted('toggleTheme')).toHaveLength(1)
  })
})
