import type { Body, Scenario } from './index'

// T2101: the Factory frame's state (v14 §7, §7.1, §7.2; FR-FAC-001..008,
// FR-FAC-010). Three definitions — Standard with usage, Research first, Code
// only — the Standard draft ('draft' scenario) or its 404 with the last
// change ('live'), the versions and the people for the saved-by name.

type PipelineList = Body<'/pipelines'>
type Draft = Body<'/pipelines/{pipeline_id}/draft'>
type Versions = Body<'/pipelines/{pipeline_id}/versions'>
type People = Body<'/people'>

import type { components } from '../../../dashboard/frontend/src/api/generated/control-plane/schema'
type Pipeline = components['schemas']['Pipeline']

const definition = (over: Partial<Pipeline> & { id: string; name: string }): Pipeline =>
  ({
    scope: 'instance',
    live: { version: 'ver_2', moved_at: '2026-01-14T10:00:00Z' },
    stages: [
      { stage: 'understand', steps: [{ key: 'intake', who: 'coordinator', fixed: true }] },
      { stage: 'build', steps: [{ key: 'code', who: 'builder', fixed: true }] },
    ],
    last_change: {
      version: 'ver_2',
      saved_at: '2026-01-14T09:15:00Z',
      measurement_state: 'finished',
    },
    ...over,
  }) as Pipeline

const pipelines: PipelineList = {
  items: [
    definition({
      id: 'def_standard',
      name: 'default',
      usage: { runs: 61, completed_percent: 80 },
    }),
    definition({ id: 'def_research', name: 'default-research', last_change: null }),
    definition({ id: 'def_code_only', name: 'seeded', last_change: null }),
  ],
  next_cursor: null,
}

const draft: Draft = {
  etag: '"d-1"',
  base_version: 'ver_2',
  change_count: 2,
  changes: {
    added_steps: [{ key: 'review_pack', stage: 'build', who: 'reviewer' }],
    steps_made_live: [],
    removed_steps: [],
    gate_policy_changes: [{ step: 'code', policy: 'never_asks' }],
  },
  definition: definition({ id: 'def_standard', name: 'default' }),
}

const versions: Versions = {
  items: [
    {
      id: 'ver_2',
      content_sha: 'sha256:1fd0e23442812955b507972ef32561cdd71a33063e1e6535497293a5b98d5f67',
      created_at: '2026-01-14T09:15:00Z',
      saved_by: 'usr_ann_01',
      pipeline: definition({ id: 'def_standard', name: 'default' }),
      live: true,
    },
  ],
  next_cursor: null,
}

const people: People = {
  items: [
    {
      id: 'usr_ann_01',
      email: 'ann@kroker.io',
      display_name: 'Ann',
      title: 'Engineering manager',
      projects: [],
    },
  ],
  next_cursor: null,
}

/** T2101 factory-frame states: with the Standard draft, and without. */
export const factoryFrame: Record<'draft' | 'live', Scenario> = {
  draft: {
    'GET /pipelines': { status: 200, body: pipelines },
    'GET /pipelines/{pipeline_id}/draft': { status: 200, body: draft },
    'GET /pipelines/{pipeline_id}/versions': { status: 200, body: versions },
    'GET /people': { status: 200, body: people },
  },
  live: {
    'GET /pipelines': { status: 200, body: pipelines },
    'GET /pipelines/{pipeline_id}/draft': {
      status: 404,
      body: { detail: 'no draft', title: 'not_found' },
    },
    'GET /pipelines/{pipeline_id}/versions': { status: 200, body: versions },
    'GET /people': { status: 200, body: people },
  },
}
