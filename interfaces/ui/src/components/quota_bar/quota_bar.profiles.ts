import { defineProfiles } from '../../profile'
import QuotaBar from './QuotaBar.vue'

export default defineProfiles({
  component: 'quota_bar',
  group: 'Data',
  target: QuotaBar,
  profiles: [
    {
      name: 'normal',
      summary: 'Usage below the 80% threshold.',
      props: { label: 'Open claims', used: 1, limit: 3 },
    },
    {
      name: 'warning-80',
      summary: 'Brain space storage at 80% threshold.',
      props: { label: 'Hypotheses space', used: 400, limit: 500, unit: 'MB' },
    },
    {
      name: 'swarm-85',
      summary: 'Swarm bound tile at 85% warning threshold.',
      props: { label: 'Swarm claims', used: 26, limit: 30, warnAt: 0.85 },
    },
    {
      name: 'exceeded',
      summary: 'Quota reached or exceeded.',
      props: { label: 'Validation runs today', used: 7, limit: 6 },
    },
    {
      name: 'zero-limit',
      summary: 'Zero limit with zero usage renders safely.',
      props: { label: 'Hidden set runs', used: 0, limit: 0 },
    },
  ],
})
