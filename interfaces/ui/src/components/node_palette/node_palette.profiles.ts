import { defineProfiles } from '../../profile'
import NodePalette from './NodePalette.vue'

// T1805: the rebuilt palette's profiles are fixtures for the showcase and
// the pw spec: two shipped stages and the contract's eight planned steps
// (v14 §5.3).

const WHOS = ['coordinator', 'builder', 'reviewer'] as const

const STAGES = [
  {
    title: 'understand',
    items: [
      { key: 'intake', right: 'coordinator' },
      { key: 'clarify', right: 'coordinator' },
    ],
  },
  {
    title: 'build',
    items: [
      { key: 'code', right: 'builder' },
      { key: 'review', right: 'builder' },
    ],
  },
]

const PLANNED = [
  'verify',
  'review.static',
  'stack.up',
  'smoke.browser',
  'intake.issue',
  'publish.tasks',
  'outcome.watch',
  'retro',
].map((key, i) => ({ key, right: WHOS[i % 3] }))

export default defineProfiles({
  component: 'node_palette',
  group: 'Graph',
  target: NodePalette,
  profiles: [
    {
      name: 'seed',
      summary: 'The design palette: two stages, the search, and the planned section.',
      props: { groups: STAGES, planned: PLANNED },
    },
    {
      name: 'empty',
      summary: 'No catalog yet: the empty sentence.',
      props: { groups: [], planned: [] },
    },
  ],
})
