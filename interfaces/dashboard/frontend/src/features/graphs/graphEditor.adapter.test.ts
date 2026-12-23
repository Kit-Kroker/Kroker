import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { toDesignCanvas } from './graphEditor.adapter'

// T1805 RED: the design canvas adapter (v14 §5.3; FR-FAC-020). Pure:
// toDesignCanvas(doc, positions) maps the wire document onto the design
// system's CanvasNode/CanvasEdge — keyed nodes with their wire ports, edge
// ports by payload match, backward edges, and the max_traversals note.

type GraphDocument = components['schemas']['GraphDocument']

const CYCLE: GraphDocument = {
  sha: 'sha256:d51a',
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
} as GraphDocument

const TWO: GraphDocument = {
  sha: 'sha256:two',
  nodes: [
    { id: 'a', type: 'trigger', ports: [{ direction: 'out', name: 'out', payload: 'user' }] },
    { id: 'b', type: 'terminal', ports: [{ direction: 'in', name: 'in', payload: 'data' }] },
  ],
  edges: [{ from: 'a', to: 'b' }],
} as GraphDocument

describe('graphEditor.adapter', () => {
  it('nodes carry key, title, subtitle, the gate mark and no issue', () => {
    const { nodes } = toDesignCanvas(CYCLE, {})
    const byKey = new Map(nodes.map((n) => [n.key, n]))
    expect(byKey.get('n1')).toMatchObject({
      key: 'n1',
      title: 'n1',
      subtitle: 'trigger',
      gate: false,
      issueCount: 0,
    })
    expect(byKey.get('n2')?.gate).toBe(true)
    expect(byKey.get('n3')?.gate).toBe(true)
    expect(byKey.get('n4')?.gate).toBe(false)
  })

  it('the ports come from the wire: sides per direction, the name for a label', () => {
    const { nodes } = toDesignCanvas(CYCLE, {})
    const n3 = nodes.find((n) => n.key === 'n3')!
    expect(n3.ports.filter((p) => p.side === 'in').map((p) => p.name)).toEqual(['in'])
    expect(n3.ports.filter((p) => p.side === 'out').map((p) => p.name)).toEqual([
      'approve',
      'revise',
    ])
    expect(n3.ports.every((p) => p.label === p.name)).toBe(true)
    expect(n3.ports.every((p) => p.optional === false)).toBe(true)
  })

  it('a position lands on its node when known and stays absent when not', () => {
    const placed = toDesignCanvas(CYCLE, { n1: { x: 40, y: 20 } })
    expect(placed.nodes.find((n) => n.key === 'n1')?.position).toEqual({ x: 40, y: 20 })
    expect(placed.nodes.find((n) => n.key === 'n2')?.position).toBeUndefined()
  })

  it('an edge joins the first (out, in) pair with identical payloads', () => {
    const { edges } = toDesignCanvas(CYCLE, {})
    const byKey = new Map(edges.map((e) => [e.key, e]))
    expect(byKey.get('n1>n2')).toMatchObject({
      from: { node: 'n1', port: 'out' },
      to: { node: 'n2', port: 'in' },
      backward: false,
      issueCount: 0,
    })
    expect(byKey.get('n2>n3')).toMatchObject({
      from: { node: 'n2', port: 'out' },
      to: { node: 'n3', port: 'in' },
    })
    // the revise out-port is the only one of n3's that matches n2's in
    expect(byKey.get('n3>n2')).toMatchObject({
      from: { node: 'n3', port: 'revise' },
      to: { node: 'n2', port: 'in' },
    })
  })

  it('an edge with no payload match falls back to the first ports and counts an issue', () => {
    const { edges } = toDesignCanvas(TWO, {})
    expect(edges).toHaveLength(1)
    expect(edges[0]).toMatchObject({
      from: { node: 'a', port: 'out' },
      to: { node: 'b', port: 'in' },
      issueCount: 1,
    })
  })

  it('backward is true exactly when the edge closes a cycle', () => {
    const { edges } = toDesignCanvas(CYCLE, {})
    const byKey = new Map(edges.map((e) => [e.key, e]))
    expect(byKey.get('n3>n2')?.backward).toBe(true)
    for (const key of ['n1>n2', 'n2>n3', 'n3>n4']) {
      expect(byKey.get(key)?.backward).toBe(false)
    }
    // a self edge is a cycle of its own
    const loop = { ...TWO, edges: [{ from: 'a', to: 'a' }] } as GraphDocument
    expect(toDesignCanvas(loop, {}).edges[0].backward).toBe(true)
  })

  it('the note names the max only when the wire carries one', () => {
    const { edges } = toDesignCanvas(CYCLE, {})
    const byKey = new Map(edges.map((e) => [e.key, e]))
    expect(byKey.get('n3>n2')?.note).toBe('max 3')
    expect(byKey.get('n1>n2')?.note).toBeUndefined()
  })

  it('edge keys stay unique even when the wire repeats a pair', () => {
    const dupe = {
      ...TWO,
      edges: [
        { from: 'a', to: 'b' },
        { from: 'a', to: 'b' },
      ],
    } as GraphDocument
    expect(toDesignCanvas(dupe, {}).edges.map((e) => e.key)).toEqual(['a>b', 'a>b:2'])
  })

  it('an edge naming a node the document does not have is skipped', () => {
    const ghost = {
      ...TWO,
      edges: [
        { from: 'a', to: 'ghost' },
        { from: 'a', to: 'b' },
      ],
    } as GraphDocument
    expect(toDesignCanvas(ghost, {}).edges.map((e) => e.key)).toEqual(['a>b'])
  })
})
