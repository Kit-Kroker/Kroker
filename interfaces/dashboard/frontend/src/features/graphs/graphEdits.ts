// The design editor's edits on the wire's graph document (v14 §5.3;
// FR-FAC-020). Pure: every function answers a new document.

import type { components } from '../../api/generated/control-plane/schema'

export type GraphDocument = components['schemas']['GraphDocument']
type GraphNode = GraphDocument['nodes'][number]
type Port = NonNullable<GraphNode['ports']>[number]

export interface PortRef {
  node: string
  port: string
}

/** The revise bound a person can set. */
export const MAX_TRAVERSALS = 9

const portOf = (doc: GraphDocument, ref: PortRef, direction: 'in' | 'out'): Port | undefined =>
  doc.nodes
    .find((n) => n.id === ref.node)
    ?.ports?.find((p) => p.direction === direction && p.name === ref.port)

/** The wire's edges name no ports, so a pair of nodes holds one edge. */
const joined = (doc: GraphDocument, from: string, to: string): boolean =>
  doc.edges.some((e) => e.from === from && e.to === to)

export function canConnect(doc: GraphDocument, from: PortRef, to: PortRef): boolean {
  const out = portOf(doc, from, 'out')
  const into = portOf(doc, to, 'in')
  return !!out && !!into && out.payload === into.payload && !joined(doc, from.node, to.node)
}

/** Why a drop was refused, in the words the canvas shows. */
export function refusal(doc: GraphDocument, from: PortRef, to: PortRef): string {
  const out = portOf(doc, from, 'out')
  const into = portOf(doc, to, 'in')
  if (out && into && out.payload !== into.payload) {
    return `Port connection refused: payload "${out.payload}" does not match "${into.payload}".`
  }
  if (joined(doc, from.node, to.node)) {
    return 'Port connection refused: these nodes are already connected.'
  }
  return 'Port connection refused: a connection runs from an out-port to an in-port.'
}

export function connect(doc: GraphDocument, from: PortRef, to: PortRef): GraphDocument {
  return { ...doc, edges: [...doc.edges, { from: from.node, to: to.node }] }
}

/** The next free `<key>_<n>`, counting from the node count. */
export function nextId(doc: GraphDocument, key: string): string {
  const taken = new Set(doc.nodes.map((n) => n.id))
  let n = doc.nodes.length + 1
  while (taken.has(`${key}_${n}`)) n += 1
  return `${key}_${n}`
}

/**
 * Today's added node, kept as it was: the catalog names a step but no node
 * type or ports, so a step arrives as a gate with placeholder `user` ports.
 */
export function addNode(doc: GraphDocument, id: string): GraphDocument {
  const node: GraphNode = {
    id,
    type: 'gate',
    ports: [
      { direction: 'in', name: 'in', payload: 'user' },
      { direction: 'out', name: 'out', payload: 'user' },
    ],
  }
  return { ...doc, nodes: [...doc.nodes, node] }
}

export function removeNode(doc: GraphDocument, id: string): GraphDocument {
  return {
    ...doc,
    nodes: doc.nodes.filter((n) => n.id !== id),
    edges: doc.edges.filter((e) => e.from !== id && e.to !== id),
  }
}

export function removeEdge(doc: GraphDocument, index: number): GraphDocument {
  return { ...doc, edges: doc.edges.filter((_, i) => i !== index) }
}

/** Sets an edge's bound within 1..9; null removes it. Anything else changes nothing. */
export function setMax(doc: GraphDocument, index: number, max: number | null): GraphDocument {
  if (!doc.edges[index] || (max !== null && (max < 1 || max > MAX_TRAVERSALS))) return doc
  return {
    ...doc,
    edges: doc.edges.map((edge, i) => {
      if (i !== index) return edge
      const { from, to } = edge
      return max === null ? { from, to } : { from, to, max_traversals: max }
    }),
  }
}

/** The part of a document its content address covers, for a dirty check. */
export function contentOf(doc: GraphDocument): string {
  return JSON.stringify([
    doc.nodes.map((n) => [
      n.id,
      n.type,
      (n.ports ?? []).map((p) => [p.direction, p.name, p.payload]),
    ]),
    doc.edges.map((e) => [e.from, e.to, e.max_traversals ?? null]),
  ])
}
