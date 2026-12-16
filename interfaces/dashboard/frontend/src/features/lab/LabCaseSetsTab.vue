<script setup lang="ts">
import type { components } from '../../api/generated/data-plane/schema'

type CaseSet = components['schemas']['CaseSet']

defineProps<{
  caseSets: CaseSet[]
  viewingAsAgent: boolean
}>()
</script>

<template>
  <div class="case-sets-grid" data-testid="lab-case-sets-tab">
    <article
      v-for="cs in caseSets"
      :key="cs.id"
      class="case-card"
      :data-testid="`case-set-${cs.tier}`"
    >
      <header class="card-head">
        <h3 class="tier-title">{{ cs.tier }}</h3>
        <span class="mono muted">{{ cs.id }}</span>
      </header>

      <template v-if="cs.tier === 'hidden'">
        <p v-if="viewingAsAgent" class="hidden-notice" data-testid="hidden-case-set-notice">
          Not visible to agents.
        </p>
        <div v-else class="meta-rows">
          <div>
            Cases: <strong class="mono">{{ cs.hidden_count ?? '—' }}</strong>
          </div>
          <div>
            Last refreshed: <strong class="mono">{{ cs.hidden_refreshed_on ?? '—' }}</strong>
          </div>
          <p class="muted">No case text is ever shown, including to admins.</p>
        </div>
      </template>

      <template v-else>
        <div class="meta-rows">
          <div>
            Bucket: <span class="mono">{{ cs.bucket }}</span>
          </div>
          <div v-for="(val, key) in cs.metadata" :key="key">
            <span>{{ key }}:</span> <strong>{{ val }}</strong>
          </div>
        </div>
      </template>
    </article>
  </div>
</template>

<style scoped>
.case-sets-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}
.case-card {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.tier-title {
  margin: 0;
  text-transform: capitalize;
  font-size: var(--text-md);
}
.meta-rows {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-sm);
}
.hidden-notice {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
