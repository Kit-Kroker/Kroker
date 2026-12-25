<script setup lang="ts">
import StateNote from '../../../shared/StateNote.vue'
import { computed } from 'vue'
import type { components } from '../../../api/generated/data-plane/schema'
import { BOARD_COLUMNS } from '../runBoard.adapter'
import { taskCard } from './swarm.adapter'

type Task = components['schemas']['Task']

const props = defineProps<{
  tasks: Task[]
  loading: boolean
  error: string | null
  /** The swarm no longer runs: the board is what was kept with the run. */
  recorded: boolean
}>()

const columns = computed(() =>
  BOARD_COLUMNS.map((column) => ({
    ...column,
    kroker: column.key === 'verified' || column.key === 'rejected',
    cards: props.tasks.filter((task) => task.status === column.key).map(taskCard),
  })),
)
</script>

<template>
  <section class="board" data-testid="swarm-board">
    <header class="head">
      <h2 class="title">Task board</h2>
      <span class="hint">
        agents claim tasks with a lease; only Kroker moves a task to Verified or Rejected
      </span>
    </header>
    <p v-if="recorded" class="fine" data-testid="swarm-recorded-note">
      Snapshot of a recorded swarm: the task board and activity are kept with the run.
    </p>

    <StateNote kind="loading" v-if="loading">Loading board tasks…</StateNote>
    <StateNote kind="error" v-else-if="error">{{ error }}</StateNote>
    <div v-else class="columns">
      <div
        v-for="column in columns"
        :key="column.key"
        class="column"
        :data-testid="`swarm-col-${column.key}`"
      >
        <div class="column-head">
          <div class="column-title">
            <span class="label">{{ column.label }}</span>
            <span class="count" :data-testid="`swarm-col-count-${column.key}`">
              {{ column.cards.length }}
            </span>
          </div>
          <div
            class="zone"
            :class="{ 'is-kroker': column.kroker }"
            :data-testid="`swarm-col-zone-${column.key}`"
          >
            {{ column.kroker ? 'Kroker writes' : 'agents write' }}
          </div>
        </div>

        <article
          v-for="card in column.cards"
          :key="card.id"
          class="card"
          :data-testid="`swarm-task-${card.id}`"
        >
          <span class="id">{{ card.id }}</span>
          <span class="name">{{ card.title }}</span>
          <span class="who">{{ card.claimant }}</span>
          <span v-if="card.lease" class="meta" data-testid="task-lease">{{ card.lease }}</span>
          <span v-if="card.evidence" class="meta" data-testid="task-evidence">
            ↳ {{ card.evidence }}
          </span>
          <span v-if="card.note" class="meta" data-testid="task-note" :data-tone="card.noteTone">
            {{ card.note }}
          </span>
          <span v-if="card.diverged" class="meta diverged" data-testid="task-diverged">
            authoritative status differs
          </span>
        </article>
        <div v-if="!column.cards.length" class="empty">—</div>
      </div>
    </div>
  </section>
</template>

<style scoped>
.board {
  display: flex;
  flex-direction: column;
  gap: 12px;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.hint {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

/* Five columns keep a readable width; the centre scrolls when narrower. */
.columns {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  grid-template-rows: auto;
  gap: 10px;
  min-width: 720px;
}

.column {
  display: flex;
  flex-direction: column;
  gap: 8px;
  min-width: 0;
}

.column-head {
  padding: 0 2px 6px;
  border-bottom: 1px solid var(--line);
}

.column-title {
  display: flex;
  align-items: baseline;
  gap: 6px;
}

.label {
  font-size: var(--text-md);
  font-weight: 600;
}

.count,
.id {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.zone {
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.zone.is-kroker {
  color: var(--status-done);
}

.card {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding: 9px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  overflow-wrap: anywhere;
}

.name {
  font-size: var(--text-sm);
  line-height: 1.35;
}

.who {
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  color: var(--ink-secondary);
}

.meta {
  font-size: var(--text-10-5);
  line-height: 1.4;
  color: var(--ink-muted);
}

.meta[data-tone='done'] {
  color: var(--status-done);
}

.meta[data-tone='failed'] {
  color: var(--status-failed);
}

.meta.diverged {
  color: var(--status-waiting);
}

.empty {
  padding: 9px 10px;
  border: 1px dashed var(--line);
  border-radius: var(--radius-md);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.fine,
.error {
  margin: 0;
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.error {
  color: var(--status-failed);
}
</style>
