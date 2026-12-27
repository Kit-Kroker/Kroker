<script setup lang="ts">
import type { components } from '../../api/generated/control-plane/schema'
import { storageLine } from './brain.adapter'

type BrainSpace = components['schemas']['BrainSpace']

defineProps<{
  spaces: BrainSpace[]
  selectedId: string | null
  /** Counts of the spaces read so far; the space itself carries none. */
  docCounts: Record<string, number>
}>()
defineEmits<{ select: [id: string] }>()
</script>

<template>
  <aside class="spaces" data-testid="brain-spaces">
    <span class="title">Spaces</span>
    <button
      v-for="space in spaces"
      :key="space.id"
      type="button"
      class="space"
      :aria-pressed="space.id === selectedId"
      :data-testid="`brain-space-${space.id}`"
      @click="$emit('select', space.id)"
    >
      <span class="top">
        <span class="name">{{ space.name }}</span>
        <span v-if="space.protected" aria-label="protected">🔒</span>
        <span v-if="docCounts[space.id] !== undefined" class="docs" data-testid="space-docs">
          {{ docCounts[space.id] }} docs
        </span>
      </span>
      <span class="storage" data-testid="space-storage">{{ storageLine(space.cap_mb) }}</span>
    </button>
  </aside>
</template>

<style scoped>
.spaces {
  box-sizing: border-box;
  flex: none;
  width: 270px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 14px 12px 20px;
  border-right: 1px solid var(--line);
}

.title {
  padding: 0 8px 4px;
  font-size: var(--text-xs);
  font-weight: 600;
  letter-spacing: 0.05em;
  text-transform: uppercase;
  color: var(--ink-muted);
}

.space {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 8px 9px;
  border: none;
  border-radius: var(--radius-md);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.space[aria-pressed='true'] {
  background: var(--ground-raised);
}

.top {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.name {
  font-size: var(--text-md);
  font-weight: 500;
}

.docs {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.storage {
  font-family: var(--font-mono);
  font-size: var(--text-10);
  color: var(--ink-muted);
}
</style>
