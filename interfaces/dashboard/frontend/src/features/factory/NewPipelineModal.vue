<script setup lang="ts">
import { Modal } from '@kroker/ui'
import { ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { idempotencyKey } from '../../shared/idempotency'
import { pipelineLabel } from './factory.adapter'

type Pipeline = components['schemas']['Pipeline']

defineProps<{ pipelines: Pipeline[] }>()
const emit = defineEmits<{ created: [pipeline: Pipeline]; close: [] }>()

const name = ref('')
const copyOf = ref('')
const error = ref<string | null>(null)
const creating = ref(false)

async function create(): Promise<void> {
  if (creating.value) return
  const chosen = name.value.trim()
  if (!/^[a-z0-9-]+$/.test(chosen)) {
    error.value = 'Use lowercase letters, digits, and hyphens only.'
    return
  }
  error.value = null
  creating.value = true
  try {
    const res = await controlPlane.POST('/pipelines', {
      params: { header: { 'Idempotency-Key': idempotencyKey('pipe') } },
      body: copyOf.value ? { name: chosen, copy_of: copyOf.value } : { name: chosen },
    })
    if (res.response.ok && res.data) emit('created', res.data)
    else error.value = res.error?.detail ?? 'Could not create pipeline'
  } catch {
    error.value = 'Could not create pipeline'
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <Modal open title="New pipeline" data-testid="new-pipeline-modal" @close="$emit('close')">
    <label class="field">
      Name (lowercase, digits, hyphens)
      <input
        v-model="name"
        type="text"
        class="input"
        data-testid="new-pipeline-name"
        @keydown.enter.prevent="create"
      />
    </label>
    <label class="field">
      Copy of (optional)
      <select v-model="copyOf" class="input">
        <option value="">Blank pipeline</option>
        <option v-for="p in pipelines" :key="p.id" :value="p.id">
          {{ pipelineLabel(p.name) }}
        </option>
      </select>
    </label>
    <p v-if="error" class="err" data-testid="new-pipeline-error">{{ error }}</p>
    <template #footer>
      <button type="button" class="btn" @click="$emit('close')">Cancel</button>
      <button
        type="button"
        class="btn is-primary"
        :disabled="creating"
        data-testid="create-pipeline-submit"
        @click="create"
      >
        Create draft
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.field {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.input {
  padding: 6px 9px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font: inherit;
}

.btn {
  padding: 6px 12px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.btn.is-primary {
  border-color: transparent;
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}

.err {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--status-failed);
}
</style>
