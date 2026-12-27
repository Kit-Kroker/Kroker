import type { Body, Scenario } from './index'

// T2105: the builder overlay's state (v14 §10; FR-BLD-001..005, FR-FAC-033).
// The agents list with Dev on GLM, the Reviewer's config for the Duplicate
// seed, the harness catalog and two Billing model sources.

type Agents = Body<'/agents'>
type Config = Body<'/agents/{agent_id}/config'>
type Harnesses = Body<'/harnesses'>
type Models = Body<'/models'>

const agents: Agents = {
  items: [
    {
      id: 'def_reviewer',
      name: 'Reviewer',
      scope: 'instance',
      template: 'reviewer',
      runtime: 'builtin',
      saved_by: 'usr_ann_01',
      saved_at: '2026-01-12T10:00:00Z',
      live: { version: 'av_2', moved_at: '2026-01-14T10:00:00Z' },
      draft: null,
    },
    {
      id: 'def_dev',
      name: 'Dev',
      scope: 'instance',
      template: 'dev',
      runtime: 'harness',
      saved_by: 'usr_max_01',
      saved_at: '2026-01-13T10:00:00Z',
      live: { version: 'av_1', moved_at: '2026-01-13T10:00:00Z' },
      draft: null,
    },
  ],
  next_cursor: null,
}

const config: Config = {
  agent: 'def_reviewer',
  fields: [
    { name: 'job', value: 'Review changes for security problems', source: 'project' },
    {
      name: 'prompt',
      value: `${'word '.repeat(132).trim()}`,
      source: 'agent',
      reset: 'Back to the role file',
    },
  ],
  rules: [],
  what_will_run: [],
}

const harnesses: Harnesses = {
  items: [
    {
      id: 'hrn_claude',
      name: 'Claude Code',
      detail: { version: '2.1.0', pinned: true, rule_layers: ['native'] },
      limits_access: true,
      asks_a_person: false,
      session_visible: true,
      counts_cost: true,
      status: 'installed',
      used_by: [],
      benchmark: { adapter: true, verified_case: true },
    },
    {
      id: 'hrn_opencode',
      name: 'OpenCode',
      detail: { version: '0.6.0', pinned: false, rule_layers: ['native'] },
      limits_access: false,
      asks_a_person: false,
      session_visible: false,
      counts_cost: true,
      status: 'installed',
      used_by: [],
      benchmark: { adapter: true, verified_case: true },
    },
    {
      id: 'hrn_codex',
      name: 'Codex CLI',
      detail: { version: '1.0.0', pinned: false, rule_layers: [] },
      limits_access: true,
      asks_a_person: true,
      session_visible: true,
      counts_cost: true,
      status: 'registry',
      used_by: [],
      benchmark: { adapter: false, verified_case: false },
    },
  ],
  next_cursor: null,
}

const models: Models = {
  items: [
    {
      id: 'src_zai',
      kind: 'coding_plan',
      models: ['glm-5.3', 'glm-5.2'],
      projects: [{ id: 'prj_billing_01', name: 'Billing' }],
      spend_30d: { amount: 3, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-10T10:00:00Z',
    },
    {
      id: 'src_anthropic',
      kind: 'api_key',
      models: ['claude-sonnet-4-6', 'claude-opus-5'],
      projects: [{ id: 'prj_billing_01', name: 'Billing' }],
      spend_30d: { amount: 12, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-10T10:00:00Z',
    },
  ],
  page: { next_cursor: null },
}

/** T2105 agent-builder state: the Duplicate seed, dev's model, the catalog. */
export const agentBuilder: Record<'ok', Scenario> = {
  ok: {
    'GET /agents': { status: 200, body: agents },
    'GET /agents/{agent_id}/config': { status: 200, body: config },
    'GET /harnesses': { status: 200, body: harnesses },
    'GET /models': { status: 200, body: models },
  },
}
