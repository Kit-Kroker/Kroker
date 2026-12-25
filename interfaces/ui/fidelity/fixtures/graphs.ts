import type { Body, Scenario } from './index'

// T1901: the graphs screen's states (v14 §5.4; FR-FAC-021, FR-FAC-010,
// FR-X-018). One listing pipeline ('standard') whose three versions drive
// the definition history — the newest is live, one version carries usage,
// one carries none — under three shipped cards, two config checks and one
// section with a not-measured row.

type Shipped = Body<'/graphs/shipped'>
type PipelineList = Body<'/pipelines'>
type Versions = Body<'/pipelines/{pipeline_id}/versions'>

const SHA_LIVE = '9f21c4d8b7a64e2f8d05a1c3e7b94f6a2d8c0e1b4a7f3d6e9c2b5a8f1d4e7c0b'
const SHA_MID = '3e7b94f6a2d8c0e1b4a7f3d6e9c2b5a8f1d4e7c0b9f21c4d8b7a64e2f8d05a1c3'
const SHA_OLD = '7b2d5e8f1a4c7b0e3d6f9a2c5e8b1d4f7a0c3e6b9d2f5a8c1e4b7d0f3a6c9e2b'

const shipped: Shipped = {
  graphs: [
    { name: 'standard', sha: SHA_LIVE, nodes: 12, gates: 2, edges: 14 },
    { name: 'research-first', sha: SHA_MID, nodes: 9, gates: 3, edges: 10 },
    { name: 'code-only', sha: SHA_OLD, nodes: 5, gates: 0, edges: 5 },
  ],
  checks: [
    { name: 'reachability', passed: true },
    { name: 'role models', passed: false },
  ],
  sections: [
    {
      title: 'Coverage',
      note: 'The shipped set’s own coverage.',
      rows: [
        { k: 'steps_covered', v: 24 },
        { k: 'steps_simulated', v: null },
      ],
    },
  ],
}

const listing: PipelineList = {
  items: [
    {
      id: 'def_standard',
      name: 'standard',
      scope: 'instance',
      live: { version: 'ver_9a2', moved_at: '2026-01-12T10:00:00Z' },
      stages: [
        {
          stage: 'understand',
          steps: [
            { key: 'intake', who: 'coordinator', fixed: true },
            { key: 'clarify', who: 'coordinator' },
          ],
        },
        {
          stage: 'design',
          steps: [{ key: 'architecture', who: 'builder', fixed: true }],
        },
        {
          stage: 'build',
          steps: [
            { key: 'plan', who: 'builder', fixed: true },
            { key: 'code', who: 'builder' },
            { key: 'review', who: 'reviewer' },
          ],
        },
        {
          stage: 'ship',
          steps: [{ key: 'deploy', who: 'coordinator', fixed: true }],
        },
      ],
      usage: { runs: 128, completed_percent: 92.5 },
    },
  ],
  next_cursor: null,
}

const versions = (pipeline: PipelineList['items'][number]): Versions => ({
  items: [
    {
      id: 'ver_9a2',
      content_sha: SHA_LIVE,
      created_at: '2026-01-12T10:00:00Z',
      saved_by: 'Dana',
      pipeline,
      live: true,
      usage: { runs: 128, completed_percent: 92.5 },
    },
    {
      id: 'ver_4c1',
      content_sha: SHA_MID,
      created_at: '2026-01-08T09:30:00Z',
      saved_by: 'Tess',
      pipeline,
      live: false,
    },
    {
      id: 'ver_7f3',
      content_sha: SHA_OLD,
      created_at: '2026-01-02T08:00:00Z',
      saved_by: 'Dana',
      pipeline,
      live: false,
      usage: { runs: 12, completed_percent: 66.7 },
    },
  ],
  next_cursor: null,
})

/** T1901 graphs states: the screen, and the modal over it. */
export const graphs: Record<'ok', Scenario> = {
  ok: {
    'GET /graphs/shipped': { status: 200, body: shipped },
    'GET /pipelines': { status: 200, body: listing },
    'GET /pipelines/{pipeline_id}/versions': { status: 200, body: versions(listing.items[0]) },
  },
}

// T2202: the consistency sweep's graphs state variants.
export const graphsError: Scenario = {
  ...graphs.ok,
  'GET /graphs/shipped': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
