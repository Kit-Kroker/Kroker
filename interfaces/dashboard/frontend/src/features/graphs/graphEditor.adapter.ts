// v14 §5.3 (T1805): the graph document onto the design system canvas's
// display primitives. A pure mapping: no store, no client.

import type {
  CanvasEdge,
  CanvasNode,
  CanvasPort,
  Point,
} from '@kroker/ui/components/graph_canvas/types'
import type { components } from '../../api/generated/control-plane/schema'
import type { GraphDocument } from './graphEdits'

type WireNode = GraphDocument['nodes'][number]

/** One canvas key per wire edge, in the wire's order; a repeated pair is numbered. */
export function edgeKeys(doc: GraphDocument): string[] {
  const seen = new Map<string, number>()
  return doc.edges.map((e) => {
    const pair = `${e.from}>${e.to}`
    const n = (seen.get(pair) ?? 0) + 1
    seen.set(pair, n)
    return n === 1 ? pair : `${pair}:${n}`
  })
}

/** The edges that close a cycle: those a walk from the first node finds pointing back. */
function backEdges(doc: GraphDocument): Set<number> {
  const back = new Set<number>()
  const state = new Map<string, 'open' | 'done'>()
  const walk = (id: string): void => {
    state.set(id, 'open')
    doc.edges.forEach((edge, i) => {
      if (edge.from !== id) return
      const seen = state.get(edge.to)
      if (seen === 'open') back.add(i)
      else if (!seen) walk(edge.to)
    })
    state.set(id, 'done')
  }
  for (const node of doc.nodes) if (!state.has(node.id)) walk(node.id)
  return back
}

const portsOn = (node: WireNode, direction: 'in' | 'out') =>
  (node.ports ?? []).filter((p) => p.direction === direction)

const toPort = (p: NonNullable<WireNode['ports']>[number]): CanvasPort => ({
  name: p.name,
  side: p.direction === 'in' ? 'in' : 'out',
  kind: 'data',
  label: p.name,
  optional: false,
})

export function toDesignCanvas(
  doc: GraphDocument,
  positions: Readonly<Record<string, Point>>,
): { nodes: CanvasNode[]; edges: CanvasEdge[] } {
  const byId = new Map(doc.nodes.map((n) => [n.id, n]))
  const nodes: CanvasNode[] = doc.nodes.map((n) => ({
    key: n.id,
    title: n.id,
    subtitle: n.type,
    gate: n.type === 'gate',
    ports: (n.ports ?? []).map(toPort),
    issueCount: 0,
    ...(positions[n.id] ? { position: positions[n.id] } : {}),
  }))

  const keys = edgeKeys(doc)
  const back = backEdges(doc)
  const edges: CanvasEdge[] = []
  doc.edges.forEach((e, i) => {
    const source = byId.get(e.from)
    const target = byId.get(e.to)
    if (!source || !target) return
    // The wire's edge names no ports: join the first pair that carries the same payload.
    const outs = portsOn(source, 'out')
    const ins = portsOn(target, 'in')
    const out = outs.find((o) => ins.some((p) => p.payload === o.payload))
    const into = out ? ins.find((p) => p.payload === out.payload) : undefined
    edges.push({
      key: keys[i],
      from: { node: e.from, port: (out ?? outs[0])?.name ?? 'out' },
      to: { node: e.to, port: (into ?? ins[0])?.name ?? 'in' },
      backward: back.has(i),
      issueCount: out ? 0 : 1,
      ...(typeof e.max_traversals === 'number' ? { note: `max ${e.max_traversals}` } : {}),
    })
  })
  return { nodes, edges }
}

export interface InspectorPort {
  key: string
  direction: 'in' | 'out'
  name: string
  payload: string
  /** How many edges the canvas draws on this port. */
  edges: number
}

/** A node's ports with the edges the canvas joins to them, so both agree. */
export function inspectorPorts(doc: GraphDocument, nodeId: string): InspectorPort[] {
  const node = doc.nodes.find((n) => n.id === nodeId)
  if (!node) return []
  const { edges } = toDesignCanvas(doc, {})
  return (node.ports ?? []).flatMap(({ direction, name, payload }) => {
    if (!direction) return []
    const end = direction === 'in' ? 'to' : 'from'
    const joined = edges.filter((e) => e[end].node === nodeId && e[end].port === name)
    return [{ key: `${direction}:${name}`, direction, name, payload, edges: joined.length }]
  })
}

export interface GraphCounts {
  nodes: number
  edges: number
  gates: number
  loops: number
}

export function graphCounts(doc: GraphDocument): GraphCounts {
  return {
    nodes: doc.nodes.length,
    edges: doc.edges.length,
    gates: doc.nodes.filter((n) => n.type === 'gate').length,
    loops: doc.edges.filter((e) => typeof e.max_traversals === 'number').length,
  }
}

export interface CatalogInfo {
  stage: string
  who: string
}

/** The catalog step a node id stands for: the key itself, or `<key>_<n>` as
 * the editor names what it adds. A node names no step, so nothing else is
 * guessed. */
export function catalogInfo(
  catalog: components['schemas']['GraphCatalog'] | null,
  nodeId: string,
): CatalogInfo | null {
  const base = nodeId.replace(/_\d+$/, '')
  for (const group of catalog?.stages ?? []) {
    const step = group.steps.find((s) => s.key === nodeId || s.key === base)
    if (step) return { stage: group.stage, who: step.who }
  }
  return null
}
