import { defineProfiles } from '../../profile'
import PageHeader from './PageHeader.vue'

export default defineProfiles({
  component: 'page_header',
  group: 'Shell',
  target: PageHeader,
  profiles: [
    {
      name: 'title-only',
      summary: 'The plain title row.',
      props: { title: 'Inbox' },
    },
    {
      name: 'with-subtitle',
      summary: 'Title with its explanatory subtitle.',
      props: { title: 'Inbox', subtitle: 'Decisions that wait for a human.' },
    },
    {
      name: 'with-actions',
      summary: 'Title row with right-aligned actions.',
      props: { title: 'Inbox' },
      slots: { actions: 'header actions' },
    },
  ],
})
