import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import DesignInspector from './DesignInspector.vue'

// T1806 RED: the node inspector (v14 §5.3; FR-FAC-020; FR-X-018; P:519-600).
// The document holds no node settings, so the inspector names the node, says
// so in one sentence, lists the ports with their edge counts, the catalog
// rows when the id maps to a step, and the delete.

const NODE = { id: 'code_3', type: 'gate' }

const PORTS = [
  { key: 'in:in', direction: 'in', name: 'in', payload: 'user', edges: 2 },
  { key: 'out:out', direction: 'out', name: 'out', payload: 'user', edges: 0 },
  { key: 'out:approve', direction: 'out', name: 'approve', payload: 'ship', edges: 1 },
]

const mountInspector = (props: Record<string, unknown> = {}) =>
  mount(DesignInspector, {
    props: { node: NODE, ports: PORTS, info: null, ...props },
  })

describe('DesignInspector', () => {
  it('the header names the kind — with the stage when the catalog knows it — and the node', () => {
    const plain = mountInspector()
    expect(plain.get('[data-testid="node-inspector"]').exists()).toBe(true)
    expect(plain.get('[data-testid="inspector-kind"]').text()).toBe('gate')
    expect(plain.get('[data-testid="inspector-title"]').text()).toBe('code_3')
    const known = mountInspector({ info: { stage: 'build', who: 'builder' } })
    const kind = known.get('[data-testid="inspector-kind"]').text()
    expect(kind).toContain('gate')
    expect(kind).toContain('build')
    known.unmount()
    plain.unmount()
  })

  it('the body says the document holds no settings and lists the ports with flags', () => {
    const w = mountInspector()
    expect(w.get('[data-testid="inspector-no-config"]').text()).toBe(
      'No settings here: the graph document holds only the node’s type and ports.',
    )
    expect(w.text()).toContain('Ports')
    const rows = w.findAll('[data-testid="inspector-port"]')
    expect(rows.map((r) => r.attributes('data-key'))).toEqual(['in:in', 'out:out', 'out:approve'])
    expect(rows[0].text()).toContain('in')
    expect(rows[0].text()).toContain('user')
    expect(rows[2].text()).toContain('approve')
    expect(rows[2].text()).toContain('ship')
    const flag = (key: string) =>
      w
        .get(
          `[data-testid="inspector-port"][data-key="${key}"] [data-testid="inspector-port-flag"]`,
        )
        .text()
    expect(flag('in:in')).toBe('2 edges')
    expect(flag('out:out')).toBe('unrouted')
    expect(flag('out:approve')).toBe('→ 1')
    w.unmount()

    const single = mountInspector({
      ports: [{ key: 'in:in', direction: 'in', name: 'in', payload: 'user', edges: 1 }],
    })
    expect(
      single
        .get('[data-testid="inspector-port"][data-key="in:in"] [data-testid="inspector-port-flag"]')
        .text(),
    ).toBe('1 edge')
    const unfed = mountInspector({
      ports: [{ key: 'in:in', direction: 'in', name: 'in', payload: 'user', edges: 0 }],
    })
    expect(
      unfed
        .get('[data-testid="inspector-port"][data-key="in:in"] [data-testid="inspector-port-flag"]')
        .text(),
    ).toBe('unfed')
    unfed.unmount()
    single.unmount()
  })

  it('a portless node has no Ports block at all (FR-X-018)', () => {
    const w = mountInspector({ ports: [] })
    expect(w.get('[data-testid="inspector-no-config"]').exists()).toBe(true)
    expect(w.text()).not.toContain('Ports')
    expect(w.findAll('[data-testid="inspector-port"]')).toHaveLength(0)
  })

  it('the details rows appear only when the catalog knows the id', () => {
    const known = mountInspector({ info: { stage: 'build', who: 'builder' } })
    const rows = known.findAll('[data-testid="inspector-detail"]')
    expect(rows.map((r) => r.attributes('data-key'))).toEqual(['stage', 'who'])
    expect(rows[0].text()).toContain('canonical_stage')
    expect(rows[0].text()).toContain('build')
    expect(rows[1].text()).toContain('who')
    expect(rows[1].text()).toContain('builder')
    known.unmount()

    const plain = mountInspector()
    expect(plain.findAll('[data-testid="inspector-detail"]')).toHaveLength(0)
    plain.unmount()
  })

  it('the delete button emits remove', async () => {
    const w = mountInspector()
    expect(w.get('[data-testid="inspector-delete"]').text()).toBe('Delete node')
    await w.get('[data-testid="inspector-delete"]').trigger('click')
    expect(w.emitted('remove')).toHaveLength(1)
  })
})
