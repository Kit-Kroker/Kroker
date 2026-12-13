import { defineProfiles } from '../../profile'
import ModeChip from './ModeChip.vue'

export default defineProfiles({
  component: 'mode_chip',
  group: 'Status',
  target: ModeChip,
  profiles: [
    {
      name: 'chain',
      summary: 'Chain run mode (pipeline graph) in neutral styling.',
      props: { mode: 'chain' },
    },
    {
      name: 'swarm',
      summary: 'Swarm run mode (goal and criteria) in running tint.',
      props: { mode: 'swarm' },
    },
    {
      name: 'unknown',
      summary: 'Future run mode renders raw value safely.',
      props: { mode: 'hybrid_graph' },
    },
  ],
})
