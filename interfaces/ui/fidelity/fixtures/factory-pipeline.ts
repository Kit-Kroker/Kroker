import type { Body, Scenario } from './index'
import type { components } from '../../../dashboard/frontend/src/api/generated/control-plane/schema'

// T2102: the pipeline tab's columns and panel state (v14 §7.3-7.5;
// FR-FAC-011..015, FR-CON-012). The Standard definition with its phases and
// steps — one shadow, one check finding — the project routing, two model
// sources bound to Billing, and the deciders and members for the badges.

type Pipeline = components['schemas']['Pipeline']
type PipelineList = Body<'/pipelines'>
type Draft = Body<'/pipelines/{pipeline_id}/draft'>
type Routing = Body<'/models/routing'>
type Sources = Body<'/models'>
type Deciders = Body<'/projects/{project_id}/deciders'>
type Members = Body<'/projects/{project_id}/members'>

const stage = (
  s: 'understand' | 'design' | 'build' | 'ship',
  steps: Pipeline['stages'][number]['steps'],
) => ({
  stage: s,
  steps,
})

const definition: Pipeline = {
  id: 'def_standard',
  name: 'default',
  scope: 'instance',
  live: { version: 'ver_2', moved_at: '2026-01-14T10:00:00Z' },
  last_change: null,
  stages: [
    stage('understand', [
      { key: 'intake', who: 'coordinator', fixed: true },
      { key: 'research', who: 'researcher' },
    ]),
    stage('design', [
      { key: 'context', who: 'researcher' },
      {
        key: 'clarify',
        who: 'researcher',
        gate: { policy: 'asks_if_unsure', deciding_role: 'person' },
      },
      { key: 'architecture', who: 'researcher' },
    ]),
    stage('build', [
      { key: 'plan', who: 'builder', gate: { policy: 'always_asks', deciding_role: 'person' } },
      { key: 'plan-check', who: 'builder' },
      { key: 'lint_shim', who: 'reviewer', shadow: true },
      { key: 'code', who: 'builder' },
    ]),
    stage('ship', [
      { key: 'merge', who: 'builder', gate: { policy: 'never_asks', deciding_role: 'person' } },
      { key: 'deploy', who: 'builder', gate: { policy: 'always_asks', deciding_role: 'person' } },
    ]),
  ],
}

const pipelines: PipelineList = {
  items: [definition, { ...definition, id: 'def_other', name: 'second_one' }],
  next_cursor: null,
}

const draft: Draft = {
  etag: '"d-1"',
  base_version: 'ver_2',
  change_count: 0,
  changes: { added_steps: [], steps_made_live: [], removed_steps: [], gate_policy_changes: [] },
  definition,
}

const routing: Routing = {
  items: [
    { role: 'dev', model: 'claude-sonnet-4', source: 'src_anthropic', fallback: 'gpt-5' },
    { role: 'research', model: 'gpt-5-mini', source: 'src_openai' },
  ],
  check: {
    ok: false,
    findings: [
      {
        role: 'reviewer',
        detail: 'Checks never run on the dev model family',
        fix: { model: 'gpt-5', source: 'src_openai' },
      },
    ],
  },
  etag: '"r-1"',
}

const sources: Sources = {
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

const deciders: Deciders = {
  project_id: 'prj_billing_01',
  mappings: [
    { decision_kind: 'gate.architecture', role: 'tech_lead', held: true },
    { decision_kind: 'gate.plan', role: 'product_owner', held: true },
    { decision_kind: 'gate.merge', role: 'tech_lead', held: true },
    { decision_kind: 'gate.deploy', role: 'owner', held: true },
    { decision_kind: 'clarify', role: 'product_owner', held: true },
    { decision_kind: 'tool.escalation', role: 'tech_lead', held: true },
  ],
}

const members: Members = {
  items: [
    {
      id: 'mem_1',
      person: { id: 'usr_ann_01', kind: 'person', display_name: 'Ann' },
      role: 'tech_lead',
      etag: '"mem-1"',
    },
    {
      id: 'mem_2',
      person: { id: 'usr_mia_01', kind: 'person', display_name: 'Mia' },
      role: 'product_owner',
      etag: '"mem-2"',
    },
  ],
  next_cursor: null,
}

/** T2102 factory-pipeline state: columns, panel, routing and directory. */
export const factoryPipeline: Record<'ok', Scenario> = {
  ok: {
    'GET /pipelines': { status: 200, body: pipelines },
    'GET /pipelines/{pipeline_id}/draft': { status: 200, body: draft },
    'GET /models/routing': { status: 200, body: routing },
    'GET /models': { status: 200, body: sources },
    'GET /projects/{project_id}/deciders': { status: 200, body: deciders },
    'GET /projects/{project_id}/members': { status: 200, body: members },
  },
}

// T2202: the consistency sweep's factoryPipeline state variants.
export const factoryPipelineError: Scenario = {
  ...factoryPipeline.ok,
  'GET /pipelines': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
