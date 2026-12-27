import { defineProfiles } from '../../profile'
import PrincipalAvatar from './PrincipalAvatar.vue'

export default defineProfiles({
  component: 'principal_avatar',
  group: 'Primitives',
  target: PrincipalAvatar,
  profiles: [
    {
      name: 'person',
      summary: 'Human member with round initials avatar.',
      props: { kind: 'person', name: 'Ann Martin' },
    },
    {
      name: 'kroker',
      summary: 'System principal with solid square mark.',
      props: { kind: 'kroker', name: 'Kroker' },
    },
    {
      name: 'agent-project',
      summary: 'Agent session acting on behalf of a project.',
      props: {
        kind: 'agent',
        name: 'builder-2',
        id: 'ses_bld_02',
        onBehalfOf: 'Billing',
      },
    },
    {
      name: 'agent-person',
      summary: 'External agent session acting on behalf of a person.',
      props: {
        kind: 'agent',
        name: 'Claude Code',
        id: 'ses_ext_07',
        onBehalfOf: 'Ann Martin',
      },
    },
    {
      name: 'compact',
      summary: 'Small mark-only avatar for dense tables.',
      props: { kind: 'person', name: 'Maxim', size: 'sm', showLabel: false },
    },
    {
      name: 'unknown',
      summary: 'Future principal kind degrades to a neutral raw chip.',
      props: { kind: 'service_account', name: 'CI runner' },
    },
  ],
})
