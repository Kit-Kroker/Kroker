<script setup lang="ts">
// v14 §5.4, New graph. A graph document has no name, so the named thing this
// creates is a pipeline definition; it opens in Factory as a draft.
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import Modal from '@kroker/ui/components/modal/Modal.vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { newGraphError, startOptions } from './graphs.adapter'

const props = defineProps<{ open: boolean; pipelines: components['schemas']['Pipeline'][] }>()
const emit = defineEmits<{ close: [] }>()
const router = useRouter()

const name = ref('')
const from = ref('')
const refused = ref<string | null>(null)
const creating = ref(false)
const input = ref<HTMLInputElement | null>(null)

const options = computed(() => startOptions(props.pipelines))
const error = computed(() => newGraphError(name.value, props.pipelines))
const problem = computed(() => refused.value ?? error.value)
const ready = computed(() => !!name.value && !error.value && !creating.value)

watch(
  () => props.open,
  async (open) => {
    if (!open) return
    name.value = ''
    from.value = ''
    refused.value = null
    // After the modal has placed its own first focus.
    await nextTick()
    input.value?.focus()
  },
  { immediate: true },
)

function onName(event: Event): void {
  const target = event.target as HTMLInputElement
  target.value = target.value.toLowerCase()
  name.value = target.value
  refused.value = null
}

async function create(): Promise<void> {
  if (!ready.value) return
  creating.value = true
  try {
    const res = await controlPlane.POST('/pipelines', {
      params: { header: { 'Idempotency-Key': `pipe_${Date.now()}` } },
      body: from.value ? { name: name.value, copy_of: from.value } : { name: name.value },
    })
    if (res.error || !res.data) {
      refused.value = res.error?.detail ?? 'Could not create the graph.'
      return
    }
    emit('close')
    await router.push({ path: '/factory', query: { tab: 'pipeline', pipeline: res.data.id } })
  } catch {
    refused.value = 'Could not create the graph.'
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <Modal :open="open" title="New graph" data-testid="new-graph-modal" @close="emit('close')">
    <label class="field">
      <span class="label">Name</span>
      <input
        ref="input"
        class="name"
        data-testid="new-graph-name"
        :value="name"
        :aria-invalid="!!problem"
        placeholder="e.g. hotfix"
        autocomplete="off"
        spellcheck="false"
        @input="onName"
        @keydown.enter.prevent="create"
      />
      <span
        class="note"
        :class="{ 'is-error': problem }"
        data-testid="new-graph-note"
        aria-live="polite"
        >{{ problem ?? 'The name the pipeline picker shows.' }}</span
      >
    </label>

    <div class="field">
      <span class="label">Start from</span>
      <div class="options">
        <button
          v-for="o in options"
          :key="o.id"
          type="button"
          class="option"
          data-testid="new-graph-from"
          :data-key="o.id || 'blank'"
          :aria-pressed="from === o.id"
          @click="from = o.id"
        >
          <span class="radio" aria-hidden="true"></span>
          <span class="text">
            <span class="option-name">{{ o.name }}</span>
            <span class="meta">{{ o.meta }}</span>
          </span>
        </button>
      </div>
    </div>

    <template #footer>
      <span class="foot-note">Opens in Factory as a draft. Runs can use it after Publish.</span>
      <button type="button" class="cancel" data-testid="new-graph-cancel" @click="emit('close')">
        Cancel
      </button>
      <button
        type="button"
        class="create"
        data-testid="new-graph-create"
        :disabled="!ready"
        @click="create"
      >
        Create graph
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}
.label {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.name {
  width: 100%;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: var(--font-mono);
  font-size: var(--text-14);
}
.name[aria-invalid='true'] {
  border-color: var(--status-failed);
}
.note {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.note.is-error {
  color: var(--status-failed);
}
.options {
  display: flex;
  flex-direction: column;
  gap: 5px;
  max-height: 280px;
  overflow: auto;
}
.option {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 9px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: transparent;
  color: var(--ink-primary);
  text-align: left;
  cursor: pointer;
}
.option[aria-pressed='true'] {
  border-color: var(--ink-secondary);
  background: var(--ground-shell);
}
.radio {
  flex: none;
  width: 14px;
  height: 14px;
  border: 1.5px solid var(--ink-muted);
  border-radius: var(--radius-round);
}
.option[aria-pressed='true'] .radio {
  border: 4px solid var(--ink-primary);
}
.text {
  display: flex;
  flex-direction: column;
  gap: 1px;
  min-width: 0;
}
.option-name {
  font-family: var(--font-mono);
  font-size: var(--text-md);
  font-weight: 500;
}
.meta {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.foot-note {
  flex: 1;
  align-self: center;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.cancel,
.create {
  padding: 8px 14px;
  border-radius: var(--radius-7);
  font-size: var(--text-md);
  cursor: pointer;
}
.cancel {
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-weight: 500;
}
.create {
  border: 1px solid var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}
.create:disabled {
  border-color: var(--line);
  background: var(--ground-raised);
  color: var(--ink-muted);
  cursor: not-allowed;
}
.option:focus-visible,
.cancel:focus-visible,
.create:focus-visible,
.name:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}
</style>
