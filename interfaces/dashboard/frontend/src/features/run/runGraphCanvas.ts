// v14 §5.1 (T1802): the run graph wire onto the design system canvas's
// display primitives (FR-RUN-001). A pure mapping: no store, no client. It
// invents nothing the wire does not carry - a traversal count, a port's
// direction, an outcome's caption is either derived or left out.
import type {
  CanvasEdge,
  CanvasNode,
  CanvasPort,
  CanvasSink,
  CanvasStatus,
} from '@kroker/ui/components/graph_canvas/types'
import type { components } from '../../api/generated/control-plane/schema'

export type RunGraph = components['schemas']['RunGraph']
type WireNode = RunGraph['nodes'][number]

export interface RunCanvasModel {
  nodes: CanvasNode[]
  edges: CanvasEdge[]
}

/** The wire's DotState onto the canvas's run-state set (GRAPH_CANVAS-4). */
const STATUS: Readonly<Record<WireNode['status'], CanvasStatus>> = {
  pending: 'idle',
  active: 'running',
  blocked: 'blocked',
  done: 'done',
  failed: 'failed',
  skipped: 'skipped',
}

// The wire names a node's ports without a direction and its edges name no
// port. So every node takes one unnamed signal in, each wire name is a data
// port out, and a node with no name gets one unnamed signal out.
const IN: CanvasPort = { name: 'in', side: 'in', kind: 'signal', label: '', optional: false }
const OUT: CanvasPort = { name: 'out', side: 'out', kind: 'signal', label: '', optional: false }
const dataOut = (name: string): CanvasPort => ({
  name,
  side: 'out',
  kind: 'data',
  label: name,
  optional: false,
})

const OUTCOMES: readonly CanvasSink['outcome'][] = ['completed', 'rejected', 'failed', 'escalated']

/** What the four outcome pills say under their name. */
export const SINK_SUBS: Readonly<Record<CanvasSink['outcome'], string>> = {
  completed: "the last node's port fired",
  rejected: 'a reject verdict',
  failed: 'a node failed and the run halted',
  escalated: 'revise past its max',
}

const sinkKey = (outcome: CanvasSink['outcome']): string => `sink:${outcome}`

/** The revise label: with the shipped document's number when it has one (GRAPH_CANVAS-12). */
export function reviseNote(max: number | undefined): string {
  return typeof max === 'number'
    ? `revise · max ${max} · then escalated`
    : 'revise · then escalated'
}

export function toRunCanvas(graph: RunGraph, limits: Record<string, number>): RunCanvasModel {
  const byId = new Map(graph.nodes.map((n) => [n.id, n]))
  const nodes: CanvasNode[] = graph.nodes.map((n) => ({
    key: n.id,
    title: n.id,
    subtitle: n.type !== n.id ? `${n.type} · ${n.kind}` : n.kind,
    ports: n.ports.length > 0 ? [IN, ...n.ports.map(dataOut)] : [IN, OUT],
    status: STATUS[n.status],
    issueCount: 0,
    gate: n.kind === 'gate',
  }))
  if (nodes.length === 0) return { nodes, edges: [] }

  const closed = graph.execution_closed
  nodes.push(
    ...OUTCOMES.map((outcome) => ({
      key: sinkKey(outcome),
      title: outcome,
      ports: [IN],
      issueCount: 0,
      kind: 'sink' as const,
      sink: {
        outcome,
        lit: closed && graph.close_status === outcome,
        sub: SINK_SUBS[outcome],
      },
    })),
  )

  const outPortOf = (id: string): string => byId.get(id)?.ports[0] ?? 'out'
  const namedPort = (id: string): string | null => byId.get(id)?.ports[0] ?? null

  const edges: CanvasEdge[] = []
  for (const e of graph.edges) {
    // An edge naming a node the graph does not have is not drawn (GRAPH_CANVAS-8).
    if (!byId.has(e.from) || !byId.has(e.to)) continue
    const revise = e.kind === 'revise'
    const target = byId.get(e.to)!
    const state = revise
      ? e.traversed
        ? 'waiting'
        : 'idle'
      : e.traversed
        ? target.status === 'active' || target.status === 'blocked'
          ? 'active'
          : 'done'
        : 'idle'
    const port = namedPort(e.from)
    edges.push({
      key: `${e.from}>${e.to}${revise ? ':revise' : ''}`,
      from: { node: e.from, port: outPortOf(e.from) },
      to: { node: e.to, port: 'in' },
      backward: revise,
      issueCount: 0,
      run: { state, dashed: revise },
      ...(revise ? { note: reviseNote(limits[`${e.from}>${e.to}`]) } : {}),
      tooltip: {
        title: revise ? 'revise' : 'stage',
        from: port ? `${e.from}.${port}` : e.from,
        to: e.to,
        state: e.traversed ? 'taken' : 'not taken',
      },
    })
  }

  // The run ends in one of four outcomes, and it sinks into the nodes the
  // wire names; each of them shows its four ways out.
  const SINK_WIRES: Readonly<Record<CanvasSink['outcome'], CanvasEdge['run']>> = {
    completed: { state: 'idle' },
    rejected: { state: 'failed', dashed: true },
    failed: { state: 'failed', dashed: true },
    escalated: { state: 'waiting', dashed: true },
  }
  for (const id of graph.outcome_sinks) {
    if (!byId.has(id)) continue
    for (const outcome of OUTCOMES) {
      edges.push({
        key: `${id}>${sinkKey(outcome)}`,
        from: { node: id, port: outPortOf(id) },
        to: { node: sinkKey(outcome), port: 'in' },
        backward: false,
        issueCount: 0,
        run: SINK_WIRES[outcome],
      })
    }
  }
  return { nodes, edges }
}
