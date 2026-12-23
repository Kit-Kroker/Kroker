<script setup lang="ts">
import { computed } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import type { GraphCounts } from './graphEditor.adapter'

type Check = components['schemas']['GraphValidation']['checks'][number]

const props = defineProps<{ checks: Check[] | null; counts: GraphCounts }>()

/** What each check of the validator looks at. */
const REFS: Record<Check['name'], string> = {
  reachability: 'entry reaches every node',
  'port compatibility': 'payload names match exactly',
  'required in-ports': 'no required input is unfed',
  'bounded cycles': 'a back edge carries max_traversals',
  'references resolve': 'node types and payloads exist',
  'gate shape': 'the shape of each gate node',
  'path to a terminal outcome': 'a run has an end it can reach',
  'role models': 'ADR-6 over every role’s model',
}

const failed = computed(() => props.checks?.filter((c) => !c.passed).length ?? 0)
const head = computed(() => {
  if (!props.checks) return 'Checking…'
  if (!failed.value) return 'Graph valid'
  return failed.value === 1
    ? '1 error blocks this graph'
    : `${failed.value} errors block this graph`
})

const many = (n: number, one: string) => `${n} ${one}${n === 1 ? '' : 's'}`
const countsLine = computed(() =>
  [
    many(props.counts.nodes, 'node'),
    many(props.counts.edges, 'edge'),
    many(props.counts.gates, 'gate node'),
    many(props.counts.loops, 'bounded loop'),
  ].join(' · '),
)

const title = (name: string) => name.charAt(0).toUpperCase() + name.slice(1)
</script>

<template>
  <div class="validation" data-testid="validation-panel">
    <div>
      <div class="kicker">graph/validate.py</div>
      <h2
        class="head"
        :data-state="!checks ? 'pending' : failed ? 'failed' : 'valid'"
        data-testid="validation-head"
      >
        {{ head }}
      </h2>
      <div class="counts" data-testid="validation-counts">{{ countsLine }}</div>
    </div>

    <ul v-if="checks?.length" class="box">
      <li
        v-for="c in checks"
        :key="c.name"
        class="check"
        data-testid="validation-check"
        :data-key="c.name"
        :data-passed="c.passed"
      >
        <span class="mark verdict" data-testid="validation-mark">{{ c.passed ? '✓' : '✕' }}</span>
        <span class="text">
          <span class="name" data-testid="validation-name">{{ title(c.name) }}</span>
          <span class="ref" data-testid="validation-ref">{{ REFS[c.name] }}</span>
          <span v-if="c.reason" class="reason" data-testid="validation-reason">{{ c.reason }}</span>
        </span>
        <span class="result verdict" data-testid="validation-result">{{
          c.passed ? 'pass' : 'fail'
        }}</span>
      </li>
    </ul>

    <p class="note" data-testid="validation-note">
      A connection is checked as you drop it: the two payload names must be the same, or no edge is
      drawn.
    </p>
  </div>
</template>

<style scoped>
.validation {
  flex: 1;
  min-height: 0;
  overflow: hidden auto;
  padding: 16px 20px 24px;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.kicker {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.head {
  margin: 4px 0 0;
  font-size: var(--text-19);
  font-weight: 600;
  color: var(--ink-muted);
}
.head[data-state='valid'] {
  color: var(--status-done);
}
.head[data-state='failed'] {
  color: var(--status-failed);
}
.counts {
  margin-top: 4px;
  font-family: var(--font-mono);
  font-size: var(--text-11-5);
  color: var(--ink-muted);
}
.box {
  flex: none;
  list-style: none;
  margin: 0;
  padding: 0;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  overflow: hidden;
  background: var(--ground-canvas);
}
.check {
  display: flex;
  gap: 10px;
  align-items: baseline;
  padding: 8px 11px;
}
.check + .check {
  border-top: 1px solid var(--line);
}
.check[data-passed='true'] .verdict {
  color: var(--status-done);
}
.check[data-passed='false'] .verdict {
  color: var(--status-failed);
}
.mark {
  flex: none;
  width: 12px;
  font-size: var(--text-sm);
}
.text {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 1px;
  overflow-wrap: anywhere;
}
.name {
  font-size: var(--text-md);
}
.ref {
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}
.reason {
  margin-top: 3px;
  font-size: var(--text-11-5);
  line-height: 1.45;
  color: var(--ink-secondary);
}
.result {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}
.note {
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-muted);
}
</style>
