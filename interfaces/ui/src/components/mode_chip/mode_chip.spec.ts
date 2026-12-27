import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import { modeLabel } from '../../index'
import ModeChip from './ModeChip.vue'

describe('ModeChip', () => {
  it('modeLabel names the mode: Chain, Swarm, and an unknown one as it came', () => {
    // clause: MODE_CHIP-1
    expect(modeLabel('chain')).toBe('Chain')
    expect(modeLabel('swarm')).toBe('Swarm')
    expect(modeLabel('hybrid_graph')).toBe('hybrid_graph')
  })

  it('renders Chain for chain mode', () => {
    // clause: MODE_CHIP-1
    const w = mount(ModeChip, { props: { mode: 'chain' } })
    expect(w.classes()).toContain('cmp-mode-chip-chain')
    expect(w.text()).toBe('Chain')
  })

  it('renders Swarm for swarm mode', () => {
    // clause: MODE_CHIP-2
    const w = mount(ModeChip, { props: { mode: 'swarm' } })
    expect(w.classes()).toContain('cmp-mode-chip-swarm')
    expect(w.text()).toBe('Swarm')
  })

  it('degrades safely on an unknown mode', () => {
    // clause: MODE_CHIP-3
    const w = mount(ModeChip, { props: { mode: 'hybrid_graph' } })
    expect(w.classes()).toContain('cmp-mode-chip-unknown')
    expect(w.text()).toBe('hybrid_graph')
  })
})
