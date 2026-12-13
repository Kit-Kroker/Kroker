import { defineProfiles } from '../../profile'
import DiffView from './DiffView.vue'

export default defineProfiles({
  component: 'diff_view',
  group: 'Data',
  target: DiffView,
  profiles: [
    {
      name: 'mixed',
      summary: 'File header with additions, removals, and context.',
      props: {
        path: 'brain/hypotheses/exp-118.md',
        lines: [
          { kind: 'context', text: '## Verification policy' },
          { kind: 'remove', text: 'Require 1 reviewer check.' },
          { kind: 'add', text: 'Require 1 reviewer check on an independent model family.' },
        ],
      },
    },
    {
      name: 'no-header',
      summary: 'Inline diff block without a file path header.',
      props: {
        lines: [
          { kind: 'remove', text: 'max_claims: 15' },
          { kind: 'add', text: 'max_claims: 30' },
        ],
      },
    },
    {
      name: 'with-line-numbers',
      summary: 'Diff lines with old and new line number gutters.',
      props: {
        path: 'agents/reviewer/agent.yaml',
        lines: [
          { kind: 'context', text: 'model: claude-sonnet', oldLine: 4, newLine: 4 },
          { kind: 'remove', text: 'temperature: 0.7', oldLine: 5 },
          { kind: 'add', text: 'temperature: 0.2', newLine: 5 },
        ],
      },
    },
    {
      name: 'empty',
      summary: 'Empty diff renders its empty state.',
      props: { path: 'docs/unchanged.md', lines: [] },
    },
  ],
})
