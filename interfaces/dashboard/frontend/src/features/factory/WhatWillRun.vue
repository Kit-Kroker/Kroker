<script setup lang="ts">
import type { Check } from './agents.adapter'

defineProps<{ checks: Check[]; yaml: string | null }>()
</script>

<template>
  <aside class="will-run" data-testid="agent-will-run">
    <div v-if="checks.length" class="block">
      <span class="caption">Check before publishing</span>
      <div v-for="c in checks" :key="c.id" class="check" :data-testid="`agent-check-${c.id}`">
        <span class="dot" :class="`is-${c.tone}`" />
        <span>
          <span class="title">{{ c.title }}</span>
          <br />
          <span class="detail">{{ c.detail }}</span>
        </span>
      </div>
    </div>
    <div v-if="yaml !== null" class="block">
      <span class="caption">What will run</span>
      <pre class="yaml" data-testid="agent-yaml">{{ yaml }}</pre>
    </div>
  </aside>
</template>

<style scoped>
.will-run {
  display: flex;
  flex-direction: column;
  gap: 14px;
  width: 380px;
  flex: none;
  overflow: auto;
  padding: 18px 20px 28px;
  border-left: 1px solid var(--line);
  background: var(--ground-shell);
}
.block {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.caption {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.check {
  display: flex;
  gap: var(--space-2);
  font-size: var(--text-sm);
  line-height: 1.4;
}
.dot {
  flex: none;
  width: 7px;
  height: 7px;
  margin-top: 6px;
  border-radius: var(--radius-round);
}
.dot.is-failed {
  background: var(--status-failed);
}
.dot.is-waiting {
  background: var(--status-waiting);
}
.title {
  font-weight: 600;
}
.detail {
  color: var(--ink-secondary);
}
.yaml {
  margin: 0;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

/* NFR-P7-13, D3: narrow windows. */
@media (max-width: 1279px) {
  .will-run {
    width: 340px;
  }
}
</style>
