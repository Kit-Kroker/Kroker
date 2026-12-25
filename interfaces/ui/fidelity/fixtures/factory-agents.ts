import type { Body, Scenario } from './index'

// T2103: the agents tab's state (v14 §8.1-8.4; FR-X-018; AS-FAC-09/10/12).
// The Reviewer with its config over a draft change, the checks list, the
// harness catalog and the two Billing model sources.

type Agents = Body<'/agents'>
type Config = Body<'/agents/{agent_id}/config'>
type Draft = Body<'/agents/{agent_id}/draft'>
type Versions = Body<'/agents/{agent_id}/versions'>
type Harnesses = Body<'/harnesses'>
type Models = Body<'/models'>

const agents: Agents = {
  items: [
    {
      id: 'def_reviewer',
      name: 'reviewer',
      scope: 'instance',
      template: 'reviewer',
      runtime: 'builtin',
      saved_by: 'usr_ann_01',
      saved_at: '2026-01-12T10:00:00Z',
      live: { version: 'av_2', moved_at: '2026-01-14T10:00:00Z' },
      draft: { base_version: 'av_2', etag: '"ad-1"' },
    },
    {
      id: 'def_qa',
      name: 'qa',
      scope: 'instance',
      template: 'qa',
      runtime: 'builtin',
      saved_by: 'usr_ann_01',
      saved_at: '2026-01-12T10:00:00Z',
      live: { version: 'av_2', moved_at: '2026-01-14T10:00:00Z' },
      draft: null,
    },
    {
      id: 'def_dev',
      name: 'dev',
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
    { name: 'harness', value: 'kroker', source: 'project' },
    { name: 'source', value: 'src_anthropic', source: 'project' },
    { name: 'model', value: 'gpt-5', source: 'edited', reset: 'Back to the role file' },
    { name: 'budget', value: 2, source: 'role_file' },
    { name: 'files', value: 'read', source: 'company' },
    { name: 'thinking', value: 'high', source: 'project' },
    {
      name: 'prompt',
      value: `${'word '.repeat(132).trim()}`,
      source: 'agent',
      reset: 'Back to the role file',
    },
    { name: 'banks', value: 'project only', source: 'project' },
    { name: 'shell', value: 'allowlist', source: 'project' },
    { name: 'validation_retries', value: 2, source: 'company' },
    { name: 'eval_cases', value: 3, source: 'project' },
    { name: 'where', value: 'kroker', source: 'company' },
    { name: 'timeout', value: '30m', source: 'project' },
    { name: 'mode', value: 'live', source: 'project' },
  ],
  rules: [{ rule: 'escalate', verdicts: { opencode: 'deny', cursor: 'deny', kroker: 'allow' } }],
  what_will_run: ['same_family_as_dev', 'thin_prompt', 'no_budget'],
}

const draft: Draft = {
  base_version: 'av_2',
  scope: 'project',
  changes: [{ field: 'model', value: 'gpt-5' }],
  etag: '"ad-1"',
}

const versions: Versions = {
  items: [
    {
      id: 'av_2',
      saved_by: 'usr_ann_01',
      saved_at: '2026-01-14T10:00:00Z',
      changed: 'tightened the checklist',
      live: true,
    },
    { id: 'av_1', saved_by: 'usr_max_01', saved_at: '2026-01-10T09:00:00Z', live: false },
  ],
  next_cursor: null,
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
  ],
  next_cursor: null,
}

const models: Models = {
  items: [
    {
      id: 'src_anthropic',
      kind: 'api_key',
      models: ['claude-sonnet-4', 'claude-haiku-4'],
      projects: [{ id: 'prj_billing_01', name: 'Billing' }],
      spend_30d: { amount: 12.5, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-10T10:00:00Z',
    },
    {
      id: 'src_openai',
      kind: 'coding_plan',
      models: ['gpt-5', 'gpt-5-mini'],
      projects: [{ id: 'prj_billing_01', name: 'Billing' }],
      spend_30d: { amount: 4, currency: 'USD' },
      set_by: 'usr_ann_01',
      set_at: '2026-01-10T10:00:00Z',
    },
  ],
  page: { next_cursor: null },
}

/** T2103 factory-agents state: list, config over a draft, catalog. */
export const factoryAgents: Record<'ok', Scenario> = {
  ok: {
    'GET /agents': { status: 200, body: agents },
    'GET /agents/{agent_id}/config': { status: 200, body: config },
    'GET /agents/{agent_id}/draft': { status: 200, body: draft },
    'GET /agents/{agent_id}/versions': { status: 200, body: versions },
    'GET /harnesses': { status: 200, body: harnesses },
    'GET /models': { status: 200, body: models },
  },
}

// T2202: the consistency sweep's factoryAgents state variants.
export const factoryAgentsEmpty: Scenario = {
  ...factoryAgents.ok,
  'GET /agents': { status: 200, body: { items: [], next_cursor: null } },
}
export const factoryAgentsError: Scenario = {
  ...factoryAgents.ok,
  'GET /agents': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
