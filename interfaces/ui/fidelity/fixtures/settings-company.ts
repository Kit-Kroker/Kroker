import type { Body, Scenario } from './index'

// T1908: the company pages' state (v14 §§13.2, 16.4; FR-CON-001..003,
// FR-CON-010..013, FR-ID-060/061; FR-X-018). Two connections, the model
// sources, the month budgets and the plane health, over the directory.

type Connections = Body<'/connections'>
type Budgets = Body<'/budgets'>

const connections: Connections = {
  items: [
    {
      id: 'con_github',
      kind: 'github',
      scopes: ['repo', 'workflow'],
      egress_host: 'github.com',
      secret_ref: 'ref/github',
      status: 'connected',
      etag: '"con-gh-1"',
      detail: 'The token is current.',
      connected_by: 'usr_ann_01',
      projects: [
        { id: 'prj_billing_01', name: 'Billing' },
        { id: 'prj_search_01', name: 'Search' },
      ],
    },
    {
      id: 'con_slack',
      kind: 'slack',
      scopes: ['chat:write'],
      egress_host: 'slack.com',
      secret_ref: 'ref/slack',
      status: 'needs_attention',
      etag: '"con-sl-1"',
      detail: 'The token expired.',
      connected_by: 'usr_ann_01',
      projects: [],
    },
  ],
  page: { next_cursor: null },
}

const people = {
  items: [
    {
      id: 'usr_ann_01',
      email: 'ann@kroker.io',
      display_name: 'Ann Martin',
      title: 'Engineering manager',
      projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'tech_lead' }],
    },
    {
      id: 'usr_finn_01',
      email: 'finn@kroker.io',
      display_name: 'Finn',
      title: null,
      projects: [],
    },
  ],
  next_cursor: null,
}

const budgets: Budgets = {
  items: [
    {
      scope: 'company',
      month: '2026-01',
      cap: { amount: 2000, currency: 'USD' },
      used: { amount: 500, currency: 'USD' },
    },
    {
      scope: 'project',
      project: { id: 'prj_billing_01', name: 'Billing' },
      month: '2026-01',
      cap: { amount: 800, currency: 'USD' },
      used: { amount: 800, currency: 'USD' },
    },
  ],
  etag: '"budgets-1"',
}

const models = {
  items: [
    {
      id: 'src_zai',
      kind: 'api_key',
      masked_credential: 'sk-…3f9a',
      models: ['glm-5.3', 'glm-5.3-air'],
      data_terms: 'Prompts are not retained.',
      spend_30d: { amount: 1873.4, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-02T09:00:00Z',
      projects: [
        { id: 'prj_billing_01', name: 'Billing' },
        { id: 'prj_search_01', name: 'Search' },
      ],
    },
    {
      id: 'src_plan',
      kind: 'coding_plan',
      models: ['claude-sonnet'],
      spend_30d: { amount: 240, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-05T09:00:00Z',
      projects: [],
    },
  ],
  page: { next_cursor: null },
}

const routing = {
  items: [
    { role: 'developer', model: 'glm-5.3-air', source: 'src_zai' },
    { role: 'reviewer', model: 'glm-5.3-air', source: 'src_zai' },
  ],
  check: {
    ok: false,
    findings: [
      {
        role: 'reviewer',
        detail: 'reviewer shares weights with developer',
        fix: { model: 'glm-5.3', source: 'src_zai' },
      },
    ],
  },
  etag: '"rt-1"',
}

/** T1908 company state: integrations, models and keys, budgets, people. */
export const settingsCompany: Record<'ok', Scenario> = {
  ok: {
    // connection.manage and budget.edit are the company Owner's
    'GET /me': {
      status: 200,
      body: {
        principal: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' },
        projects: [
          {
            project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
            description: 'Invoices, dunning and the billing gateway',
            role: 'owner',
          },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      },
    },
    'GET /connections': { status: 200, body: connections },
    'GET /people': { status: 200, body: people },
    'GET /budgets': { status: 200, body: budgets },
    'GET /models': { status: 200, body: models },
    'GET /models/routing': { status: 200, body: routing },
  },
}
