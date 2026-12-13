<script setup lang="ts">
import { computed } from 'vue'

export type RunMode = 'chain' | 'swarm'

const props = defineProps<{
  mode: RunMode | string
}>()

const kind = computed<'chain' | 'swarm' | 'unknown'>(() => {
  if (props.mode === 'chain' || props.mode === 'swarm') return props.mode
  return 'unknown'
})

const label = computed(() => {
  if (kind.value === 'chain') return 'Chain'
  if (kind.value === 'swarm') return 'Swarm'
  return props.mode
})
</script>

<template>
  <span class="cmp-mode-chip" :class="`cmp-mode-chip-${kind}`">{{ label }}</span>
</template>

<style scoped>
.cmp-mode-chip {
  display: inline-flex;
  align-items: center;
  padding: 1px 7px;
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  font-weight: 500;
  line-height: 1.5;
  white-space: nowrap;
}

.cmp-mode-chip-chain,
.cmp-mode-chip-unknown {
  border: 1px solid var(--line-strong);
  background: transparent;
  color: var(--ink-secondary);
}

.cmp-mode-chip-swarm {
  border: 1px solid var(--status-running);
  background: var(--status-running-tint);
  color: var(--status-running);
}
</style>
