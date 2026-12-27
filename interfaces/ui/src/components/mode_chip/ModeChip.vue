<script setup lang="ts">
import { computed } from 'vue'
import { modeLabel, type RunMode } from './modeLabel'

const props = defineProps<{
  mode: RunMode | string
}>()

const kind = computed<'chain' | 'swarm' | 'unknown'>(() => {
  if (props.mode === 'chain' || props.mode === 'swarm') return props.mode
  return 'unknown'
})

const label = computed(() => modeLabel(props.mode))
</script>

<template>
  <span class="cmp-mode-chip" :class="`cmp-mode-chip-${kind}`">{{ label }}</span>
</template>

<style scoped>
.cmp-mode-chip {
  display: inline-flex;
  align-items: center;
  padding: 0 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-5);
  background: transparent;
  color: var(--ink-muted);
  font-family: var(--font-sans);
  font-size: var(--text-10-5);
  line-height: 1.5;
  white-space: nowrap;
}

.cmp-mode-chip-swarm {
  border-color: var(--status-running);
  color: var(--status-running);
}
</style>
