import { defineProfiles } from '../../profile'
import TrustZoneFrame from './TrustZoneFrame.vue'

export default defineProfiles({
  component: 'trust_zone_frame',
  group: 'Primitives',
  target: TrustZoneFrame,
  profiles: [
    {
      name: 'agent',
      summary: 'Dashed border for agent-writable advisory claims and drafts.',
      props: { zone: 'agent' },
      slots: { default: 'Agent says: done · evidence attached (advisory).' },
    },
    {
      name: 'system',
      summary: 'Solid border for system-owned verdicts and scores.',
      props: { zone: 'system' },
      slots: { default: 'Validation score 0.84 · hidden score 0.79.' },
    },
    {
      name: 'system-verified-kroker',
      summary: 'System zone with Kroker verification attribution.',
      props: { zone: 'system', verifiedBy: 'Kroker' },
      slots: { default: 'All 12 contract tests passed.' },
    },
    {
      name: 'system-verified-person',
      summary: 'System zone verified by a named person.',
      props: { zone: 'system', verifiedBy: 'Ann Martin' },
      slots: { default: 'Acceptance criterion 2 confirmed.' },
    },
  ],
})
