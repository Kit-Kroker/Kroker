<script setup lang="ts">
import { computed } from 'vue'

export type DiffLineKind = 'context' | 'add' | 'remove'

export interface DiffLine {
  kind: DiffLineKind
  text: string
  oldLine?: number
  newLine?: number
}

const props = withDefaults(
  defineProps<{
    path?: string
    lines: DiffLine[]
    emptyText?: string
  }>(),
  {
    emptyText: 'No changes',
  },
)

const counts = computed(() => {
  let adds = 0
  let removes = 0
  for (const line of props.lines) {
    if (line.kind === 'add') adds += 1
    else if (line.kind === 'remove') removes += 1
  }
  return { adds, removes }
})

const hasLineNumbers = computed(() =>
  props.lines.some((line) => line.oldLine !== undefined || line.newLine !== undefined),
)

function prefixOf(kind: DiffLineKind): string {
  if (kind === 'add') return '+'
  if (kind === 'remove') return '−'
  return ' '
}
</script>

<template>
  <div class="cmp-diff-view">
    <header v-if="path" class="header">
      <span class="path">{{ path }}</span>
      <span class="counts">
        <span class="adds">+{{ counts.adds }}</span>
        <span class="removes">−{{ counts.removes }}</span>
      </span>
    </header>
    <div v-if="lines.length === 0" class="cmp-diff-empty">{{ emptyText }}</div>
    <div v-else class="lines" role="region" :aria-label="path ? `Diff for ${path}` : 'Diff'">
      <div
        v-for="(line, index) in lines"
        :key="index"
        class="cmp-diff-line"
        :class="`cmp-diff-line-${line.kind}`"
      >
        <span v-if="hasLineNumbers" class="gutter">{{ line.oldLine ?? '' }}</span>
        <span v-if="hasLineNumbers" class="gutter">{{ line.newLine ?? '' }}</span>
        <span class="prefix" aria-hidden="true">{{ prefixOf(line.kind) }}</span>
        <span class="text">{{ line.text }}</span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.cmp-diff-view {
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  overflow: hidden;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding: 6px var(--space-3);
  background: var(--ground-raised);
  border-bottom: 1px solid var(--line);
}

.path {
  color: var(--ink-primary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.counts {
  display: inline-flex;
  gap: var(--space-2);
  flex-shrink: 0;
}

.adds {
  color: var(--status-done);
}

.removes {
  color: var(--status-failed);
}

.cmp-diff-empty {
  padding: var(--space-3);
  font-family: var(--font-sans);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.lines {
  overflow-x: auto;
  padding: 4px 0;
}

.cmp-diff-line {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  padding: 1px var(--space-3);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.cmp-diff-line-add {
  background: var(--status-done-tint);
  color: var(--ink-primary);
}

.cmp-diff-line-add .prefix {
  color: var(--status-done);
}

.cmp-diff-line-remove {
  background: var(--status-failed-tint);
  color: var(--ink-primary);
}

.cmp-diff-line-remove .prefix {
  color: var(--status-failed);
}

.gutter {
  min-width: 28px;
  text-align: right;
  color: var(--ink-dim);
  user-select: none;
  flex-shrink: 0;
}

.prefix {
  width: 10px;
  flex-shrink: 0;
  user-select: none;
}

.text {
  white-space: pre;
}
</style>
