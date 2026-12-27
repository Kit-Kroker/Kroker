<script setup lang="ts">
// The conversation side of the builder (v14 §10.3).
import { nextTick, onMounted, ref, watch } from 'vue'
import type { Message } from './useBuilder'

const props = defineProps<{ messages: Message[] }>()
const emit = defineEmits<{ say: [text: string] }>()

const text = ref('')
const input = ref<HTMLTextAreaElement | null>(null)
const log = ref<HTMLElement | null>(null)

function send(): void {
  if (!text.value.trim()) return
  emit('say', text.value)
  text.value = ''
}

function onEnter(event: KeyboardEvent): void {
  if (event.shiftKey || event.isComposing) return
  event.preventDefault()
  send()
}

watch(
  () => props.messages.length,
  async () => {
    await nextTick()
    if (log.value) log.value.scrollTop = log.value.scrollHeight
  },
)

onMounted(() => input.value?.focus())
</script>

<template>
  <section class="chat" data-testid="builder-chat">
    <div ref="log" class="log" aria-live="polite">
      <template v-for="(message, i) in messages" :key="i">
        <div
          data-testid="builder-msg"
          :class="message.who === 'kroker' ? 'is-kroker' : 'is-person'"
        >
          <div class="text">{{ message.text }}</div>
        </div>
        <div v-if="message.chips.length" class="chips">
          <button
            v-for="chip in message.chips"
            :key="chip"
            type="button"
            class="chip"
            data-testid="builder-chip"
            @click="emit('say', chip)"
          >
            {{ chip }}
          </button>
        </div>
      </template>
    </div>
    <div class="composer">
      <textarea
        ref="input"
        v-model="text"
        rows="2"
        class="input"
        data-testid="builder-input"
        aria-label="Describe the job"
        placeholder="Describe the job, or tell Kroker what to change: “use Opus”, “also read Sentry”…"
        @keydown.enter="onEnter"
      ></textarea>
      <button type="button" class="send" data-testid="builder-send" aria-label="Send" @click="send">
        ↑
      </button>
    </div>
  </section>
</template>

<style scoped>
.chat {
  display: flex;
  flex-direction: column;
  width: 100%;
  max-width: 680px;
  min-height: 0;
  margin: 0 auto;
}
.log {
  flex: 1;
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
  overflow-y: auto;
  padding: 24px 24px 16px;
}
.is-kroker {
  display: flex;
  align-items: flex-start;
  gap: 10px;
}
.is-kroker::before {
  content: 'K';
  flex: none;
  display: grid;
  place-items: center;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-7);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-size: var(--text-sm);
  font-weight: 700;
}
.text {
  min-width: 0;
  font-size: var(--text-md);
  line-height: 1.6;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}
.chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
  margin-top: -6px;
  padding-left: 36px;
}
.chip {
  padding: 6px 11px;
  border: 1px solid var(--line-strong);
  border-radius: 16px;
  background: var(--ground-shell);
  color: var(--ink-primary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.is-person {
  align-self: flex-end;
  max-width: 80%;
  padding: 9px 13px;
  border-radius: var(--radius-lg);
  background: var(--ground-raised);
}
.is-person .text {
  line-height: 1.5;
}
.composer {
  display: flex;
  align-items: flex-end;
  gap: 8px;
  margin: 0 24px 20px;
  padding: 10px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-lg);
  background: var(--ground-shell);
}
.composer:focus-within {
  border-color: var(--ink-secondary);
}
.input {
  outline: none;
  flex: 1;
  resize: none;
  border: 0;
  background: transparent;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-md);
}
.send {
  flex: none;
  width: 32px;
  height: 32px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--ink-primary);
  cursor: pointer;
}
</style>
