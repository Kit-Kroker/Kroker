<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

// T1503 (v14 §2.2; P:805-816): the thread's composer. It owns the text and
// says what was typed; the parent validates, sends and calls clear().

const props = defineProps<{
  sending: boolean
  error: string | null
  /** Take the focus on appearing: the dock was opened to type here. */
  takeFocus?: boolean
}>()

const emit = defineEmits<{
  send: [text: string]
  empty: []
}>()

const input = ref<HTMLTextAreaElement | null>(null)
const text = ref('')
const ready = computed(() => text.value.trim().length > 0)

onMounted(() => {
  if (props.takeFocus) input.value?.focus()
})

function submit(): void {
  if (!ready.value) {
    emit('empty')
    return
  }
  emit('send', text.value)
}

function onEnter(e: KeyboardEvent): void {
  if (e.shiftKey) return
  e.preventDefault()
  submit()
}

defineExpose({
  clear(): void {
    text.value = ''
    if (input.value) input.value.value = ''
  },
})
</script>

<template>
  <form class="composer" data-testid="chat-composer" @submit.prevent="submit">
    <div class="box">
      <textarea
        ref="input"
        v-model="text"
        class="input"
        data-testid="chat-composer-input"
        aria-label="Message"
        rows="2"
        placeholder="Ask Kroker, or describe the work to start a run…"
        @keydown.enter="onEnter"
      ></textarea>
      <button
        type="button"
        class="send"
        :class="{ ready }"
        data-testid="chat-composer-send"
        aria-label="Send"
        :disabled="sending"
        @click="submit"
      >
        ↑
      </button>
    </div>
    <p v-if="error" class="error" data-testid="chat-composer-error">{{ error }}</p>
    <div class="hint" data-testid="chat-composer-hint">Kroker proposes, you confirm.</div>
  </form>
</template>

<style scoped>
.composer {
  flex: none;
  padding: 8px 24px 18px;
}

.box {
  display: flex;
  align-items: flex-end;
  gap: var(--space-2);
  padding: 8px 8px 8px 14px;
  border-radius: var(--radius-14);
  border: 1px solid var(--line-strong);
  background: var(--ground-raised);
}

.box:focus-within {
  border-color: var(--ink-secondary);
}

.input {
  flex: 1;
  min-height: 44px;
  max-height: 140px;
  padding: 4px 0;
  border: none;
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
  line-height: 1.5;
  resize: none;
  outline: none;
}

.send {
  flex: none;
  cursor: pointer;
  width: 34px;
  height: 34px;
  border-radius: var(--radius-round);
  border: none;
  background: var(--line-strong);
  color: var(--ink-muted);
  font-size: var(--text-lg);
  font-weight: 700;
  line-height: 1;
}

.send.ready {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.error {
  margin: 6px 0 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.hint {
  margin-top: 6px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
