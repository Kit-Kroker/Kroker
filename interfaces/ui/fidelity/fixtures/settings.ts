import type { Body, Scenario } from './index'

// T1906: the settings project pages' state (v14 §§13, 13.1; FR-ID-012..015,
// FR-ID-020..024; FR-X-018). Billing's members, its decision routing, its
// bindings and the company's connections, plus the directory.

type Members = Body<'/projects/{project_id}/members'>
type Deciders = Body<'/projects/{project_id}/deciders'>
type Bindings = Body<'/projects/{project_id}/bindings'>
type Connections = Body<'/connections'>

const members: Members = {
  items: [
    {
      id: 'mem_1',
      person: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann Martin' },
      role: 'tech_lead',
      etag: '"mem-1"',
    },
    {
      id: 'mem_2',
      person: { id: 'usr_tess_01', kind: 'person', display_name: 'Tess' },
      role: 'developer',
      etag: '"mem-2"',
    },
    {
      id: 'mem_3',
      person: { id: 'usr_finn_01', kind: 'person', display_name: 'Finn' },
      role: 'viewer',
      etag: '"mem-3"',
    },
  ],
  next_cursor: null,
}

const deciders: Deciders = {
  project_id: 'prj_billing_01',
  mappings: [
    { decision_kind: 'gate.plan', role: 'tech_lead', held: true },
    { decision_kind: 'gate.merge', role: 'owner', held: true },
    { decision_kind: 'gate.task', role: 'qa', held: false },
  ],
}

const bindings: Bindings = {
  items: [
    { connection: 'con_github', kind: 'github', resource: 'kroker/api' },
    { connection: 'con_slack', kind: 'slack', resource: '#kroker-alerts' },
    { connection: 'con_sentry', kind: 'sentry', resource: 'kroker' },
  ],
  etag: '"bind-1"',
}

const connections: Connections = {
  items: [
    {
      id: 'con_github',
      kind: 'github',
      scopes: ['repo'],
      egress_host: 'github.com',
      secret_ref: 'ref/github',
      status: 'connected',
      etag: '"con-1"',
      detail: 'Connected',
      connected_by: 'usr_ann_01',
      projects: [{ id: 'prj_billing_01', name: 'Billing' }],
    },
    {
      id: 'con_slack',
      kind: 'slack',
      scopes: ['chat:write'],
      egress_host: 'slack.com',
      secret_ref: 'ref/slack',
      status: 'needs_attention',
      etag: '"con-2"',
      detail: 'The token expired.',
      connected_by: 'usr_ann_01',
      projects: [],
    },
    {
      id: 'con_sentry',
      kind: 'sentry',
      scopes: ['events:read'],
      egress_host: 'sentry.io',
      secret_ref: 'ref/sentry',
      status: 'not_connected',
      etag: '"con-3"',
      detail: 'Not connected.',
      connected_by: 'usr_ann_01',
      projects: [],
    },
  ],
  page: { next_cursor: null },
}

const people = {
  items: [
    {
      id: 'usr_tess_01',
      email: 'tess@kroker.io',
      display_name: 'Tess',
      title: 'Staff engineer',
      projects: [{ project: { id: 'prj_billing_01', name: 'Billing' }, role: 'developer' }],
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

/** T1906 settings project state: members, deciders, bindings, connections. */
export const settingsOk: Record<'ok', Scenario> = {
  ok: {
    'GET /projects/{project_id}/members': { status: 200, body: members },
    'GET /projects/{project_id}/deciders': { status: 200, body: deciders },
    'GET /projects/{project_id}/bindings': { status: 200, body: bindings },
    'GET /connections': { status: 200, body: connections },
    'GET /people': { status: 200, body: people },
  },
}

// T2202: the consistency sweep's settingsOk state variants.
export const settingsOkError: Scenario = {
  ...settingsOk.ok,
  'GET /projects/{project_id}/members': {
    status: 500,
    body: { detail: 'down for the sweep', title: 'internal' },
  },
}
