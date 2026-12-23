import type { paths } from '../../../dashboard/frontend/src/api/generated/control-plane/schema'
import type { Body, Scenario } from './index'

// T1805: the design screen's states (v14 §5.3; FR-FAC-020). One document —
// a trigger, two gates and a terminal with a bounded back edge — under a
// catalog of four shipped stages and the contract's eight planned steps,
// valid or failing two checks.

type Catalog = Body<'/graphs/catalog'>
type DesignDoc = Body<'/graphs/{sha}'>
type Validation = paths['/graphs/validate'] extends {
  post: { responses: { 200: { content: { 'application/json': infer B } } } }
}
  ? B
  : never

export const DESIGN_SHA = 'sha256:d51af19e7c0b4a2e9f63b8d15c07e4a2b91f6c8d3e7a504b9c2d1e0f8a7b6c5d'

const catalog: Catalog = {
  stages: [
    {
      stage: 'understand',
      steps: [
        { key: 'intake', who: 'coordinator', shipped: true },
        { key: 'clarify', who: 'coordinator', shipped: true },
      ],
    },
    {
      stage: 'design',
      steps: [
        { key: 'architecture', who: 'builder', shipped: true },
        { key: 'plan', who: 'builder', shipped: true },
      ],
    },
    {
      stage: 'build',
      steps: [
        { key: 'code', who: 'builder', shipped: true },
        { key: 'review', who: 'builder', shipped: true },
      ],
    },
    {
      stage: 'ship',
      steps: [
        { key: 'merge', who: 'reviewer', shipped: true },
        { key: 'deploy', who: 'coordinator', shipped: true },
      ],
    },
    {
      stage: 'planned',
      title: 'Planned · not shipped',
      steps: [
        { key: 'verify', who: 'builder', shipped: false },
        { key: 'review.static', who: 'reviewer', shipped: false },
        { key: 'stack.up', who: 'builder', shipped: false },
        { key: 'smoke.browser', who: 'builder', shipped: false },
        { key: 'intake.issue', who: 'coordinator', shipped: false },
        { key: 'publish.tasks', who: 'coordinator', shipped: false },
        { key: 'outcome.watch', who: 'coordinator', shipped: false },
        { key: 'retro', who: 'coordinator', shipped: false },
      ],
    },
  ],
}

const doc: DesignDoc = {
  sha: DESIGN_SHA,
  nodes: [
    { id: 'n1', type: 'trigger', ports: [{ direction: 'out', name: 'out', payload: 'user' }] },
    {
      id: 'n2',
      type: 'gate',
      ports: [
        { direction: 'in', name: 'in', payload: 'user' },
        { direction: 'out', name: 'out', payload: 'ship' },
      ],
    },
    {
      id: 'n3',
      type: 'gate',
      ports: [
        { direction: 'in', name: 'in', payload: 'ship' },
        { direction: 'out', name: 'approve', payload: 'ship' },
        { direction: 'out', name: 'revise', payload: 'user' },
      ],
    },
    { id: 'n4', type: 'terminal', ports: [{ direction: 'in', name: 'in', payload: 'ship' }] },
  ],
  edges: [
    { from: 'n1', to: 'n2' },
    { from: 'n2', to: 'n3' },
    { from: 'n3', to: 'n4' },
    { from: 'n3', to: 'n2', max_traversals: 3 },
  ],
  saved_by: 'Dana',
  saved_at: '2026-01-15T09:00:00Z',
}

const CHECK_NAMES = [
  'reachability',
  'port compatibility',
  'required in-ports',
  'bounded cycles',
  'references resolve',
  'gate shape',
  'path to a terminal outcome',
  'role models',
] as const

const valid: Validation = {
  valid: true,
  checks: CHECK_NAMES.map((name) => ({ name, passed: true })),
}

const errors: Validation = {
  valid: false,
  checks: CHECK_NAMES.map((name) =>
    name === 'port compatibility'
      ? {
          name,
          passed: false,
          reason:
            'The out-port of the trigger names the user payload alone, but the gate’s in-port has been changed to expect the session payload as well, so the drop would be refused outright.',
        }
      : name === 'path to a terminal outcome'
        ? {
            name,
            passed: false,
            reason:
              'However the walk branches from this gate, every route ends at a node whose only out-port feeds back into the cycle, so no terminal outcome is ever reached by any path.',
          }
        : { name, passed: true },
  ),
}

/** T1805 design states: the same document, valid or failing two checks. */
export const design: Record<'ok' | 'errors', Scenario> = {
  ok: {
    'GET /graphs/catalog': { status: 200, body: catalog },
    'GET /graphs/{sha}': { status: 200, body: doc },
    'POST /graphs/validate': { status: 200, body: valid },
  },
  errors: {
    'GET /graphs/catalog': { status: 200, body: catalog },
    'GET /graphs/{sha}': { status: 200, body: doc },
    'POST /graphs/validate': { status: 200, body: errors },
  },
}
