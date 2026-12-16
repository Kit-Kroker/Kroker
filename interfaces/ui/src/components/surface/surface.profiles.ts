import { defineProfiles } from '../../profile'
import Surface from './Surface.vue'

export default defineProfiles({
  component: 'surface',
  group: 'Primitives',
  target: Surface,
  profiles: [
    {
      name: 'card',
      summary: 'Flat card: shell ground, line, radius-10.',
      props: { elevation: 'flat' },
      slots: { default: 'architect · waiting at gate' },
    },
    {
      name: 'panel',
      summary: 'Raised panel: shell ground, line, radius-14.',
      props: { elevation: 'panel' },
      slots: { default: 'Validation score 0.84 · hidden 0.79' },
    },
    {
      name: 'overlay',
      summary: 'Popover or menu: 12px radius and the overlay shadow.',
      props: { elevation: 'overlay', padding: 'sm', as: 'ul' },
      slots: { default: 'Show all schemas' },
    },
  ],
})
