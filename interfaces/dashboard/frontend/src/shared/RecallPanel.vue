<script setup lang="ts">
import StateNote from './StateNote.vue'
import { ref, watch } from 'vue'
import { controlPlane, dataPlane } from '../api/clients'
import { recallRow } from './recall.adapter'

const RUN_LIMIT = 20

const props = defineProps<{
  projectId: string
  ensureToken?: () => Promise<string | null>
}>()

const rows = ref<ReturnType<typeof recallRow>[]>([])
const loading = ref(false)
const error = ref<string | null>(null)
const capped = ref(false)
const unread = ref(0)

// A late answer for a previous project is dropped.
let latest = 0

// Recall is read one run at a time (the run is a required query), so the
// project's list is the newest runs' answers put together.
async function readRun(project: string, run: string) {
  try {
    const res = await dataPlane.GET('/recall', { params: { query: { project, run } } })
    return res.response.ok && res.data ? res.data.items : null
  } catch {
    return null
  }
}

async function load(): Promise<void> {
  const read = ++latest
  const project = props.projectId
  rows.value = []
  error.value = null
  capped.value = false
  unread.value = 0
  loading.value = !!project
  if (!project) return
  try {
    await props.ensureToken?.()
    const res = await controlPlane.GET('/runs', { params: { query: { project } } })
    if (read !== latest) return
    if (!res.response.ok || !res.data) throw new Error('runs')
    const runs = res.data.items.slice(0, RUN_LIMIT)
    const answers = await Promise.all(runs.map((run) => readRun(project, run.id)))
    if (read !== latest) return
    const failed = answers.filter((items) => items === null).length
    if (runs.length > 0 && failed === runs.length) throw new Error('recall')
    capped.value = res.data.items.length > RUN_LIMIT || res.data.next_cursor !== null
    unread.value = failed
    rows.value = answers.flatMap((items) => (items ?? []).map(recallRow))
  } catch {
    if (read === latest) error.value = 'Failed to load recall'
  } finally {
    if (read === latest) loading.value = false
  }
}

watch(() => props.projectId, load, { immediate: true })
</script>

<template>
  <section class="recall-panel" data-testid="recall-panel">
    <p class="intro">
      Hindsight memory is recall built from Brain and from runs. Each run stores what it recalled
      per step, so you can see which documents shaped it.
    </p>
    <p class="intro" data-testid="recall-advisory">
      Advisory only — validators, contracts and deterministic checks outrank recalled memory.
    </p>

    <StateNote kind="loading" v-if="loading">Loading recall…</StateNote>
    <StateNote kind="error" v-else-if="error" data-testid="recall-error">{{ error }}</StateNote>
    <template v-else>
      <p v-if="capped" class="state" data-testid="recall-capped">
        Showing recall for the first 20 runs listed.
      </p>
      <StateNote kind="error" v-if="unread" data-testid="recall-partial">
        {{ unread === 1 ? '1 run' : `${unread} runs` }} could not be read.
      </StateNote>
      <StateNote kind="empty" v-if="rows.length === 0" data-testid="recall-empty">
        No documents or gotchas recalled.
      </StateNote>
      <ul v-else class="list">
        <li v-for="(row, index) in rows" :key="index" class="row" data-testid="recall-entry">
          <span class="run" data-testid="recall-run">{{ row.run }}</span>
          <span class="scope" data-testid="recall-scope">{{ row.scope }}</span>
          <span class="what" data-testid="recall-what">{{ row.what }}</span>
          <span class="count" data-testid="recall-counts">{{ row.count }}</span>
        </li>
      </ul>
    </template>
  </section>
</template>

<style scoped>
.recall-panel {
  max-width: 1100px;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.intro,
.state {
  max-width: 900px;
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-muted);
}

.list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.row {
  display: grid;
  grid-template-columns: 90px 140px minmax(0, 1fr) 80px;
  gap: 12px;
  align-items: center;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  overflow-wrap: anywhere;
}

.run {
  font-family: var(--font-mono);
  font-size: var(--text-md);
}

.scope {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.what {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
}

.count {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
