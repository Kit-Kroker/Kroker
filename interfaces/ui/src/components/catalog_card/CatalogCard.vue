<script setup lang="ts">
// 018 T059 (S8, FR-044): the Graphs catalog card. Presentational — the
// Graphs view maps the shipped-graphs read to these props and turns `act`
// into navigation (Open in Design). A value with no source renders
// 'not measured', never null or undefined.
export interface CatalogCount {
  label: string
  n: number
}

defineProps<{
  kicker: string
  name: string
  sha: string
  description: string | null
  when: string | null
  counts: CatalogCount[]
  action: { label: string }
}>()

defineEmits<{ act: [] }>()
</script>

<template>
  <article class="cmp-catalog-card">
    <header class="head">
      <p class="kicker" data-testid="catalog-kicker">{{ kicker }}</p>
      <p class="sha mono" data-testid="catalog-sha" :title="sha">{{ sha.slice(0, 12) }}…</p>
    </header>
    <h3 class="name">
      <code class="mono" data-testid="catalog-name">{{ name }}</code>
    </h3>
    <p class="description" data-testid="catalog-description">
      {{ description ?? 'not measured' }}
    </p>
    <p class="when mono" data-testid="catalog-when">{{ when ?? 'not measured' }}</p>
    <footer class="foot">
      <span v-for="c in counts" :key="c.label" class="count" data-testid="catalog-count">
        <span class="n">{{ c.n }}</span> {{ c.label }}
      </span>
      <button type="button" class="action" data-testid="catalog-action" @click="$emit('act')">
        {{ action.label }}
      </button>
    </footer>
  </article>
</template>

<style scoped>
.cmp-catalog-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
  padding: 18px 20px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--ground-shell);
}
.head {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}
.kicker {
  margin: 0;
  white-space: nowrap;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.mono {
  font-family: var(--font-mono);
}
.sha {
  margin: 0;
  font-size: var(--text-11-5);
  color: var(--ink-muted);
  white-space: nowrap;
}
.name {
  margin: 0;
  font-size: var(--text-xl);
  font-weight: 600;
  color: var(--ink-primary);
  overflow-wrap: anywhere;
}
.name code {
  font-size: inherit;
}
.description {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}
.when {
  margin: 4px 0 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.foot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-4);
  margin-top: auto;
  padding-top: var(--space-3);
  border-top: 1px solid var(--line);
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.count .n {
  color: var(--ink-primary);
}
.action {
  margin-left: auto;
  padding: 5px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-primary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.action:hover {
  border-color: var(--ink-muted);
}
.action:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}
</style>
