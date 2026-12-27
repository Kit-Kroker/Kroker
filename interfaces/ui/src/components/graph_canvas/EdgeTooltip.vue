<script setup lang="ts">
// v14 §5.1 (T1802): what hovering an edge shows - From, To and State
// (P:393-403). The caller positions it above the edge's midpoint.
defineProps<{
  tooltip: { title: string; from: string; to: string; state: string }
  tone?: string
}>()
</script>

<template>
  <div class="edge-tooltip" :class="tone ? `is-${tone}` : ''" data-testid="graph-edge-tooltip">
    <div class="edge-tooltip-title" data-testid="edge-tooltip-title">{{ tooltip.title }}</div>
    <div class="edge-tooltip-row">
      <span class="k">From</span>
      <span class="v" data-testid="edge-tooltip-from">{{ tooltip.from }}</span>
    </div>
    <div class="edge-tooltip-row">
      <span class="k">To</span>
      <span class="v" data-testid="edge-tooltip-to">{{ tooltip.to }}</span>
    </div>
    <div class="edge-tooltip-row">
      <span class="k">State</span>
      <span class="v state" data-testid="edge-tooltip-state">{{ tooltip.state }}</span>
    </div>
  </div>
</template>

<style scoped>
/* v14 §5.1: the edge tooltip, 270px (P:393-403). */
.edge-tooltip {
  box-sizing: border-box;
  width: 270px;
  padding: 10px 12px;
  border-radius: 9px;
  background: var(--ground-raised);
  border: 1px solid var(--line);
  box-shadow: var(--shadow-overlay);
  font-size: var(--text-sm);
}
.edge-tooltip-title {
  font-family: var(--font-mono);
  font-size: 12.5px;
  font-weight: 500;
  color: var(--ink-primary);
}
.edge-tooltip-row {
  display: flex;
  gap: var(--space-2);
  margin-top: 3px;
}
.edge-tooltip-row .k {
  flex: none;
  width: 44px;
  color: var(--ink-muted);
}
.edge-tooltip-row .v {
  font-family: var(--font-mono);
  color: var(--ink-secondary);
}
.edge-tooltip.is-active .v.state {
  color: var(--status-running);
}
.edge-tooltip.is-done .v.state {
  color: var(--status-done);
}
.edge-tooltip.is-waiting .v.state {
  color: var(--status-waiting);
}
.edge-tooltip.is-failed .v.state {
  color: var(--status-failed);
}
</style>
