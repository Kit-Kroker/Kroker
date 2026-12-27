import { defineProfiles } from '../../profile'
import ConsoleSidebar from './ConsoleSidebar.vue'

export default defineProfiles({
  component: 'console_sidebar',
  group: 'Shell',
  target: ConsoleSidebar,
  profiles: [
    {
      name: 'default',
      summary: 'Active project with grouped chats, badges, and 2 agents online.',
      props: {
        projects: [
          {
            id: 'prj_billing_01',
            name: 'Billing',
            description: 'Invoices, dunning and gateway',
            colour: 'var(--status-running)',
          },
          {
            id: 'prj_search_01',
            name: 'Search',
            description: 'Search over runs and Brain',
            colour: 'var(--status-waiting)',
          },
        ],
        selectedProjectId: 'prj_billing_01',
        canCreateProject: true,
        navItems: [
          { id: 'inbox', label: 'Inbox', to: '/inbox', badge: 2, active: true },
          { id: 'work', label: 'Work', to: '/work', badge: 4 },
          { id: 'artifacts', label: 'Artifacts', to: '/artifacts' },
          { id: 'brain', label: 'Brain', to: '/brain' },
          { id: 'factory', label: 'Factory', to: '/factory' },
          { id: 'lab', label: 'Lab', to: '/lab', indented: true },
          { id: 'automations', label: 'Automations', to: '/automations' },
          { id: 'metrics', label: 'Metrics', to: '/metrics' },
        ],
        agentsOnline: 2,
        chats: [
          {
            id: 'cht_2',
            title: 'Review API key rotation',
            status: 'running',
            needsYou: false,
            tooltip: 'chat · running · 5m',
          },
          {
            id: 'cht_1',
            title: 'Rate-limit public API',
            subtitle: 'BIL-142',
            status: 'waiting',
            needsYou: true,
            tooltip: 'Linear · waiting · 12m',
          },
          {
            id: 'cht_3',
            title: 'Export CSV schema fix',
            status: 'completed',
            closed: true,
            tooltip: 'GitHub · completed · 1d',
          },
        ],
        theme: 'dark',
        settingsLabel: 'Instance settings',
      },
    },
    {
      name: 'all-projects-pinned',
      summary: 'All projects selected, pinned chat, and unknown outcome chip.',
      props: {
        projects: [{ id: 'prj_billing_01', name: 'Billing' }],
        selectedProjectId: null,
        canCreateProject: false,
        navItems: [
          { id: 'inbox', label: 'Inbox', to: '/inbox', badge: 0 },
          { id: 'work', label: 'Work', to: '/work', badge: 1 },
        ],
        agentsOnline: 0,
        chats: [
          {
            id: 'cht_pin',
            title: 'Release readiness checklist',
            status: 'queued',
            pinned: true,
          },
          {
            id: 'cht_unk',
            title: 'Custom pipeline phase',
            status: 'custom_hold',
          },
        ],
        theme: 'light',
        settingsLabel: 'Settings',
      },
    },
    {
      name: 'company',
      summary: 'v14 sidebar: company name, glyphs, waiting badge, new chat active.',
      props: {
        companyName: 'Acme',
        newChatActive: true,
        projects: [
          { id: 'prj_billing_01', name: 'Billing', colour: 'var(--status-running)' },
          { id: 'prj_search_01', name: 'Search', colour: 'var(--status-waiting)' },
        ],
        selectedProjectId: 'prj_billing_01',
        canCreateProject: true,
        navItems: [
          {
            id: 'inbox',
            label: 'Inbox',
            to: '/inbox',
            badge: 2,
            glyph: '◉',
            waiting: true,
            active: true,
          },
          { id: 'work', label: 'Work', to: '/work', glyph: '▦' },
          { id: 'artifacts', label: 'Artifacts', to: '/artifacts', glyph: '❐' },
          { id: 'brain', label: 'Brain', to: '/brain', glyph: '◈' },
          { id: 'factory', label: 'Factory', to: '/factory', glyph: '⌥' },
          { id: 'lab', label: 'Lab', to: '/lab', glyph: '⚗', indented: true },
          { id: 'automations', label: 'Automations', to: '/automations', glyph: '↻' },
          { id: 'metrics', label: 'Metrics', to: '/metrics', glyph: '∿' },
        ],
        agentsOnline: 2,
        chats: [
          {
            id: 'cht_needs',
            title: 'Rate-limit public API',
            subtitle: 'LIN-418',
            status: 'waiting',
            needsYou: true,
            tooltip: 'linear · waiting on you · 3h',
          },
          {
            id: 'cht_run',
            title: 'Sweep the billing cron jobs',
            status: 'running',
            tooltip: 'console · running · 30m',
          },
          {
            id: 'cht_done',
            title: 'Export CSV schema fix',
            status: 'completed',
            closed: true,
            tooltip: 'github · completed · 2d',
          },
        ],
        theme: 'dark',
        settingsLabel: 'Instance settings',
      },
    },
  ],
})
