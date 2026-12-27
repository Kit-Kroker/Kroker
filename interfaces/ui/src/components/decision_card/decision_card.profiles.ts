import { defineProfiles } from '../../profile'
import DecisionCard from './DecisionCard.vue'

export default defineProfiles({
  component: 'decision_card',
  group: 'Forms',
  target: DecisionCard,
  profiles: [
    {
      name: 'detail',
      summary: 'The v14 decision detail: zones, text, actions, outcomes, chat, details.',
      props: {
        kicker: 'Review',
        schema: 'gate.plan',
        title: 'Approve the retry plan',
        where: 'Billing · WI-42',
        waiting: 'Waiting on Ann Martin, Dana Reed',
        deadline: 'No-answer deadline: 2026-12-20T09:00:00Z',
        lead: 'The export failed twice; this plan retries it once the gate opens.',
        fields: [
          { k: 'Round', v: 'r1' },
          { k: 'Cost', v: '$1.87', mono: true },
          { k: 'Tests', v: '2 failed in tax.spec.ts', zone: 'system' as const },
          { k: 'Note', v: 'tried rounding half-up', zone: 'agent' as const },
        ],
        actions: [
          {
            id: 'approve',
            label: 'Approve',
            title: 'the run goes on',
            variant: 'primary' as const,
          },
          {
            id: 'revise',
            label: 'Revise with guidance',
            title: 'the step is redone with your text',
            variant: 'default' as const,
            needsText: true,
          },
          {
            id: 'reject',
            label: 'Reject',
            title: 'the run stops at this gate',
            variant: 'danger' as const,
          },
        ],
        chat: 'cht_01',
        alsoSent: 'Also sent to Ann Martin, Dana Reed',
        details: [
          { k: 'type', v: 'decision.opened' },
          { k: 'run', v: 'run_billing_01' },
          { k: 'node', v: 'gate.plan' },
          { k: 'schema', v: 'EventHint' },
        ],
        foot: 'decided by policy (soft)',
      },
    },
    {
      name: 'answered',
      summary: 'A decided card: the controls are gone, the decided line shows.',
      props: {
        kicker: 'Over budget',
        schema: 'budget',
        title: 'Retry the Linear export',
        where: 'Billing · run_billing_01',
        answered: 'Ann Martin decided · approve',
        fields: [{ k: 'Ceiling', v: '$20', mono: true }],
      },
    },
    {
      name: 'tests-failing',
      summary: 'A task gate: guidance text, the locked-tests toggle, three actions with outcomes.',
      props: {
        kicker: 'Tests still failing',
        schema: 'gate.task',
        title: 'Fix tax rounding test failures',
        where: 'Billing · WI-42',
        waiting: 'No one holds tech_lead',
        lead: 'Unit tests failed after maximum fix attempts.',
        fields: [
          { k: 'Tests', v: '2 failed in tax.spec.ts', zone: 'system' as const },
          { k: 'Attempt', v: 'rounding half-up tried', zone: 'agent' as const },
        ],
        text: { label: 'Guidance', hint: 'Answer in plain words', value: '', required: true },
        toggle: { label: 'Let the agent edit the locked tests', value: false },
        actions: [
          {
            id: 'approve',
            label: 'Approve',
            title: 'accept the task',
            variant: 'primary' as const,
          },
          {
            id: 'revise',
            label: 'Revise with guidance',
            title: 'the agent tries again with your text',
            variant: 'default' as const,
            needsText: true,
          },
          {
            id: 'reject',
            label: 'Reject',
            title: 'the task is quarantined and the run fails',
            variant: 'danger' as const,
          },
        ],
      },
    },
    {
      name: 'guidance',
      summary: 'A clarify card: answer text and required marker, one primary action.',
      props: {
        kicker: 'Question',
        schema: 'clarify',
        title: 'Which currency do credit notes use?',
        where: 'Billing · WI-51',
        lead: 'The invoices mix EUR and USD today.',
        fields: [{ k: 'Suggestion', v: 'EUR', zone: 'system' as const }],
        text: { label: 'Your answer', hint: 'Answer in plain words', value: '', required: true },
        actions: [
          {
            id: 'send_answer',
            label: 'Send answer',
            title: 'your answer goes back to the agent that asked',
            variant: 'primary' as const,
            needsText: true,
          },
        ],
      },
    },
  ],
})
