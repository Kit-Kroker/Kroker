<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import type { components } from '../../../api/generated/control-plane/schema'

type Slot = components['schemas']['SwarmRun']['roster'][number]

const props = defineProps<{
  roster: Slot[]
  sending: boolean
  status: string | null
  error: string | null
  /** A new value drops the typed text and the chosen agent. */
  resetKey: string
}>()
const emit = defineEmits<{ send: [body: { text: string; agent?: string }] }>()

const text = ref('')
const target = ref('')
// A revoked session can receive nothing, so it is not offered.
const agents = computed(() => props.roster.filter((slot) => slot.active))

watch(
  () => props.resetKey,
  () => {
    text.value = ''
    target.value = ''
  },
)
watch(
  () => props.status,
  (status) => {
    if (status) text.value = ''
  },
)
watch(agents, (list) => {
  if (target.value && !list.some((slot) => slot.session_id === target.value)) target.value = ''
})

function send(): void {
  const trimmed = text.value.trim()
  if (!trimmed || props.sending) return
  emit('send', target.value ? { text: trimmed, agent: target.value } : { text: trimmed })
}
</script>

<template>
  <section class="steer" data-testid="swarm-steer">
    <h2 class="title">Steer</h2>
    <div class="chips" data-testid="swarm-steer-target">
      <button
        type="button"
        class="chip"
        :aria-pressed="target === ''"
        data-testid="swarm-steer-to-all"
        @click="target = ''"
      >
        Whole swarm
      </button>
      <button
        v-for="slot in agents"
        :key="slot.session_id"
        type="button"
        class="chip"
        :title="slot.session_id"
        :aria-pressed="target === slot.session_id"
        :data-testid="`swarm-steer-to-${slot.session_id}`"
        @click="target = slot.session_id"
      >
        {{ slot.agent }}
      </button>
    </div>
    <form class="form" @submit.prevent="send">
      <input
        v-model="text"
        class="input"
        aria-label="Guidance"
        placeholder="Guidance for the swarm or one agent…"
        data-testid="swarm-steer-input"
      />
      <button
        type="submit"
        class="send"
        :disabled="sending || !text.trim()"
        data-testid="swarm-steer-submit"
      >
        {{ sending ? 'Sending…' : 'Send' }}
      </button>
    </form>
    <p v-if="error" class="error">{{ error }}</p>
    <p v-if="status" class="status" data-testid="swarm-steer-status">{{ status }}</p>
    <p class="fine">
      Delivered at the agent’s next claim. Guidance never changes a verified status.
    </p>
  </section>
</template>

<style scoped>
.steer {
  flex: none;
  display: flex;
  flex-direction: column;
  gap: 7px;
  padding: 10px 14px 14px;
  border-top: 1px solid var(--line);
}

.title {
  margin: 0;
  font-size: var(--text-sm);
  font-weight: 600;
}

.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.chip {
  padding: 3px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-muted);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}

.chip[aria-pressed='true'] {
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.form {
  display: flex;
  gap: 6px;
}

.input {
  flex: 1;
  min-width: 0;
  padding: 7px 10px;
  border: 1px solid var(--line);
  border-radius: var(--radius-7);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
}

.send {
  padding: 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.send:disabled {
  color: var(--ink-muted);
  cursor: default;
}

.fine,
.status,
.error {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.status {
  color: var(--status-done);
}

.error {
  color: var(--status-failed);
}
</style>
