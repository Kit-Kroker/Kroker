<script setup lang="ts">
import { SegmentedControl } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { pipelineLabel, usageLine } from './factory.adapter'

defineProps<{
  pipelines: components['schemas']['Pipeline'][]
  selected: components['schemas']['Pipeline'] | null
  canJudge: boolean
}>()
defineEmits<{ select: [id: string]; detailed: []; create: [] }>()
</script>

<template>
  <div class="top-bar">
    <SegmentedControl
      class="picker"
      label="Pipeline"
      data-testid="pipeline-picker"
      testid-prefix="pipeline-option"
      :options="pipelines.map((p) => ({ value: p.id, label: pipelineLabel(p.name) }))"
      :model-value="selected?.id ?? ''"
      @update:model-value="(id: string) => $emit('select', id)"
    />
    <span v-if="usageLine(selected?.usage)" class="usage" data-testid="pipeline-usage">
      {{ usageLine(selected?.usage) }}
    </span>
    <span class="grow" />
    <div class="segments is-small" role="group" aria-label="View mode">
      <button type="button" class="segment" aria-pressed="true">Simple</button>
      <button
        type="button"
        class="segment"
        aria-pressed="false"
        data-testid="pipeline-detailed-btn"
        @click="$emit('detailed')"
      >
        Detailed
      </button>
    </div>
    <button
      v-if="canJudge"
      type="button"
      class="new"
      data-testid="new-pipeline-btn"
      @click="$emit('create')"
    >
      + New pipeline
    </button>
  </div>
</template>

<style scoped>
.top-bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
}

.picker {
  flex-wrap: wrap;
}

.segments {
  display: flex;
  flex-wrap: wrap;
  gap: 2px;
  padding: 3px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-raised);
}

.segments.is-small {
  border-radius: var(--radius-md);
}

.segment {
  padding: 6px 12px;
  border: none;
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-md);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
}

.is-small .segment {
  padding: 4px 10px;
  font-size: var(--text-sm);
}

.segment[aria-pressed='true'] {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.usage {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.grow {
  flex: 1;
}

.new {
  padding: 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}
</style>
