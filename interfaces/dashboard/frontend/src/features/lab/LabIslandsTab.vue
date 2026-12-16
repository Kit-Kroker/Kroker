<script setup lang="ts">
import type { components } from '../../api/generated/data-plane/schema'

type Island = components['schemas']['Island']

const ISLAND_LABELS: Record<Island['name'], string> = {
  review: 'Review',
  planning: 'Planning',
  build: 'Build',
  research: 'Research',
  design: 'Design',
}

const ORDERED_ISLANDS: Island['name'][] = ['review', 'planning', 'build', 'research', 'design']

const props = defineProps<{
  islands: Island[]
}>()

function experimentsFor(name: Island['name']) {
  return props.islands.find((i) => i.name === name)?.experiments ?? []
}
</script>

<template>
  <div class="islands-grid" data-testid="lab-islands-tab">
    <section
      v-for="name in ORDERED_ISLANDS"
      :key="name"
      class="island-col"
      :data-testid="`island-col-${name}`"
    >
      <h3 class="island-title">{{ ISLAND_LABELS[name] }}</h3>
      <p v-if="experimentsFor(name).length === 0" class="muted">No experiments yet.</p>
      <div v-else class="card-list">
        <article
          v-for="exp in experimentsFor(name)"
          :key="exp.id"
          class="exp-card"
          :data-testid="`island-exp-${exp.id}`"
        >
          <div class="exp-id mono">{{ exp.id }}</div>
          <div class="exp-change">{{ exp.change }}</div>
          <div class="exp-lineage">
            <span class="muted">
              {{ exp.lineage ?? 'root' }}
            </span>
            <span v-if="exp.lineage === 'not a parent'" class="flag-chip">not a parent</span>
          </div>
        </article>
      </div>
    </section>
  </div>
</template>

<style scoped>
.islands-grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: var(--space-3);
}
.island-col {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.island-title {
  margin: 0;
  font-size: var(--text-sm);
}
.card-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.exp-card {
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  display: flex;
  flex-direction: column;
  gap: 4px;
}
.exp-id {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.exp-change {
  font-size: var(--text-xs);
}
.exp-lineage {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-1);
}
.flag-chip {
  font-size: var(--text-xs);
  padding: 1px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--status-failed);
  color: var(--status-failed);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
