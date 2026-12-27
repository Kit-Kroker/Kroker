<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed } from 'vue'
import type { components } from '../../api/generated/data-plane/schema'
import { islandColumns } from './lab-tabs.adapter'
import { score, statusTone, type ExperimentSummary } from './lab.adapter'

const props = defineProps<{
  islands: components['schemas']['Island'][] | null
  experiments: ExperimentSummary[]
}>()

const emit = defineEmits<{ open: [id: string] }>()

const columns = computed(() => islandColumns(props.islands ?? [], props.experiments))
</script>

<template>
  <div data-testid="lab-islands-tab">
    <StateNote kind="error" v-if="!islands" data-testid="lab-islands-error">
      Could not load the islands
    </StateNote>
    <template v-else>
      <p class="note">
        Islands are parallel lines of approach. A parent is picked by quality and novelty; flagged
        experiments stay in the archive but are not parents.
      </p>
      <div class="grid">
        <section
          v-for="column in columns"
          :key="column.name"
          class="column"
          :data-testid="`island-col-${column.name}`"
        >
          <h2 class="name">{{ column.label }}</h2>
          <button
            v-for="card in column.cards"
            :key="card.id"
            type="button"
            class="card"
            :style="{ marginLeft: `${Math.min(card.depth, 4) * 14}px` }"
            :data-testid="`island-exp-${card.id}`"
            @click="emit('open', card.id)"
          >
            <span class="top">
              <span class="mono short">{{ card.short }}</span>
              <span v-if="card.status" :class="`tone-${statusTone(card.status)}`">
                ● {{ card.status }}
              </span>
              <span v-if="card.validation !== undefined" class="mono faint value">
                {{ score(card.validation) }}
              </span>
            </span>
            <span class="title">{{ card.title }}</span>
            <span v-if="card.from || card.notParent" class="from">
              {{ card.from }}
              <span v-if="card.notParent" class="tone-failed">not a parent</span>
            </span>
          </button>
        </section>
      </div>
    </template>
  </div>
</template>

<style scoped>
p,
h2 {
  margin: 0;
}

.note {
  margin-bottom: 12px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.grid {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 12px;
}

.column {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}

.name {
  padding-bottom: 6px;
  border-bottom: 1px solid var(--line);
  font-size: var(--text-lg);
  font-weight: 600;
}

.card {
  display: flex;
  flex-direction: column;
  gap: 3px;
  padding: 8px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  color: var(--ink-primary);
  font: inherit;
  text-align: left;
  overflow-wrap: anywhere;
  cursor: pointer;
}

.top {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  font-size: var(--text-xs);
}

.short {
  font-weight: 600;
}

.value {
  margin-left: auto;
}

.title {
  font-size: var(--text-sm);
  line-height: 1.35;
}

.from {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.mono {
  font-family: var(--font-mono);
}

.faint {
  color: var(--ink-muted);
}

.tone-failed {
  color: var(--status-failed);
}

.tone-done {
  color: var(--status-done);
}

.tone-waiting {
  color: var(--status-waiting);
}

.tone-running {
  color: var(--status-running);
}

.tone-muted {
  color: var(--ink-muted);
}

.tone-plain {
  color: var(--ink-secondary);
}
</style>
