import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import TrustZoneFrame from './TrustZoneFrame.vue'

describe('TrustZoneFrame', () => {
  it('renders agent zone with default label and slot content', () => {
    // clause: TRUST_ZONE_FRAME-1
    const w = mount(TrustZoneFrame, {
      props: { zone: 'agent' },
      slots: { default: 'Advisory evidence' },
    })
    expect(w.classes()).toContain('cmp-trust-zone-agent')
    expect(w.find('.label').text()).toBe('Agent zone · agents may write')
    expect(w.find('.body').text()).toBe('Advisory evidence')
  })

  it('renders system zone with default label', () => {
    // clause: TRUST_ZONE_FRAME-2
    const w = mount(TrustZoneFrame, {
      props: { zone: 'system' },
      slots: { default: 'Authoritative verdict' },
    })
    expect(w.classes()).toContain('cmp-trust-zone-system')
    expect(w.find('.label').text()).toBe('System zone · only Kroker writes')
    expect(w.find('.body').text()).toBe('Authoritative verdict')
  })

  it('renders verifiedBy only in system zone, never in agent zone', () => {
    // clause: TRUST_ZONE_FRAME-3
    const sys = mount(TrustZoneFrame, {
      props: { zone: 'system', verifiedBy: 'Kroker' },
    })
    expect(sys.find('.cmp-trust-zone-verified').text()).toBe('Verified by Kroker')

    const agent = mount(TrustZoneFrame, {
      props: { zone: 'agent', verifiedBy: 'Kroker' },
    })
    expect(agent.find('.cmp-trust-zone-verified').exists()).toBe(false)
  })
})
