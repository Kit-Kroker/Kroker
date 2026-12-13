<script setup lang="ts">
import { ref } from 'vue'
import type { components as DataPlaneComponents } from '../../api/generated/data-plane/schema'
import { decodeClassB } from '../../shared/classB'

type SessionEvent = DataPlaneComponents['schemas']['SessionEvent']

defineProps<{
  sessionId: string
  sessionEvents: SessionEvent[]
  sessionError: string | null
  canMutate: boolean
  steering: boolean
  steerStatus: string | null
  steerError: string | null
}>()

const emit = defineEmits<{
  'open-board': []
  steer: [text: string]
}>()

const steerInput = ref('')

function formatEventSummary(ev: SessionEvent): string {
  const p = ev.payload as Record<string, unknown>
  const parts: string[] = []
  if (typeof p.tool === 'string') parts.push(p.tool)
  if (typeof p.target === 'string') parts.push(p.target)
  if (typeof p.text === 'string') parts.push(decodeClassB(p.text))
  return parts.join(' · ') || JSON.stringify(p)
}

function submitSteer(): void {
  emit('steer', steerInput.value)
  if (steerInput.value.trim()) {
    steerInput.value = ''
  }
}
</script>

<template>
  <section class="live-session" data-testid="run-live-session">
    <div class="section-head">
      <h2 class="section-heading">Live session ({{ sessionId }})</h2>
      <button
        type="button"
        class="btn-secondary"
        data-testid="run-open-board-btn"
        @click="emit('open-board')"
      >
        Board →
      </button>
    </div>

    <p v-if="sessionError" class="run-error">{{ sessionError }}</p>
    <p v-else-if="sessionEvents.length === 0" class="run-muted">No session events recorded yet.</p>
    <ul v-else class="session-events" data-testid="session-events-list">
      <li
        v-for="(ev, idx) in sessionEvents"
        :key="idx"
        class="session-event"
        :class="`ev-${ev.type}`"
        data-testid="session-event"
      >
        <span class="ev-type mono">{{ ev.type }}</span>
        <span class="ev-turn">T{{ ev.turn }}</span>
        <span class="ev-summary">{{ formatEventSummary(ev) }}</span>
      </li>
    </ul>

    <form
      v-if="canMutate"
      class="steer-form"
      data-testid="run-steer-form"
      @submit.prevent="submitSteer"
    >
      <label class="steer-label" for="steer-input">Steer session</label>
      <div class="steer-row">
        <input
          id="steer-input"
          v-model="steerInput"
          type="text"
          class="steer-input"
          placeholder="Send guidance to the running agent…"
          data-testid="run-steer-input"
        />
        <button
          type="submit"
          class="btn-primary"
          data-testid="run-steer-submit"
          :disabled="steering"
        >
          Steer
        </button>
      </div>
      <p class="steer-help" data-testid="run-steer-help">
        {{ steerStatus ?? 'Delivered as a user turn at the next tool boundary.' }}
      </p>
      <p v-if="steerError" class="run-error" data-testid="run-steer-error">
        {{ steerError }}
      </p>
    </form>
  </section>
</template>

<style scoped>
.live-session {
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.section-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-2);
}

.section-heading {
  margin: 0;
  font-size: var(--text-xs);
  text-transform: uppercase;
  letter-spacing: 0.05em;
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

.session-events {
  list-style: none;
  margin: 0;
  padding: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.session-event {
  display: flex;
  gap: var(--space-2);
  font-size: var(--text-xs);
  padding: var(--space-1) var(--space-2);
  border-radius: var(--radius-sm);
  background: var(--ground-shell);
}

.ev-type,
.ev-turn {
  color: var(--ink-secondary);
}

.ev-summary {
  color: var(--ink-primary);
}

.steer-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.steer-label,
.steer-help {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.steer-row {
  display: flex;
  gap: var(--space-2);
}

.steer-input {
  flex: 1;
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-shell);
  color: var(--ink-primary);
  font-size: var(--text-sm);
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
