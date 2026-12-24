<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'

const props = defineProps<{
  rules: components['schemas']['LabRules'] | null
  viewingAsAgent: boolean
}>()

const emit = defineEmits<{ published: [] }>()

const auth = useAuthStore()
const ui = useUiStore()

const open = ref(false)
const loaded = ref(false)
const text = ref('')
const saved = ref('')
const etag = ref('')
const error = ref('')
const saving = ref(false)
const publishing = ref(false)

const mayEdit = computed(() => auth.canJudge && auth.isCompanyOwner && !props.viewingAsAgent)
const entries = computed(() => Object.entries(props.rules?.document ?? {}))

async function loadDraft(): Promise<void> {
  try {
    const { data } = await controlPlane.GET('/lab/rules/draft')
    if (data) {
      text.value = saved.value = data.text
      etag.value = data.etag
      loaded.value = true
      return
    }
  } catch {
    // Falls through to the same line as a refusal.
  }
  loaded.value = false
  error.value = 'Could not load the draft'
}

function edit(): void {
  if (open.value) return
  open.value = true
  loaded.value = false
  error.value = ''
  void loadDraft()
}

async function save(): Promise<void> {
  if (saving.value || publishing.value) return
  saving.value = true
  error.value = ''
  const sent = text.value
  try {
    const {
      data,
      response,
      error: problem,
    } = await controlPlane.PATCH('/lab/rules/draft', {
      params: { header: { 'If-Match': etag.value } },
      body: { text: sent },
    })
    if (data) {
      // The textarea keeps what was typed while the save was in flight.
      saved.value = sent
      etag.value = data.etag
      ui.toast('Lab rules draft saved', 'done')
    } else if (response.status === 412) {
      await loadDraft()
      ui.toast('Rules draft changed elsewhere — reloaded', 'failed')
    } else {
      error.value = problem?.detail || 'Could not save the draft'
    }
  } catch {
    error.value = 'Could not save the draft'
  } finally {
    saving.value = false
  }
}

async function publish(): Promise<void> {
  if (publishing.value || saving.value || text.value !== saved.value) return
  publishing.value = true
  error.value = ''
  try {
    const { response, error: problem } = await controlPlane.POST('/lab/rules/publish', {
      params: { header: { 'Idempotency-Key': idempotencyKey('labrules') } },
    })
    if (response.ok) {
      ui.toast('Lab rules published', 'done')
      open.value = false
      emit('published')
    } else {
      error.value = problem?.detail || 'Could not publish the rules'
    }
  } catch {
    error.value = 'Could not publish the rules'
  } finally {
    publishing.value = false
  }
}

watch(mayEdit, (may) => {
  if (!may) open.value = false
})
</script>

<template>
  <div class="rules" data-testid="lab-rules-tab">
    <div class="head">
      <span v-if="rules" class="line" data-testid="lab-rules-line">
        lab-rules/rules.md · v{{ rules.version }} · read-only to every agent role
      </span>
      <span v-else class="line" data-testid="lab-rules-empty">Lab rules are not available.</span>
      <button
        v-if="mayEdit"
        type="button"
        class="btn edit"
        data-testid="lab-rules-edit"
        @click="edit"
      >
        Edit as a draft · Owner
      </button>
    </div>

    <section v-if="open && mayEdit" class="draft" data-testid="lab-rules-owner-draft">
      <textarea
        v-if="loaded"
        v-model="text"
        rows="12"
        class="editor"
        aria-label="Lab rules draft"
        data-testid="lab-rules-editor"
      />
      <p v-if="error" class="failed" role="alert" data-testid="lab-rules-error">{{ error }}</p>
      <div class="actions">
        <template v-if="loaded">
          <button
            type="button"
            class="btn"
            :disabled="saving || publishing"
            data-testid="lab-rules-save"
            @click="save"
          >
            Save draft
          </button>
          <button
            type="button"
            class="btn primary"
            :disabled="saving || publishing || text !== saved"
            data-testid="lab-rules-publish"
            @click="publish"
          >
            Publish rules
          </button>
        </template>
        <button type="button" class="btn" data-testid="lab-rules-close" @click="open = false">
          Close
        </button>
      </div>
    </section>

    <ol class="list">
      <li v-for="([key, rule], i) in entries" :key="key" class="rule" data-testid="lab-rule-row">
        <span class="number">{{ i + 1 }}</span>
        <span>{{ rule }}</span>
      </li>
    </ol>
  </div>
</template>

<style scoped>
.rules,
.list,
.draft {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.rules,
.list {
  max-width: 900px;
}

.list {
  margin: 0;
  padding: 0;
  list-style: none;
}

.head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
}

.line {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.rule {
  display: flex;
  gap: 10px;
  padding: 10px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
  font-size: var(--text-14);
  line-height: 1.5;
}

.number {
  font-family: var(--font-mono);
  color: var(--ink-muted);
}

.btn {
  padding: 5px 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-7);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.edit {
  margin-left: auto;
}

.primary {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ground-canvas);
}

.btn:disabled {
  opacity: 0.55;
  cursor: default;
}

.editor {
  padding: 10px 14px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  resize: vertical;
}

.actions {
  display: flex;
  gap: 8px;
}

.failed {
  margin: 0;
  font-size: var(--text-sm);
  color: var(--status-failed);
}
</style>
