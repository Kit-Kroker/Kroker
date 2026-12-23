<script setup lang="ts">
import { computed } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { BOARD_COLUMNS, cardView } from './runBoard.adapter'
import { lockHoursLeft } from './runInspector.adapter'

type TaskLock = components['schemas']['TaskLock']
type BoardTask = DataPlaneComponents['schemas']['Task']

const props = defineProps<{
  loading: boolean
  error: string | null
  tasks: BoardTask[]
  taskLocks: Record<string, TaskLock>
  lockBusyTaskId: string | null
  canMutate: boolean
  /** The chain run's page head; the swarm run's board is the grid alone. */
  runId?: string
  /** An open tool escalation refuses a pull until it is answered. */
  pullBlocked?: boolean
}>()

const emit = defineEmits<{
  pull: [taskId: string]
  push: [taskId: string]
  release: [taskId: string]
}>()

const columns = computed(() =>
  BOARD_COLUMNS.map((column) => ({
    ...column,
    cards: props.tasks
      .filter((task) => task.status === column.key)
      .map((task) => ({ id: task.id, ...cardView(task) })),
  })),
)

function lockText(lock: TaskLock): string {
  const parts = ['Locked']
  if (lock.branch) parts.push(lock.branch)
  const hours = lockHoursLeft(lock.expires_at)
  if (hours !== null) parts.push(`lock expires in ${hours}h`)
  return parts.join(' · ')
}
</script>

<template>
  <div class="board-tab" :class="{ 'board-page': runId }" data-testid="run-board-tab">
    <header v-if="runId" data-testid="run-board-head">
      <div class="board-title">
        <h1>Board</h1>
        <span class="board-context" data-testid="run-board-context">
          {{ runId }} · code · ADR-21
        </span>
      </div>
      <p class="board-note" data-testid="run-board-note">
        Columns show the live status, which agents can move through the board API. The workflow
        writes authoritative_status, which scoring and /stats read. A card is marked where the two
        diverge.
      </p>
    </header>

    <p v-if="loading" class="run-muted">Loading board tasks…</p>
    <p v-else-if="error" class="run-error">{{ error }}</p>
    <div v-else class="board-columns" data-testid="run-board-columns">
      <section
        v-for="column in columns"
        :key="column.key"
        class="board-col"
        :data-testid="`board-col-${column.key}`"
      >
        <header class="board-col-head" :data-testid="`board-col-head-${column.key}`">
          <span class="board-pip" :class="`cmp-status-pip-${column.pip}`" aria-hidden="true" />
          <span>{{ column.label }}</span>
          <span class="board-col-count" :data-testid="`board-col-count-${column.key}`">
            {{ column.cards.length }}
          </span>
        </header>

        <div class="board-cards">
          <article
            v-for="card in column.cards"
            :key="card.id"
            class="board-card"
            :data-testid="`board-task-${card.id}`"
            :data-diverged="card.diverged ? 'true' : undefined"
          >
            <div class="card-head">
              <span class="board-pip" :class="`cmp-status-pip-${column.pip}`" aria-hidden="true" />
              <span class="card-id">{{ card.id }}</span>
              <span v-if="card.diverged" class="card-tag" :data-testid="`task-diverged-${card.id}`">
                diverged
              </span>
            </div>
            <div class="card-title">{{ card.title }}</div>
            <div class="card-status" :data-testid="`task-status-${card.id}`">
              {{ card.statusLine }}
            </div>
            <div v-if="card.meta" class="card-meta" :data-testid="`task-meta-${card.id}`">
              {{ card.meta }}
            </div>

            <template v-if="taskLocks[card.id]?.locked">
              <div class="card-meta" :data-testid="`task-lock-${card.id}`">
                {{ lockText(taskLocks[card.id]) }}
              </div>
              <div v-if="canMutate" class="card-actions">
                <button
                  type="button"
                  class="card-btn card-btn-primary"
                  :disabled="lockBusyTaskId === card.id"
                  :data-testid="`task-push-${card.id}`"
                  @click="emit('push', card.id)"
                >
                  Push back
                </button>
                <button
                  type="button"
                  class="card-btn"
                  :disabled="lockBusyTaskId === card.id"
                  :data-testid="`task-release-${card.id}`"
                  @click="emit('release', card.id)"
                >
                  Release
                </button>
              </div>
            </template>
            <template v-else-if="canMutate">
              <button
                type="button"
                class="card-btn"
                :disabled="pullBlocked || lockBusyTaskId === card.id"
                :data-testid="`task-pull-${card.id}`"
                @click="emit('pull', card.id)"
              >
                Pull to local
              </button>
              <div
                v-if="pullBlocked"
                class="card-meta"
                :data-testid="`task-pull-blocked-${card.id}`"
              >
                Answer the tool escalation first.
              </div>
            </template>
          </article>

          <div
            v-if="!column.cards.length"
            class="board-empty"
            :data-testid="`board-col-empty-${column.key}`"
          >
            None
          </div>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
.board-tab {
  min-width: 0;
}

/* P:675: the chain run's tab is a page of its own that scrolls inside itself */
.board-page {
  flex: 1;
  min-height: 0;
  overflow: auto;
  padding: 28px 36px 40px;
}

.board-title {
  display: flex;
  align-items: baseline;
  gap: 14px;
  margin-bottom: 6px;
}

.board-title h1 {
  margin: 0;
  font-size: var(--text-24);
  font-weight: 600;
}

.board-context {
  font-family: var(--font-mono);
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.board-note {
  max-width: 900px;
  margin: 0 0 22px;
  font-size: var(--text-13-5);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.run-muted {
  margin: 0;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
}

.run-error {
  margin: 0;
  color: var(--status-failed);
  font-size: var(--text-sm);
}

.board-columns {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  /* the heads share one row, so a head that wraps moves every column's cards */
  grid-template-rows: auto auto;
  gap: var(--space-3);
  max-width: 1600px;
}

.board-col {
  display: grid;
  grid-row: span 2;
  grid-template-rows: subgrid;
  row-gap: var(--space-2);
  min-width: 0;
}

.board-cards {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
  min-width: 0;
}

.board-col-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
  padding: 0 4px 6px;
  font-family: var(--font-mono);
  font-size: var(--text-12-5);
  color: var(--ink-secondary);
}

.board-col-count {
  margin-left: auto;
  color: var(--ink-muted);
}

.board-pip {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
}

.board-card {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 12px 13px;
  border: 1px solid var(--line);
  border-radius: 10px;
  background: var(--ground-shell);
  overflow-wrap: anywhere;
}

.board-card[data-diverged] {
  border-color: var(--status-waiting);
}

.card-head {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}

.card-id {
  font-family: var(--font-mono);
  font-size: var(--text-12-5);
  font-weight: 600;
}

.card-tag {
  margin-left: auto;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--status-waiting);
}

.card-title {
  font-size: var(--text-md);
  line-height: 1.4;
}

.card-status {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.board-card[data-diverged] .card-status {
  color: var(--status-waiting);
}

.card-meta {
  font-size: var(--text-11-5);
  line-height: 1.45;
  color: var(--ink-muted);
}

.card-actions {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.card-btn {
  align-self: flex-start;
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.card-btn-primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.card-btn:disabled {
  cursor: default;
  opacity: 0.5;
}

.board-empty {
  padding: 12px 13px;
  border: 1px dashed var(--line);
  border-radius: 10px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
</style>
