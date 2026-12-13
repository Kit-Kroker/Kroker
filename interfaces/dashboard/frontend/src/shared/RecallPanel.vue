<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { dataPlane } from '../api/clients'
import type { components } from '../api/generated/data-plane/schema'
import { decodeClassB } from './classB'

type RecallEntry = components['schemas']['RecallEntry']

const props = defineProps<{
  projectId: string
  runId: string
  ensureToken?: () => Promise<string | null>
}>()

const items = ref<RecallEntry[]>([])
const loading = ref(false)
const error = ref<string | null>(null)

async function load(): Promise<void> {
  if (!props.projectId || !props.runId) {
    items.value = []
    return
  }
  loading.value = true
  error.value = null
  try {
    await props.ensureToken?.()
    const {
      data,
      error: err,
      response,
    } = await dataPlane.GET('/recall', {
      params: { query: { project: props.projectId, run: props.runId } },
    })
    if (!response.ok || !data) {
      error.value = err?.detail ?? err?.title ?? 'Failed to load recall'
      items.value = []
      return
    }
    items.value = data.items
  } catch {
    error.value = 'Failed to load recall'
    items.value = []
  } finally {
    loading.value = false
  }
}

onMounted(() => {
  void load()
})

watch(
  () => [props.projectId, props.runId],
  () => {
    void load()
  },
)
</script>

<template>
  <section class="recall-panel" data-testid="recall-panel">
    <div class="recall-advisory" data-testid="recall-advisory">
      Advisory only — validators, contracts and deterministic checks outrank recalled memory.
    </div>

    <p v-if="loading" class="recall-state">Loading recall…</p>
    <p v-else-if="error" class="recall-state recall-error" data-testid="recall-error">
      {{ error }}
    </p>
    <p v-else-if="items.length === 0" class="recall-state" data-testid="recall-empty">
      No documents or gotchas recalled for this run.
    </p>

    <ul v-else class="recall-list" data-testid="recall-list">
      <li
        v-for="(entry, idx) in items"
        :key="`${entry.step ?? entry.session ?? idx}`"
        class="recall-entry"
        data-testid="recall-entry"
      >
        <header class="recall-entry-head">
          <span class="recall-scope" data-testid="recall-scope">
            <template v-if="entry.step">Step: {{ entry.step }}</template>
            <template v-else-if="entry.session">Session: {{ entry.session }}</template>
            <template v-else>Run: {{ entry.run }}</template>
          </span>
          <span class="recall-counts" data-testid="recall-counts">
            {{ entry.documents.length }}
            {{ entry.documents.length === 1 ? 'document' : 'documents' }} ·
            {{ entry.gotchas.length }} {{ entry.gotchas.length === 1 ? 'gotcha' : 'gotchas' }}
          </span>
        </header>

        <div v-if="entry.documents.length > 0" class="recall-group">
          <span class="recall-label">Documents</span>
          <ul class="recall-docs">
            <li v-for="docId in entry.documents" :key="docId" class="recall-doc-chip">
              {{ docId }}
            </li>
          </ul>
        </div>

        <div v-if="entry.gotchas.length > 0" class="recall-group">
          <span class="recall-label">Gotchas</span>
          <ul class="recall-gotchas">
            <li v-for="(gotcha, gIdx) in entry.gotchas" :key="gIdx" class="recall-gotcha">
              {{ decodeClassB(gotcha) }}
            </li>
          </ul>
        </div>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.recall-panel {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.recall-advisory {
  padding: var(--space-2) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  color: var(--ink-secondary);
  font-size: var(--text-xs);
}

.recall-state {
  margin: 0;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.recall-error {
  color: var(--status-failed);
}

.recall-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.recall-entry {
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.recall-entry-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.recall-scope {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-primary);
  font-weight: 600;
}

.recall-counts {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.recall-group {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.recall-label {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  text-transform: uppercase;
  letter-spacing: 0.04em;
}

.recall-docs {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.recall-doc-chip {
  padding: 2px var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.recall-gotchas {
  margin: 0;
  padding-left: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.recall-gotcha {
  font-size: var(--text-sm);
  color: var(--ink-primary);
}
</style>
