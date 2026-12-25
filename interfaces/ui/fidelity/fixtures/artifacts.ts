import type { paths as DataPaths } from '../../../dashboard/frontend/src/api/generated/data-plane/schema'
import type { Scenario } from './index'

// T1903: the artifacts screen's state (v14 §6.1; FR-RD-001, FR-RD-002;
// FR-X-018). One project's list across four kinds — the wire carries no
// author, no time and no per-row project, so those read 'not recorded' —
// and the detail of the first artifact with a body of some 300 bytes.

type DataBody<Path extends keyof DataPaths> = DataPaths[Path] extends {
  get: { responses: { 200: { content: { 'application/json': infer B } } } }
}
  ? B
  : never

type ArtifactList = DataBody<'/artifacts'>
type Artifact = DataBody<'/artifacts/{artifact_id}'>

const LIST: ArtifactList = {
  items: [
    {
      id: 'art_01h9k2m4',
      kind: 'Plan',
      run: 'run-7',
      status: 'auto-approved · SOFT 0.86',
      title: 'Implementation plan - billing exports',
    },
    {
      id: 'art_01h9k3p7',
      kind: 'Spec',
      run: 'run-7f3c',
      status: 'approved by Tess · 2026-12-09T09:40:00Z',
      title: 'Spec - swarm counters',
    },
    {
      id: 'art_01h9k4q8',
      kind: 'Codebase   map',
      run: 'run-7f3c',
      status: 'approved by Dana · 2026-12-09T11:02:00Z',
      title: 'Codebase map - the export surface',
    },
    {
      id: 'art_01h9k5t2',
      kind: 'Report',
      run: 'run-7',
      status: 'auto-approved · SOFT 0.91',
      title: 'Report - export rollout week 1',
    },
  ],
  page: { next_cursor: null },
}

const BODY =
  '# Implementation plan - billing exports\n\n## Wave 1\n\n- T1 Write the billing export job behind a flag\n' +
  '- T2 Render the export history table\n- T3 Wire the CSV writer to the billing queries\n\n' +
  '## Wave 2\n\n- T4 Open the export endpoint to the project scope\n- T5 Verify the output against the fixture set\n'

const DETAIL: Artifact = { ...LIST.items[0], body: BODY }

/** T1903 artifacts state: the list across kinds, the first one's detail. */
export const artifacts: Record<'ok', Scenario> = {
  ok: {
    'GET /artifacts': { status: 200, body: LIST },
    'GET /artifacts/{artifact_id}': { status: 200, body: DETAIL },
  },
}

// T2202: the consistency sweep's artifacts state variants.
export const artifactsEmpty: Scenario = {
  ...artifacts.ok,
  'GET /artifacts': { status: 200, body: { items: [], page: { next_cursor: null } } },
}
export const artifactsError: Scenario = {
  ...artifacts.ok,
  'GET /artifacts': { status: 500, body: { detail: 'down for the sweep', title: 'internal' } },
}
