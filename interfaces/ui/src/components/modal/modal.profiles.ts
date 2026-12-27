import { defineProfiles } from '../../profile'
import Modal from './Modal.vue'

// The showcase renders the modal inline (in flow, no focus trap) so the
// preview never hijacks the page; the focus contract is covered in the
// vitest spec with attachTo.
export default defineProfiles({
  component: 'modal',
  group: 'Primitives',
  target: Modal,
  profiles: [
    {
      name: 'default',
      summary: 'A md modal with a title and body copy.',
      props: { open: true, title: 'Abort the run', inline: true },
      slots: { default: 'The run stops at the next gate. Evidence is kept.' },
    },
    {
      name: 'with-footer',
      summary: 'A modal with actions in the footer slot.',
      props: { open: true, title: 'Revise the plan', inline: true },
      slots: {
        default: 'Add your guidance for the next revise loop.',
        footer: 'footer actions',
      },
    },
    {
      name: 'large',
      summary: 'A lg modal for long-form bodies.',
      props: { open: true, title: 'Review the plan', size: 'lg', inline: true },
      slots: { default: 'The full plan text renders here.' },
    },
  ],
})
