<script setup lang="ts">
import type { components } from '../../api/generated/control-plane/schema'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { decodeClassB } from '../../shared/classB'

type TaskLock = components['schemas']['TaskLock']
type BoardTask = DataPlaneComponents['schemas']['Task']

defineProps<{
  loading: boolean
  error: string | null
  tasks: BoardTask[]
  taskLocks: Record<string, TaskLock>
  lockBusyTaskId: string | null
  canMutate: boolean
}>()

const emit = defineEmits<{
  pull: [taskId: string]
  push: [taskId: string]
  release: [taskId: string]
}>()

const BOARD_COLUMNS: { key: BoardTask['status']; label: string }[] = [
  { key: 'open', label: 'Open' },
  { key: 'claimed', label: 'Claimed' },
  { key: 'evidence_posted', label: 'Evidence posted' },
  { key: 'verified', label: 'Verified by Kroker' },
  { key: 'rejected', label: 'Rejected by Kroker' },
]
</script>

<template>
  <div class="board-tab" data-testid="run-board-tab">
    <p v-if="loading" class="run-muted">Loading board tasks…</p>
    <p v-else-if="error" class="run-error">{{ error }}</p>
    <div v-else class="board-columns" data-testid="run-board-columns">
      <section
        v-for="col in BOARD_COLUMNS"
        :key="col.key"
        class="board-col"
        :data-testid="`board-col-${col.key}`"
      >
        <header class="board-col-head">
          <span>{{ col.label }}</span>
          <span class="board-col-count">
            {{ tasks.filter((t) => t.status === col.key).length }}
          </span>
        </header>
        <div
          v-for="task in tasks.filter((t) => t.status === col.key)"
          :key="task.id"
          class="board-task-card"
          :data-testid="`board-task-${task.id}`"
        >
          <div class="task-head">
            <span class="mono task-id">{{ task.id }}</span>
            <span
              v-if="task.diverged"
              class="diverged-badge"
              :data-testid="`task-diverged-${task.id}`"
            >
              Diverged
            </span>
          </div>
          <div class="task-title">{{ decodeClassB(task.title) }}</div>
          <div v-if="task.claim" class="task-claim">Claimed by {{ task.claim.claimer }}</div>

          <div v-if="taskLocks[task.id]?.locked" class="task-lock-box">
            <div class="lock-meta">
              Locked · {{ taskLocks[task.id].branch }} · lock expires in 8h
            </div>
            <div v-if="canMutate" class="task-actions">
              <button
                type="button"
                class="btn-primary"
                :disabled="lockBusyTaskId === task.id"
                :data-testid="`task-push-${task.id}`"
                @click="emit('push', task.id)"
              >
                Push back
              </button>
              <button
                type="button"
                class="btn-secondary"
                :disabled="lockBusyTaskId === task.id"
                :data-testid="`task-release-${task.id}`"
                @click="emit('release', task.id)"
              >
                Release
              </button>
            </div>
          </div>
          <button
            v-else-if="canMutate"
            type="button"
            class="btn-secondary"
            :disabled="lockBusyTaskId === task.id"
            :data-testid="`task-pull-${task.id}`"
            @click="emit('pull', task.id)"
          >
            Pull to local
          </button>
        </div>
      </section>
    </div>
  </div>
</template>

<style scoped>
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
  grid-template-columns: repeat(5, minmax(180px, 1fr));
  gap: var(--space-3);
  overflow-x: auto;
}

.board-col {
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.board-col-head {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
  font-weight: 600;
  color: var(--ink-primary);
}

.board-col-count {
  color: var(--ink-secondary);
}

.board-task-card {
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-shell);
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.task-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.task-id,
.task-claim,
.lock-meta {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.task-title {
  font-size: var(--text-xs);
  color: var(--ink-primary);
}

.diverged-badge {
  font-size: var(--text-xs);
  color: var(--status-waiting);
}

.task-actions {
  display: flex;
  gap: var(--space-1);
  margin-top: var(--space-1);
}

.mono {
  font-family: var(--font-mono);
}

.btn-primary,
.btn-secondary {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  cursor: pointer;
  border: 1px solid var(--line);
}

.btn-primary {
  background: var(--accent);
  color: var(--ink-on-accent);
  border-color: var(--accent);
}

.btn-secondary {
  background: var(--ground-raised);
  color: var(--ink-primary);
}
</style>
