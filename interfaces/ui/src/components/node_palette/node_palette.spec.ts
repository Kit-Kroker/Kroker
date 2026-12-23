import { describe, it, expect } from 'vitest'
import { mount } from '@vue/test-utils'
import NodePalette from './NodePalette.vue'

// T1805 RED: the palette rebuild (v14 §5.3; FR-FAC-020). Props: groups and
// planned as {key, right} lists, disabled; emits pick(key). The palette owns
// the head, the search, the planned section and the drag payload; the view
// maps the catalog onto groups and refuses planned picks.

interface Item {
  key: string
  right: string
}

const groups: { title: string; items: Item[] }[] = [
  {
    title: 'understand',
    items: [
      { key: 'intake', right: 'coordinator' },
      { key: 'clarify', right: 'coordinator' },
    ],
  },
  { title: 'build', items: [{ key: 'code', right: 'builder' }] },
]
const planned: Item[] = [
  { key: 'verify', right: 'reviewer' },
  { key: 'retro', right: 'reviewer' },
]

const mountPalette = (overrides: Record<string, unknown> = {}) =>
  mount(NodePalette, { props: { groups, planned, ...overrides } })

const keysOf = (w: ReturnType<typeof mountPalette>) =>
  w.findAll('[data-testid="palette-item"]').map((i) => i.attributes('data-key'))

const setData = () => {
  const data: Record<string, string> = {}
  return {
    data,
    dataTransfer: {
      setData: (kind: string, value: string) => {
        data[kind] = value
      },
    },
  }
}

describe('NodePalette', () => {
  it('renders the head, the groups in order with their items, and no legend', () => {
    // clause: NODE_PALETTE-1
    const w = mountPalette()
    expect(w.text()).toContain('Add a node')
    expect(w.text()).toContain('drag or click')
    const titles = w.findAll('[data-testid="palette-title"]').map((t) => t.text())
    expect(titles).toEqual(['understand', 'build'])
    expect(keysOf(w)).toEqual(['intake', 'clarify', 'code'])
    expect(w.get('[data-key="intake"]').text()).toContain('coordinator')
    // the catalog has no kind: no agent/gate/deterministic legend
    expect(w.text()).not.toContain('deterministic')
    expect(w.text()).not.toContain('agent')
  })

  it('says no node type matches when there is nothing at all', () => {
    // clause: NODE_PALETTE-1
    const w = mountPalette({ groups: [], planned: [] })
    expect(w.get('[data-testid="palette-empty"]').text()).toBe('No node type matches.')
  })

  it('emits pick with the key and carries the key as the drag payload', async () => {
    // clause: NODE_PALETTE-2
    const w = mountPalette()
    await w.get('[data-key="code"]').trigger('click')
    expect(w.emitted('pick')).toEqual([['code']])
    const { data, dataTransfer } = setData()
    await w.get('[data-key="code"]').trigger('dragstart', { dataTransfer })
    expect(data['application/x-kroker-node-type']).toBe('code')
  })

  it('while disabled neither a click nor a drag does anything', async () => {
    // clause: NODE_PALETTE-2
    const w = mountPalette({ disabled: true })
    expect(w.findAll('[data-testid="palette-item"]')).toHaveLength(3) // disabled is not an empty shell
    await w.get('[data-key="code"]').trigger('click')
    expect(w.emitted('pick')).toBeUndefined()
    const { data, dataTransfer } = setData()
    await w.get('[data-key="code"]').trigger('dragstart', { dataTransfer })
    expect(data).toEqual({})
  })

  it('the search filters by key, right and group title, case-insensitively', async () => {
    // clause: NODE_PALETTE-3
    const w = mountPalette()
    const search = w.get('[data-testid="palette-search"]')
    expect(search.attributes('aria-label')).toBe('Filter node types')
    expect(search.attributes('placeholder')).toBe('Filter by name, role or stage')

    await search.setValue('code')
    expect(keysOf(w)).toEqual(['code'])
    // the group the match leaves behind disappears with its title
    expect(w.text()).not.toContain('understand')

    await search.setValue('BUILDER') // matches code by its right
    expect(keysOf(w)).toEqual(['code'])

    await search.setValue('understand') // matches a group title
    expect(keysOf(w)).toEqual(['intake', 'clarify'])

    await search.setValue('Clarify')
    expect(keysOf(w)).toEqual(['clarify'])
  })

  it('a query that matches nothing anywhere shows the empty sentence', async () => {
    // clause: NODE_PALETTE-3
    const w = mountPalette()
    await w.get('[data-testid="palette-search"]').setValue('zzz')
    expect(w.get('[data-testid="palette-empty"]').text()).toBe('No node type matches.')
    expect(w.findAll('[data-testid="palette-item"]')).toHaveLength(0)
  })

  it('the planned section is collapsed by default and opens on its toggle', async () => {
    // clause: NODE_PALETTE-4
    const w = mountPalette()
    const toggle = w.get('[data-testid="palette-planned-toggle"]')
    expect(toggle.text()).toContain('Planned · not shipped')
    expect(toggle.attributes('aria-expanded')).toBe('false')
    expect(w.find('[data-key="verify"]').exists()).toBe(false)
    await toggle.trigger('click')
    expect(toggle.attributes('aria-expanded')).toBe('true')
    expect(keysOf(w)).toEqual(['intake', 'clarify', 'code', 'verify', 'retro'])
    // a planned item picks and drags like any other; the view refuses it
    await w.get('[data-key="verify"]').trigger('click')
    expect(w.emitted('pick')).toEqual([['verify']])
    const { data, dataTransfer } = setData()
    await w.get('[data-key="retro"]').trigger('dragstart', { dataTransfer })
    expect(data['application/x-kroker-node-type']).toBe('retro')
  })

  it('a query that matches something planned opens the section without the toggle', async () => {
    // clause: NODE_PALETTE-4
    const w = mountPalette()
    await w.get('[data-testid="palette-search"]').setValue('verify')
    expect(w.get('[data-testid="palette-planned-toggle"]').attributes('aria-expanded')).toBe('true')
    expect(keysOf(w)).toEqual(['verify'])
    // a query matching nothing planned leaves it closed
    await w.get('[data-testid="palette-search"]').setValue('code')
    expect(w.get('[data-testid="palette-planned-toggle"]').attributes('aria-expanded')).toBe(
      'false',
    )
  })
})
