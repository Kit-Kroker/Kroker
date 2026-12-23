import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/control-plane/schema'
import SpaceList from './SpaceList.vue'

// T2003 RED: the spaces column (v14 §6.2; FR-BRN-002; FR-X-018;
// P:1625-1640). One button per space — name, the lock, the doc count when
// known, the storage line — pressed marks the selected.

type BrainSpace = components['schemas']['BrainSpace']

const space = (over: Partial<BrainSpace> & { id: string; name: string }): BrainSpace =>
  ({
    project: { id: 'prj_billing', name: 'Billing' },
    protected: false,
    cap_mb: 200,
    role_permissions: {
      researcher: { read: true, write: true },
      builder: { read: true, write: true },
      reviewer: { read: true, write: false },
      auditor: { read: true, write: false },
      coordinator: { read: true, write: true },
    },
    etag: '"spc"',
    ...over,
  }) as BrainSpace

const SPACES = [
  space({ id: 'spc_specs', name: 'Specs', cap_mb: 200 }),
  space({ id: 'spc_lab_rules', name: 'Lab rules', protected: true, cap_mb: null }),
  space({ id: 'spc_howtos', name: 'How-tos', cap_mb: null }),
]

const mountList = (
  selectedId: string | null = 'spc_specs',
  docCounts: Record<string, number> = { spc_specs: 4 },
) => mount(SpaceList, { props: { spaces: SPACES, selectedId, docCounts } })

describe('SpaceList', () => {
  it('the heading and one button per space with its name', () => {
    const w = mountList()
    expect(w.get('[data-testid="brain-spaces"]').exists()).toBe(true)
    expect(w.text()).toContain('Spaces')
    const buttons = w.findAll('[data-testid^="brain-space-"]')
    expect(buttons.map((b) => b.attributes('data-testid'))).toEqual([
      'brain-space-spc_specs',
      'brain-space-spc_lab_rules',
      'brain-space-spc_howtos',
    ])
    expect(buttons[0].text()).toContain('Specs')
  })

  it('the lock reads on a protected space only; the doc count only when known', () => {
    const w = mountList()
    const buttons = w.findAll('[data-testid^="brain-space-"]')
    expect(buttons[1].text()).toContain('🔒')
    expect(buttons[0].text()).not.toContain('🔒')
    expect(buttons[0].get('[data-testid="space-docs"]').text()).toBe('4 docs')
    expect(buttons[1].find('[data-testid="space-docs"]').exists()).toBe(false)
  })

  it('the storage line follows the cap', () => {
    const w = mountList()
    const buttons = w.findAll('[data-testid^="brain-space-"]')
    expect(buttons[0].get('[data-testid="space-storage"]').text()).toBe(
      'use not measured · cap 200 MB',
    )
    expect(buttons[1].get('[data-testid="space-storage"]').text()).toBe('use not measured · no cap')
  })

  it('aria-pressed marks the selected and a click emits its id', async () => {
    const w = mountList()
    const buttons = w.findAll('[data-testid^="brain-space-"]')
    expect(buttons[0].attributes('aria-pressed')).toBe('true')
    expect(buttons[1].attributes('aria-pressed')).toBe('false')
    await buttons[1].trigger('click')
    expect(w.emitted('select')).toEqual([['spc_lab_rules']])
  })
})
