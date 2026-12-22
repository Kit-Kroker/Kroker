import { defineProfiles } from '../../profile'
import GraphCanvas from './GraphCanvas.vue'
import type { CanvasEdge, CanvasNode, CanvasPort, CanvasStatus } from './types'

const port = (
  name: string,
  side: 'in' | 'out',
  kind: 'signal' | 'data' = 'data',
  optional = false,
): CanvasPort => ({ name, side, kind, label: name, optional })

const node = (
  key: string,
  x: number,
  ports: CanvasPort[],
  extra: Partial<CanvasNode> = {},
): CanvasNode => ({ key, title: key, ports, issueCount: 0, position: { x, y: 0 }, ...extra })

const edge = (
  from: string,
  fromPort: string,
  to: string,
  toPort: string,
  extra: Partial<CanvasEdge> = {},
): CanvasEdge => ({
  key: `${from}.${fromPort}>${to}.${toPort}`,
  from: { node: from, port: fromPort },
  to: { node: to, port: toPort },
  backward: false,
  issueCount: 0,
  ...extra,
})

const pipeline = (status?: Record<string, CanvasStatus>): CanvasNode[] => [
  node('intake', 0, [port('ok', 'out', 'signal')], { subtitle: 'intake', status: status?.intake }),
  node(
    'architect',
    260,
    [port('requirements', 'in'), port('guidance', 'in', 'data', true), port('spec', 'out')],
    { subtitle: 'architect', status: status?.architect },
  ),
  node(
    'architecture',
    520,
    [
      port('artifact', 'in'),
      port('approve', 'out'),
      port('revise', 'out'),
      port('reject', 'out', 'signal'),
    ],
    // the pipeline's gate: a human approves it, and it rounds as gates do
    { subtitle: 'gate.architecture', status: status?.architecture, gate: true },
  ),
  node('planner', 780, [port('spec', 'in'), port('plan', 'out')], {
    subtitle: 'plan',
    status: status?.planner,
  }),
]

const wires = (used?: number): CanvasEdge[] => [
  edge('intake', 'ok', 'architect', 'requirements'),
  edge('architect', 'spec', 'architecture', 'artifact'),
  edge('architecture', 'approve', 'planner', 'spec'),
  edge('architecture', 'revise', 'architect', 'guidance', {
    backward: true,
    counter: used === undefined ? undefined : { used, max: 3 },
  }),
]

// v14 §5.1 (T1802): a run in flight on the canvas, in the shape the run page's
// adapter draws - one unnamed signal in, named data ports out, edges keyed
// '<from>><to>' with how the run stands on them.
const signalIn: CanvasPort = { name: 'in', side: 'in', kind: 'signal', label: '', optional: false }
const dataOut = (name: string): CanvasPort => ({
  name,
  side: 'out',
  kind: 'data',
  label: name,
  optional: false,
})
const runNode = (
  key: string,
  x: number,
  out: string | null,
  extra: Partial<CanvasNode> = {},
): CanvasNode =>
  node(key, x, out ? [signalIn, dataOut(out)] : [signalIn], { position: { x, y: 120 }, ...extra })
const runWire = (
  from: string,
  fromPort: string,
  to: string,
  state: 'idle' | 'active' | 'done',
  taken: boolean,
): CanvasEdge => ({
  key: `${from}>${to}`,
  from: { node: from, port: fromPort },
  to: { node: to, port: 'in' },
  backward: false,
  issueCount: 0,
  run: { state },
  tooltip: {
    title: 'stage',
    from: `${from}.${fromPort}`,
    to,
    state: taken ? 'taken' : 'not taken',
  },
})

export default defineProfiles({
  component: 'graph_canvas',
  group: 'Graph',
  target: GraphCanvas,
  profiles: [
    {
      name: 'edit-empty',
      summary: 'An empty draft: no nodes, no edges.',
      props: { nodes: [], edges: [], editable: true },
    },
    {
      name: 'edit-pre-code',
      summary: 'A loaded draft in edit mode, loop edge curved.',
      props: { nodes: pipeline(), edges: wires(), editable: true },
    },
    {
      name: 'edit-with-issues',
      summary: 'Validation issues decorate a node and an edge.',
      props: {
        nodes: pipeline().map((n) => (n.key === 'planner' ? { ...n, issueCount: 2 } : n)),
        edges: wires().map((e, i) => (i === 0 ? { ...e, issueCount: 1 } : e)),
        editable: true,
      },
    },
    {
      name: 'edit-duplicate-ids',
      summary: 'Two nodes share a domain id; the adapter gave them distinct keys.',
      props: {
        nodes: [
          node('intake', 0, [port('ok', 'out', 'signal')], { issueCount: 1 }),
          node('intake~2', 260, [port('ok', 'out', 'signal')], { title: 'intake', issueCount: 1 }),
        ],
        edges: [],
        editable: true,
      },
    },
    {
      name: 'run-mid-flight',
      summary: 'Run mode: status rings and metrics, nothing editable.',
      props: {
        nodes: pipeline({
          intake: 'done',
          architect: 'running',
          architecture: 'idle',
          planner: 'idle',
        }).map((n) =>
          n.key === 'architect'
            ? { ...n, metrics: { cost: '$1.87', elapsed: '6m 02s', round: 'r1' } }
            : n,
        ),
        edges: wires(0),
      },
    },
    {
      name: 'run-looped',
      summary: 'A revise loop taken twice: the counter reads 2/3 on a curved edge.',
      props: {
        nodes: pipeline({
          intake: 'done',
          architect: 'running',
          architecture: 'done',
          planner: 'idle',
        }),
        edges: wires(2),
      },
    },
    {
      name: 'run-live',
      summary:
        'A run in flight, v14: node states, an animated active edge, the revise note, the edge tooltip, the legend and the controls.',
      props: {
        nodes: [
          runNode('intake', 0, 'brief', { subtitle: 'intake · kroker', status: 'done' }),
          runNode('plan', 262, 'plan', { subtitle: 'plan · kroker', status: 'done' }),
          runNode('code', 524, 'diff', { subtitle: 'code · harness', status: 'running' }),
          runNode('review', 786, 'verdict', { subtitle: 'review · kroker', status: 'idle' }),
          runNode('merge', 1048, null, { subtitle: 'merge · gate', status: 'idle', gate: true }),
        ],
        edges: [
          runWire('intake', 'brief', 'plan', 'done', true),
          runWire('plan', 'plan', 'code', 'active', true),
          runWire('code', 'diff', 'review', 'idle', false),
          runWire('review', 'verdict', 'merge', 'idle', false),
          {
            key: 'review>code:revise',
            from: { node: 'review', port: 'verdict' },
            to: { node: 'code', port: 'in' },
            backward: true,
            issueCount: 0,
            run: { state: 'idle', dashed: true },
            note: 'revise · max 2 · then escalated',
            tooltip: { title: 'revise', from: 'review.verdict', to: 'code', state: 'not taken' },
          },
        ],
        grid: true,
        controls: true,
      },
      slots: { legend: '✓ done   ● running   ◉ waiting   ✕ failed   ○ not reached' },
    },
    {
      name: 'run-gate-pending',
      summary: 'A gate node held for a human decision.',
      props: {
        nodes: pipeline({
          intake: 'done',
          architect: 'done',
          architecture: 'blocked',
          planner: 'idle',
        }),
        edges: wires(1),
      },
    },
    {
      name: 'run-skipped-leg',
      summary: 'A graph that routes around the architecture leg: those nodes render skipped.',
      props: {
        nodes: pipeline({
          intake: 'done',
          architect: 'skipped',
          architecture: 'skipped',
          planner: 'running',
        }),
        edges: wires(0),
      },
    },
    {
      name: 'run-interrupted',
      summary: 'A closed execution cancels the node it held mid-flight.',
      props: {
        nodes: pipeline({
          intake: 'done',
          architect: 'done',
          architecture: 'cancelled',
          planner: 'idle',
        }),
        edges: wires(1),
      },
    },
    // 018 T022 (data-model §4.1): one profile per sink outcome, lit and
    // unlit, with the v5 edge decorations riding the failed leg.
    {
      name: 'sink-completed',
      summary: 'A completed run lights the completed sink; the dot grid is on.',
      props: {
        nodes: [
          ...pipeline({ intake: 'done', architect: 'done', architecture: 'done', planner: 'done' }),
          node('outcome', 1040, [], {
            kind: 'sink',
            sink: { outcome: 'completed', lit: true, sub: 'deploy · pr merged' },
          }),
        ],
        edges: [...wires(0), edge('planner', 'plan', 'outcome', 'in')],
        grid: true,
      },
    },
    {
      name: 'sink-rejected',
      summary: 'A rejected run lights the rejected sink.',
      props: {
        nodes: [
          ...pipeline({
            intake: 'done',
            architect: 'done',
            architecture: 'blocked',
            planner: 'idle',
          }),
          node('outcome', 1040, [], {
            kind: 'sink',
            sink: { outcome: 'rejected', lit: true, sub: 'gate rejected: scope' },
          }),
        ],
        edges: [...wires(1), edge('planner', 'plan', 'outcome', 'in')],
      },
    },
    {
      name: 'sink-failed',
      summary: 'A halted run lights the failed sink; payloads shown, revise loop noted.',
      props: {
        nodes: [
          ...pipeline({
            intake: 'done',
            architect: 'failed',
            architecture: 'idle',
            planner: 'idle',
          }),
          node('outcome', 1040, [], {
            kind: 'sink',
            sink: { outcome: 'failed', lit: true, sub: 'failed:quarantined-tasks' },
          }),
        ],
        edges: [
          ...wires(2).map((e, i) =>
            i === 3 ? { ...e, note: 'next revise escalates the run' } : e,
          ),
          edge('planner', 'plan', 'outcome', 'in', { payload: 'plan.json' }),
        ],
        showPayloads: true,
      },
    },
    {
      name: 'sink-escalated',
      summary: 'An escalated run leaves its sink unlit.',
      props: {
        nodes: [
          ...pipeline({
            intake: 'done',
            architect: 'done',
            architecture: 'blocked',
            planner: 'idle',
          }),
          node('outcome', 1040, [], {
            kind: 'sink',
            sink: { outcome: 'escalated', lit: false, sub: 'escalated to owner' },
          }),
        ],
        edges: [...wires(2), edge('planner', 'plan', 'outcome', 'in')],
      },
    },
  ],
})
