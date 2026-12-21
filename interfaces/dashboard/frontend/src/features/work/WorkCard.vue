<script setup lang="ts">
import { computed } from 'vue'
import { ModeChip } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { elapsedLabel } from '../../shared/elapsed'
import { isWaiting, outcomeLabel, sourceLabel } from './workCopy'

// T1701 (v14 §4.1; P:1786-1799): one work item on the board. The board
// draws the shell; this is what the card says: the mode first, where the
// item came from, its title, how it stands, where it is, and the way in.

type RunCard = components['schemas']['RunCard']

const props = defineProps<{ run: RunCard }>()

const emit = defineEmits<{ open: [runId: string] }>()

const DASH = '—'

const waiting = computed(() => isWaiting(props.run))
const decide = computed(() => waiting.value && props.run.needs_me)

// How the item stands: a waiting one says whom it waits on; the rest
// their outcome, a queued one with a hollow dot.
const outcomeText = computed(() => {
  if (waiting.value) {
    return props.run.needs_me ? 'waiting on you' : `waiting on ${props.run.waiting_on}`
  }
  return outcomeLabel(props.run.outcome)
})

const outcomeClass = computed(() => {
  if (waiting.value || props.run.outcome === 'escalated') return 'is-waiting'
  if (props.run.outcome === 'completed') return 'is-done'
  if (props.run.outcome === 'failed' || props.run.outcome === 'rejected') return 'is-failed'
  if (props.run.outcome === 'queued') return 'is-queued'
  if (props.run.outcome === 'running') return 'is-running'
  return ''
})

// A swarm says how far its criteria, roster and claims are; a chain says
// where it is, or its graph, or nothing.
const whereText = computed(() => {
  const run = props.run
  if (run.mode === 'swarm') {
    return `criteria ${run.criteria_verified}/${run.criteria_total} · ${run.agents_active} agents · claims ${run.claims_used}/${run.claims_max}`
  }
  if (run.where.length > 0) return run.where.join(' · ')
  return run.graph_name ?? DASH
})

const cost = computed(() =>
  props.run.cost_usd === null ? 'unpriced' : `$${props.run.cost_usd.toFixed(2)}`,
)

// The way in follows the item: a person it waits on decides; a swarm
// opens its swarm view; anything else opens its chat.
const openLabel = computed(() => {
  if (decide.value) return 'Decide'
  return props.run.mode === 'swarm' ? 'Open swarm' : 'Open chat'
})
</script>

<template>
  <div class="work-card" :class="{ 'is-waiting': waiting }">
    <div class="work-card-head" data-testid="work-card-head">
      <ModeChip :mode="run.mode" />
      <span class="source" data-testid="work-card-source">{{ sourceLabel(run.source) }}</span>
      <span class="ref" data-testid="work-card-ref">{{ run.external_reference ?? DASH }}</span>
      <span class="grow"></span>
      <span class="id" data-testid="work-card-id"
        >{{ run.id }}<template v-if="run.rerun_of"> · re-run of {{ run.rerun_of }}</template></span
      >
    </div>

    <div class="work-card-title" data-testid="work-card-title">{{ decodeClassB(run.title) }}</div>

    <div class="work-card-outcome" :class="outcomeClass" data-testid="work-card-outcome">
      <span class="dot" :class="{ 'is-hollow': run.outcome === 'queued' && !waiting }"></span>
      <span>{{ outcomeText }}</span>
    </div>

    <div class="work-card-where" data-testid="work-card-where">{{ whereText }}</div>

    <footer class="work-card-footer" data-testid="work-card-footer">
      <span>{{ run.started_by.display_name ?? run.started_by.id }}</span>
      <span class="grow"></span>
      <span class="mono">{{ cost }}</span>
      <span class="mono">{{ elapsedLabel(run.elapsed_s) }}</span>
      <button
        type="button"
        class="open"
        :class="{ 'is-waiting': decide }"
        :data-testid="`work-open-${run.id}`"
        @click="emit('open', run.id)"
      >
        {{ openLabel }}
      </button>
    </footer>
  </div>
</template>

<style scoped>
.work-card {
  display: flex;
  flex-direction: column;
  gap: 7px;
  min-width: 0;
  color: var(--ink-primary);
}

.work-card-head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  min-width: 0;
}

.source {
  flex: none;
  padding: 1px 6px;
  border-radius: var(--radius-sm);
  border: 1px solid var(--line-strong);
  color: var(--ink-secondary);
  font-family: var(--font-sans);
}

.ref {
  min-width: 0;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.grow {
  flex: 1;
}

.id {
  flex: none;
  margin-left: auto;
  font-weight: 600;
  color: var(--ink-secondary);
}

.work-card-title {
  font-size: var(--text-14);
  font-weight: 500;
  line-height: 1.35;
  text-wrap: pretty;
  overflow-wrap: anywhere;
}

.work-card-outcome {
  display: flex;
  align-items: center;
  gap: 7px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.dot {
  flex: none;
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: currentColor;
}

.dot.is-hollow {
  background: transparent;
  box-shadow: inset 0 0 0 1.5px currentColor;
}

.work-card-outcome.is-waiting {
  color: var(--status-waiting);
}

.work-card-outcome.is-running {
  color: var(--status-running);
}

.work-card-outcome.is-done {
  color: var(--status-done);
}

.work-card-outcome.is-failed {
  color: var(--status-failed);
}

.work-card-where {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.work-card-footer {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding-top: var(--space-2);
  border-top: 1px solid var(--line);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.mono {
  font-family: var(--font-mono);
}

.open {
  cursor: pointer;
  margin-left: auto;
  padding: 4px 10px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-sm);
  font-weight: 500;
}

.open.is-waiting {
  border-color: var(--status-waiting);
  background: var(--status-waiting);
  color: var(--ink-inverse);
}
</style>
