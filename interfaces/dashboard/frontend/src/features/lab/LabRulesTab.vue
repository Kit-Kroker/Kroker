<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/data-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'

type LabRules = components['schemas']['LabRules']

const props = defineProps<{
  rules: LabRules | null
  viewingAsAgent: boolean
}>()

const emit = defineEmits<{
  published: []
}>()

const auth = useAuthStore()
const ui = useUiStore()

const draftText = ref('')
const draftEtag = ref<string | null>(null)
const saving = ref(false)
const publishing = ref(false)

const canEditRules = () => auth.canJudge && auth.isCompanyOwner && !props.viewingAsAgent

async function loadDraft(): Promise<void> {
  if (!canEditRules()) return
  const { data, response } = await controlPlane.GET('/lab/rules/draft')
  if (response.ok && data) {
    draftText.value = data.text
    draftEtag.value = data.etag
  }
}

async function saveDraft(): Promise<void> {
  if (!draftText.value.trim()) return
  saving.value = true
  try {
    const { data, response } = await controlPlane.PATCH('/lab/rules/draft', {
      params: { header: { 'If-Match': draftEtag.value ?? '"0"' } },
      body: { text: draftText.value },
    })
    if (response.ok && data) {
      draftEtag.value = data.etag
      ui.toast('Lab rules draft saved', 'done')
    } else if (response.status === 412) {
      ui.toast('Rules draft changed elsewhere — reloaded', 'failed')
      await loadDraft()
    } else {
      ui.toast('Could not save rules draft', 'failed')
    }
  } finally {
    saving.value = false
  }
}

async function publishRules(): Promise<void> {
  publishing.value = true
  try {
    const { response } = await controlPlane.POST('/lab/rules/publish', {
      params: { header: { 'Idempotency-Key': `labrules_${Date.now()}` } },
    })
    if (response.ok) {
      ui.toast('Lab rules published', 'done')
      emit('published')
    } else {
      ui.toast('Could not publish Lab rules', 'failed')
    }
  } finally {
    publishing.value = false
  }
}

watch(
  () => props.viewingAsAgent,
  () => {
    void loadDraft()
  },
)

onMounted(() => {
  void loadDraft()
})
</script>

<template>
  <div class="lab-rules" data-testid="lab-rules-tab">
    <section v-if="rules" class="rules-card">
      <header class="card-head">
        <h3>Published Lab rules · v{{ rules.version }}</h3>
        <span class="muted">Read-only to every agent role · {{ rules.published_at }}</span>
      </header>
      <dl class="rules-list">
        <div v-for="(val, key) in rules.document" :key="key" class="rule-row">
          <dt class="mono">{{ key }}</dt>
          <dd>{{ val }}</dd>
        </div>
      </dl>
    </section>

    <section
      v-if="auth.canJudge && auth.isCompanyOwner && !viewingAsAgent"
      class="rules-card"
      data-testid="lab-rules-owner-draft"
    >
      <header class="card-head">
        <h3>Owner draft</h3>
        <div class="actions">
          <button type="button" class="btn" :disabled="saving" @click="saveDraft">
            {{ saving ? 'Saving…' : 'Save draft' }}
          </button>
          <button
            type="button"
            class="btn btn-primary"
            :disabled="publishing"
            @click="publishRules"
          >
            {{ publishing ? 'Publishing…' : 'Publish rules' }}
          </button>
        </div>
      </header>
      <textarea
        v-model="draftText"
        rows="10"
        class="textarea mono"
        data-testid="lab-rules-editor"
      />
    </section>
  </div>
</template>

<style scoped>
.lab-rules {
  display: flex;
  flex-direction: column;
  gap: var(--space-4);
}
.rules-card {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.card-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.card-head h3 {
  margin: 0;
  font-size: var(--text-md);
}
.rules-list {
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.rule-row {
  display: grid;
  grid-template-columns: 160px 1fr;
  gap: var(--space-2);
  padding: var(--space-2);
  border-bottom: 1px solid var(--line);
}
.rule-row dt {
  font-weight: 600;
  font-size: var(--text-xs);
}
.rule-row dd {
  margin: 0;
  font-size: var(--text-sm);
}
.textarea {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-xs);
}
.actions {
  display: flex;
  gap: var(--space-2);
}
.btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-xs);
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--ink-inverse, var(--ink-primary));
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
