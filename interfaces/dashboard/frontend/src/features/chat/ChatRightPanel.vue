<script setup lang="ts">
import { PrincipalAvatar } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'

type Thread = components['schemas']['Thread']
type Run = components['schemas']['Run']
type Person = components['schemas']['Person']
type Principal = components['schemas']['Principal']

defineProps<{
  thread: Thread
  run: Run | null
  canWriteChat: boolean
  showAddPerson: boolean
  availablePeople: Person[]
}>()

const emit = defineEmits<{
  'open-graph': []
  'toggle-add-person': []
  'add-participant': [userId: string]
  'remove-participant': [userId: string]
  'set-visibility': [visibility: 'project' | 'participants_only']
}>()

function avatarKind(principal: Principal | null): 'person' | 'agent' | 'kroker' {
  if (!principal) return 'kroker'
  if (principal.kind === 'kroker') return 'kroker'
  if (principal.kind === 'agent_session') return 'agent'
  return 'person'
}

function principalName(principal: Principal | null): string {
  if (!principal) return 'System'
  return principal.display_name ?? principal.id
}

function formatCost(cost: number | null): string {
  if (cost === null) return 'unpriced'
  return `$${cost.toFixed(2)}`
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m`
  const hrs = Math.floor(mins / 60)
  return `${hrs}h ${mins % 60}m`
}
</script>

<template>
  <aside class="chat-right-panel" data-testid="chat-right-panel">
    <section class="panel-section" data-testid="chat-panel-run">
      <h2 class="panel-heading">Run</h2>
      <template v-if="run">
        <dl class="run-meta-list">
          <div>
            <dt>Run</dt>
            <dd class="mono">{{ run.id }}</dd>
          </div>
          <div>
            <dt>Status</dt>
            <dd>{{ run.outcome }}</dd>
          </div>
          <div>
            <dt>Where</dt>
            <dd>{{ run.where.join(', ') || '—' }}</dd>
          </div>
          <div>
            <dt>Spend</dt>
            <dd>{{ formatCost(run.cost_usd) }}</dd>
          </div>
          <div>
            <dt>Elapsed</dt>
            <dd>{{ formatElapsed(run.elapsed_s) }}</dd>
          </div>
          <div>
            <dt>Graph</dt>
            <dd>{{ run.graph_name ?? '—' }}</dd>
          </div>
        </dl>
        <button
          type="button"
          class="btn-secondary"
          data-testid="chat-open-graph"
          @click="emit('open-graph')"
        >
          Open graph →
        </button>
      </template>
      <p v-else class="chat-muted" data-testid="chat-no-run">
        No run yet. Describe the work and Kroker proposes one; you confirm before it starts.
      </p>
    </section>

    <section class="panel-section" data-testid="chat-panel-people">
      <div class="panel-head-row">
        <h2 class="panel-heading">People</h2>
        <button
          v-if="canWriteChat"
          type="button"
          class="btn-secondary"
          data-testid="chat-add-person-btn"
          @click="emit('toggle-add-person')"
        >
          + Add
        </button>
      </div>
      <ul class="people-list">
        <li
          v-for="p in thread.participants"
          :key="p.person.id"
          class="person-row"
          data-testid="chat-participant"
        >
          <PrincipalAvatar :kind="avatarKind(p.person)" :name="principalName(p.person)" />
          <button
            v-if="canWriteChat && thread.participants.length > 1"
            type="button"
            class="btn-ghost"
            :data-testid="`chat-remove-${p.person.id}`"
            @click="emit('remove-participant', p.person.id)"
          >
            Remove
          </button>
        </li>
      </ul>
      <div v-if="showAddPerson && availablePeople.length > 0" class="add-person-list">
        <button
          v-for="person in availablePeople"
          :key="person.id"
          type="button"
          class="btn-secondary"
          :data-testid="`chat-add-option-${person.id}`"
          @click="emit('add-participant', person.id)"
        >
          + {{ person.display_name }}
        </button>
      </div>
    </section>

    <section class="panel-section" data-testid="chat-panel-visibility">
      <h2 class="panel-heading">Who can see this chat</h2>
      <div class="visibility-options">
        <button
          type="button"
          class="vis-btn"
          :class="{ active: thread.visibility === 'project' }"
          :disabled="!canWriteChat"
          data-testid="chat-vis-project"
          @click="emit('set-visibility', 'project')"
        >
          Project
        </button>
        <button
          type="button"
          class="vis-btn"
          :class="{ active: thread.visibility === 'participants_only' }"
          :disabled="!canWriteChat"
          data-testid="chat-vis-participants"
          @click="emit('set-visibility', 'participants_only')"
        >
          Only people here
        </button>
      </div>
    </section>
  </aside>
</template>

<style scoped>
.chat-right-panel {
  border-left: 1px solid var(--line);
  padding-left: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  overflow-y: auto;
}

.panel-section {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.panel-head-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.panel-heading {
  margin: 0;
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--ink-secondary);
}

.run-meta-list {
  margin: 0;
  display: grid;
  gap: var(--space-1);
}

.run-meta-list > div {
  display: flex;
  justify-content: space-between;
  font-size: var(--text-xs);
}

.run-meta-list dt {
  color: var(--ink-secondary);
}

.run-meta-list dd {
  margin: 0;
  color: var(--ink-primary);
}

.mono {
  font-family: var(--font-mono);
}

.chat-muted {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
  margin: 0;
}

.people-list {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.person-row {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.add-person-list {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-1);
}

.visibility-options {
  display: flex;
  gap: var(--space-2);
}

.vis-btn,
.btn-secondary,
.btn-ghost {
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  font-size: var(--text-xs);
  cursor: pointer;
  border: 1px solid var(--line);
}

.vis-btn {
  background: var(--ground-raised);
  color: var(--ink-secondary);
}

.vis-btn.active {
  border-color: var(--accent);
  color: var(--ink-primary);
}

.btn-secondary {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.btn-ghost {
  background: transparent;
  border-color: transparent;
  color: var(--ink-secondary);
}
</style>
