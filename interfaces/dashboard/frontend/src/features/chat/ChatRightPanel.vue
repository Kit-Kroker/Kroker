<script setup lang="ts">
import { computed } from 'vue'
import { Stat, StatusTag } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { markKind, markName, markText } from './principalMark'

// T1505 (v14 §2.2; P:819-858): the chat's right panel. The run and what it
// has spent, the people in the chat, and who else may read it. The wire
// gives the run no agent arm and the chat no task, so the panel shows the
// graph fact alone and no pull block (CR-FE-05).

type Thread = components['schemas']['Thread']
type Run = components['schemas']['Run']
type Person = components['schemas']['Person']
type Principal = components['schemas']['Principal']

const props = withDefaults(
  defineProps<{
    thread: Thread
    run: Run | null
    canWriteChat: boolean
    showAddPerson: boolean
    availablePeople: Person[]
    /** Everyone in the project; a participant's role is read from it. */
    people?: Person[]
  }>(),
  { people: () => [] },
)

const emit = defineEmits<{
  'open-graph': []
  'toggle-add-person': []
  'add-participant': [userId: string]
  'remove-participant': [userId: string]
  'set-visibility': [visibility: 'project' | 'participants_only']
}>()

const DASH = '—'

function formatCost(cost: number | null): string {
  return cost === null ? 'unpriced' : `$${cost.toFixed(2)}`
}

function formatElapsed(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m`
  const hrs = Math.floor(mins / 60)
  return `${hrs}h ${mins % 60}m`
}

const where = computed(() => props.run?.where.join(', ') || DASH)
const isRunning = computed(() => props.run?.outcome === 'running')

// A person's role in this chat's project, when the people list holds them.
function roleOf(principal: Principal): string | null {
  if (principal.kind !== 'person') return null
  return (
    props.people
      .find((person) => person.id === principal.id)
      ?.projects.find((entry) => entry.project.id === props.thread.project_id)?.role ?? null
  )
}

const rows = computed(() =>
  props.thread.participants.map(({ person }) => ({ person, role: roleOf(person) })),
)
</script>

<template>
  <aside class="chat-right-panel" data-testid="chat-right-panel">
    <section class="block is-run" data-testid="chat-panel-run">
      <template v-if="run">
        <div class="run-head">
          <span class="run-label">Run</span>
          <span class="run-id" data-testid="chat-run-id">{{ run.id }}</span>
          <span class="grow"></span>
          <StatusTag :kind="run.outcome" :pulsing="isRunning" data-testid="chat-run-status" />
        </div>
        <div class="run-where" data-testid="chat-run-where">{{ where }}</div>
        <div class="tiles">
          <div class="tile" data-testid="chat-run-tile">
            <Stat label="Spend" :value="formatCost(run.cost_usd)" />
          </div>
          <div class="tile" data-testid="chat-run-tile">
            <Stat label="Elapsed" :value="formatElapsed(run.elapsed_s)" />
          </div>
        </div>
        <div class="facts">
          <div class="fact" data-testid="chat-run-fact">
            <span class="fact-key">graph</span>
            <span class="fact-value" :title="run.graph_name ?? undefined">{{
              run.graph_name ?? DASH
            }}</span>
          </div>
        </div>
        <button
          type="button"
          class="open-graph"
          data-testid="chat-open-graph"
          @click="emit('open-graph')"
        >
          Open graph →
        </button>
      </template>
      <p v-else class="no-run" data-testid="chat-no-run">
        No run yet. Describe the work and Kroker proposes one; you confirm before it starts.
      </p>
    </section>

    <section class="block" data-testid="chat-panel-people">
      <div class="block-head">
        <h2 class="block-title">People</h2>
        <span class="grow"></span>
        <button
          v-if="canWriteChat"
          type="button"
          class="add-btn"
          data-testid="chat-add-person-btn"
          @click="emit('toggle-add-person')"
        >
          + Add
        </button>
      </div>
      <ul class="people">
        <li v-for="row in rows" :key="row.person.id" class="person" data-testid="chat-participant">
          <span
            class="mark"
            :class="`mark-${markKind(row.person)}`"
            aria-hidden="true"
            data-testid="chat-person-mark"
            >{{ markText(row.person) }}</span
          >
          <span class="person-name">{{ markName(row.person) }}</span>
          <span v-if="row.role" class="person-role" data-testid="chat-participant-role">{{
            row.role
          }}</span>
          <button
            v-if="canWriteChat && thread.participants.length > 1"
            type="button"
            class="remove-btn"
            :data-testid="`chat-remove-${row.person.id}`"
            @click="emit('remove-participant', row.person.id)"
          >
            Remove
          </button>
        </li>
      </ul>
      <div v-if="showAddPerson && availablePeople.length > 0" class="add-options">
        <button
          v-for="person in availablePeople"
          :key="person.id"
          type="button"
          class="add-option"
          :data-testid="`chat-add-option-${person.id}`"
          @click="emit('add-participant', person.id)"
        >
          + {{ person.display_name }}
        </button>
      </div>
    </section>

    <section class="block" data-testid="chat-panel-visibility">
      <h2 class="block-title">Who can see this chat</h2>
      <div class="vis" role="group" aria-label="Who can see this chat">
        <button
          type="button"
          class="vis-btn"
          :class="{ 'is-active': thread.visibility === 'project' }"
          :disabled="!canWriteChat"
          data-testid="chat-vis-project"
          @click="emit('set-visibility', 'project')"
        >
          Project
        </button>
        <button
          type="button"
          class="vis-btn"
          :class="{ 'is-active': thread.visibility === 'participants_only' }"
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
  box-sizing: border-box;
  width: 340px;
  background: var(--ground-shell);
  border-left: 1px solid var(--line);
  overflow: auto;
  padding: 22px 20px 32px;
  display: flex;
  flex-direction: column;
  gap: 22px;
  color: var(--ink-primary);
}

.block {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.block.is-run {
  gap: 12px;
}

.block-head {
  display: flex;
  align-items: baseline;
}

.block-title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
}

.grow {
  flex: 1;
}

.run-head {
  display: flex;
  align-items: center;
  gap: 8px;
}

.run-label {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.run-id {
  font-family: var(--font-mono);
  font-size: var(--text-md);
  font-weight: 600;
}

.run-where {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
  line-height: 1.5;
}

.tiles {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 8px;
}

.tile {
  padding: 9px 11px;
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  border: 1px solid var(--line);
}

.facts {
  display: flex;
  flex-direction: column;
  gap: 4px;
  font-size: var(--text-sm);
}

.fact {
  display: grid;
  grid-template-columns: 52px minmax(0, 1fr);
  gap: 4px 8px;
}

.fact-key {
  color: var(--ink-muted);
}

.fact-value {
  font-family: var(--font-mono);
  color: var(--ink-secondary);
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.open-graph {
  cursor: pointer;
  padding: 8px 12px;
  border-radius: var(--radius-md);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
  text-align: left;
}

.no-run {
  margin: 0;
  font-size: var(--text-md);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.people {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.person {
  display: flex;
  align-items: center;
  gap: 10px;
}

.mark {
  flex: none;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-md);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-10);
  font-weight: 600;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  color: var(--ink-primary);
}

.mark-agent {
  border-style: dashed;
  color: var(--ink-secondary);
  font-family: var(--font-mono);
}

.mark-kroker {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
  font-family: var(--font-mono);
}

.person-name {
  flex: 1;
  min-width: 0;
  font-size: var(--text-md);
  overflow-wrap: anywhere;
}

.person-role {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.remove-btn,
.add-btn {
  cursor: pointer;
  padding: 0;
  border: none;
  background: none;
  font-family: inherit;
}

.remove-btn {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.add-btn {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.add-options {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.add-option {
  cursor: pointer;
  padding: 4px 8px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-sm);
  text-align: left;
}

.vis {
  display: flex;
  padding: 3px;
  gap: 2px;
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  border: 1px solid var(--line);
}

.vis-btn {
  flex: 1;
  cursor: pointer;
  padding: 5px 8px;
  border: none;
  border-radius: var(--radius-6);
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-sm);
}

.vis-btn.is-active {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.vis-btn:disabled {
  cursor: not-allowed;
}
</style>
