import { describe, expect, it } from 'vitest'
import type { components } from '../../api/generated/control-plane/schema'
import { catalogInfo, graphCounts, inspectorPorts, toDesignCanvas } from './graphEditor.adapter'

// T1805/T1806: the design adapters (v14 §5.3; FR-FAC-020). Pure:
// toDesignCanvas(doc, positions) maps the wire document onto the design
// system's CanvasNode/CanvasEdge; T1806 adds the inspector's reads beside it
// — inspectorPorts, graphCounts and catalogInfo.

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

// --- T1806: the inspector's reads (v14 §5.3; FR-FAC-020) ------------------

// a port that never routes and one that does, on the same node
const BRANCH: GraphDocument = {
  sha: 'sha256:branch',
  nodes: [
    { id: 'a', type: 'trigger', ports: [{ direction: 'out', name: 'out', payload: 'user' }] },
    {
      id: 'b',
      type: 'gate',
      ports: [
        { direction: 'in', name: 'in', payload: 'user' },
        { direction: 'out', name: 'out', payload: 'user' },
        { direction: 'out', name: 'data', payload: 'data' },
      ],
    },
    { id: 'c', type: 'terminal', ports: [{ direction: 'in', name: 'in', payload: 'data' }] },
  ],
  edges: [
    { from: 'a', to: 'b' },
    { from: 'b', to: 'c' },
  ],
} as GraphDocument

const CATALOG = {
  stages: [
    { stage: 'understand', steps: [{ key: 'intake', who: 'coordinator', shipped: true }] },
    { stage: 'build', steps: [{ key: 'code', who: 'builder', shipped: true }] },
  ],
} as components['schemas']['GraphCatalog']

describe('inspectorPorts', () => {
  it('lists the wire ports in order, keyed by direction:name', () => {
    expect(inspectorPorts(CYCLE, 'n3').map((p) => p.key)).toEqual([
      'in:in',
      'out:approve',
      'out:revise',
    ])
    expect(inspectorPorts(CYCLE, 'n3')).toEqual([
      { key: 'in:in', direction: 'in', name: 'in', payload: 'ship', edges: 1 },
      { key: 'out:approve', direction: 'out', name: 'approve', payload: 'ship', edges: 1 },
      { key: 'out:revise', direction: 'out', name: 'revise', payload: 'user', edges: 1 },
    ])
  })

  it('counts the edges the canvas draws onto each port', () => {
    // n1>n2 and n3>n2 both land on n2.in; n2>n3 leaves by n2.out
    expect(inspectorPorts(CYCLE, 'n2')).toEqual([
      { key: 'in:in', direction: 'in', name: 'in', payload: 'user', edges: 2 },
      { key: 'out:out', direction: 'out', name: 'out', payload: 'ship', edges: 1 },
    ])
    // the canvas joins b>c by the data out, so the user out never routes
    expect(inspectorPorts(BRANCH, 'b')).toEqual([
      { key: 'in:in', direction: 'in', name: 'in', payload: 'user', edges: 1 },
      { key: 'out:out', direction: 'out', name: 'out', payload: 'user', edges: 0 },
      { key: 'out:data', direction: 'out', name: 'data', payload: 'data', edges: 1 },
    ])
  })

  it('skips a port without a direction and answers [] for an unknown node', () => {
    const odd: GraphDocument = {
      sha: 'sha256:odd',
      nodes: [
        {
          id: 's',
          type: 'gate',
          ports: [
            { name: 'side', payload: 'user' },
            { direction: 'out', name: 'out', payload: 'user' },
          ],
        },
      ],
      edges: [],
    } as GraphDocument
    expect(inspectorPorts(odd, 's').map((p) => p.key)).toEqual(['out:out'])
    expect(inspectorPorts(CYCLE, 'ghost')).toEqual([])
  })
})

describe('graphCounts', () => {
  it('counts nodes, edges, gates and bounded loops', () => {
    expect(graphCounts(CYCLE)).toEqual({ nodes: 4, edges: 4, gates: 2, loops: 1 })
    expect(graphCounts(BRANCH)).toEqual({ nodes: 3, edges: 2, gates: 1, loops: 0 })
  })

  it('an empty document counts nothing', () => {
    expect(graphCounts({ sha: 'sha256:empty', nodes: [], edges: [] } as GraphDocument)).toEqual({
      nodes: 0,
      edges: 0,
      gates: 0,
      loops: 0,
    })
  })
})

describe('catalogInfo', () => {
  it('names the step an id stands for, exactly or as the editor made it', () => {
    expect(catalogInfo(CATALOG, 'code')).toEqual({ stage: 'build', who: 'builder' })
    expect(catalogInfo(CATALOG, 'code_3')).toEqual({ stage: 'build', who: 'builder' })
    expect(catalogInfo(CATALOG, 'intake')).toEqual({ stage: 'understand', who: 'coordinator' })
  })

  it('guesses nothing beyond that', () => {
    expect(catalogInfo(CATALOG, 'mystery')).toBeNull()
    expect(catalogInfo(CATALOG, 'code_x')).toBeNull()
    expect(catalogInfo(CATALOG, '42')).toBeNull()
    expect(catalogInfo(null, 'code')).toBeNull()
  })
})
