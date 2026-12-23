<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import AgentBuilderModal from './AgentBuilderModal.vue'

type Pipeline = components['schemas']['Pipeline']
type PipelineDraft = components['schemas']['PipelineDraft']
type PipelineVersion = components['schemas']['PipelineVersion']
type PipelineStep = components['schemas']['Pipeline']['stages'][number]['steps'][number]
type CanonicalStage = 'understand' | 'design' | 'build' | 'ship'
type GatePolicy = 'always_asks' | 'asks_if_unsure' | 'never_asks'

const STAGE_LABELS: Record<CanonicalStage, string> = {
  understand: 'Understand',
  design: 'Design',
  build: 'Build',
  ship: 'Ship',
}

const PROTECTED_STEP_REASONS: Record<string, string> = {
  intake: 'Intake is a fixed entry step.',
  clarify: 'Architecture needs its output.',
  architecture: 'Plan needs its output.',
  plan: 'Code needs its output.',
  code: 'Analyze and Merge need its output.',
  merge: 'Deploy needs its output.',
  deploy: 'Deploy is a fixed terminal step.',
}

const props = defineProps<{
  scope: 'instance' | 'project'
}>()

const auth = useAuthStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const pipelines = ref<Pipeline[]>([])
const selectedPipelineId = ref<string | null>(null)
const draft = ref<PipelineDraft | null>(null)
const versions = ref<PipelineVersion[]>([])
const showHistory = ref(false)
const selectedStepKey = ref<string | null>(null)
const removeError = ref<string | null>(null)
const measurementId = ref<string | null>(null)
const confirmUnmeasured = ref(false)
const loading = ref(false)

const showNewModal = ref(false)
const newName = ref('')
const newCopyOf = ref('')
const newError = ref<string | null>(null)

/** Detailed opens the shipped graph of the pipeline's name; with none, the catalog. */
async function openDetailed(): Promise<void> {
  const name = pipelines.value.find((p) => p.id === selectedPipelineId.value)?.name
  let sha: string | undefined
  try {
    const res = await controlPlane.GET('/graphs/shipped')
    sha = res.data?.graphs.find((g) => g.name === name)?.sha
  } catch {
    /* the catalog is still there */
  }
  await router.push({ path: sha ? `/graphs/${sha}` : '/graphs', query: { from: 'factory' } })
}

const builderOpen = ref(false)
const builderStage = ref<CanonicalStage>('build')

const activePipeline = computed<Pipeline | null>(() => {
  if (draft.value?.definition) return draft.value.definition
  return (
    pipelines.value.find((p) => p.id === selectedPipelineId.value) ?? pipelines.value[0] ?? null
  )
})

const selectedStepInfo = computed<{ stage: CanonicalStage; step: PipelineStep } | null>(() => {
  if (!activePipeline.value || !selectedStepKey.value) return null
  for (const st of activePipeline.value.stages) {
    const found = st.steps.find((s) => s.key === selectedStepKey.value)
    if (found) return { stage: st.stage, step: found }
  }
  return null
})

async function loadPipelines(): Promise<void> {
  loading.value = true
  try {
    const { data, response } = await controlPlane.GET('/pipelines')
    if (response.ok && data) {
      pipelines.value = data.items
      // A link may name the definition to show (the Graphs screen's New graph).
      const asked = data.items.find((p) => p.id === route.query.pipeline)
      if (asked) {
        selectedPipelineId.value = asked.id
      } else if (!selectedPipelineId.value && data.items[0]) {
        selectedPipelineId.value = data.items[0].id
      }
    }
  } finally {
    loading.value = false
  }
}

async function loadPipelineDetails(): Promise<void> {
  const id = selectedPipelineId.value
  if (!id) return
  removeError.value = null
  const [draftRes, verRes] = await Promise.all([
    controlPlane.GET('/pipelines/{pipeline_id}/draft', { params: { path: { pipeline_id: id } } }),
    controlPlane.GET('/pipelines/{pipeline_id}/versions', {
      params: { path: { pipeline_id: id } },
    }),
  ])
  draft.value = draftRes.response.ok && draftRes.data ? draftRes.data : null
  versions.value = verRes.response.ok && verRes.data ? verRes.data.items : []
  if (activePipeline.value?.stages[0]?.steps[0]) {
    selectedStepKey.value = activePipeline.value.stages[0].steps[0].key
  }
}

async function createPipeline(): Promise<void> {
  const name = newName.value.trim()
  if (!/^[a-z0-9-]+$/.test(name)) {
    newError.value = 'Use lowercase letters, digits, and hyphens only.'
    return
  }
  newError.value = null
  const { data, response } = await controlPlane.POST('/pipelines', {
    params: { header: { 'Idempotency-Key': `pipe_${Date.now()}` } },
    body: newCopyOf.value ? { name, copy_of: newCopyOf.value } : { name },
  })
  if (response.ok && data) {
    pipelines.value.push(data)
    selectedPipelineId.value = data.id
    showNewModal.value = false
    newName.value = ''
    ui.toast(`Pipeline "${data.name}" opened as a draft`, 'done')
  } else {
    newError.value = 'Could not create pipeline'
  }
}

async function patchDraft(patch: components['schemas']['PipelineDraftPatch']): Promise<void> {
  if (!activePipeline.value) return
  const { data, response } = await controlPlane.PATCH('/pipelines/{pipeline_id}/draft', {
    params: {
      path: { pipeline_id: activePipeline.value.id },
      header: { 'If-Match': draft.value?.etag ?? '"0"' },
    },
    body: patch,
  })
  if (response.ok && data) {
    draft.value = data
    ui.toast('Draft updated', 'done')
  } else if (response.status === 412) {
    ui.toast('Draft changed elsewhere — reloaded', 'failed')
    await loadPipelineDetails()
  } else {
    ui.toast('Draft update refused', 'failed')
  }
}

async function discardDraft(): Promise<void> {
  if (!activePipeline.value || !draft.value) return
  const { response } = await controlPlane.DELETE('/pipelines/{pipeline_id}/draft', {
    params: {
      path: { pipeline_id: activePipeline.value.id },
      header: { 'If-Match': draft.value.etag },
    },
  })
  if (response.ok) {
    draft.value = null
    measurementId.value = null
    confirmUnmeasured.value = false
    ui.toast('Draft discarded · returned to last published version', 'done')
    await loadPipelines()
  }
}

async function measureDraft(): Promise<void> {
  if (!activePipeline.value) return
  const { data, response } = await controlPlane.POST('/pipelines/{pipeline_id}/draft/measure', {
    params: {
      path: { pipeline_id: activePipeline.value.id },
      header: { 'Idempotency-Key': `meas_${Date.now()}` },
    },
  })
  if (response.ok && data) {
    measurementId.value = data.id
    ui.toast('Measurement started', 'done')
  }
}

async function publishDraft(): Promise<void> {
  if (!activePipeline.value) return
  if (!measurementId.value && !confirmUnmeasured.value) return
  const body: components['schemas']['PipelinePublishRequest'] = measurementId.value
    ? { measurement_id: measurementId.value }
    : { unmeasured: true }
  const { response } = await controlPlane.POST('/pipelines/{pipeline_id}/publish', {
    params: {
      path: { pipeline_id: activePipeline.value.id },
      header: { 'Idempotency-Key': `pub_${Date.now()}` },
    },
    body,
  })
  if (response.ok) {
    draft.value = null
    measurementId.value = null
    confirmUnmeasured.value = false
    ui.toast('Pipeline published · running runs keep theirs', 'done')
    await loadPipelines()
    await loadPipelineDetails()
  } else {
    ui.toast('Could not publish draft', 'failed')
  }
}

async function makeVersionLive(versionId: string): Promise<void> {
  if (!activePipeline.value) return
  const { response } = await controlPlane.PUT('/pipelines/{pipeline_id}/live', {
    params: {
      path: { pipeline_id: activePipeline.value.id },
      header: { 'If-Match': draft.value?.etag ?? '"0"' },
    },
    body: { version: versionId },
  })
  if (response.ok) {
    ui.toast(`Version ${versionId} is now live`, 'done')
    await loadPipelines()
    await loadPipelineDetails()
  }
}

async function onGatePolicyChange(stepKey: string, policy: GatePolicy): Promise<void> {
  await patchDraft({ gate_policy_changes: [{ step: stepKey, policy }] })
}

async function onGoLiveStep(stepKey: string): Promise<void> {
  await patchDraft({ steps_made_live: [stepKey] })
}

async function onRemoveStep(step: PipelineStep): Promise<void> {
  removeError.value = null
  const reason = PROTECTED_STEP_REASONS[step.key]
  if (step.fixed || reason) {
    removeError.value = `${reason ?? 'This step is fixed.'} Use another pipeline instead.`
    return
  }
  await patchDraft({ removed_steps: [step.key] })
}

function openBuilderForStage(stage: CanonicalStage): void {
  builderStage.value = stage
  builderOpen.value = true
}

watch(selectedPipelineId, () => {
  void loadPipelineDetails()
})

watch(
  () => props.scope,
  () => {
    void loadPipelines()
  },
)

onMounted(async () => {
  await loadPipelines()
  await loadPipelineDetails()
})
</script>

<template>
  <div class="pipeline-tab" data-testid="factory-pipeline-tab">
    <div class="top-bar">
      <div class="picker-group">
        <label class="muted" for="pipeline-select">Pipeline</label>
        <select
          id="pipeline-select"
          v-model="selectedPipelineId"
          class="select"
          data-testid="pipeline-picker"
        >
          <option v-for="p in pipelines" :key="p.id" :value="p.id">
            {{ p.name }} ({{ p.scope }})
          </option>
        </select>
        <div class="view-toggle" role="group" aria-label="View mode">
          <button type="button" class="toggle-btn is-active">Simple</button>
          <button
            type="button"
            class="toggle-btn"
            data-testid="pipeline-detailed-btn"
            @click="openDetailed"
          >
            Detailed
          </button>
        </div>
      </div>

      <div class="top-actions">
        <button
          type="button"
          class="btn"
          data-testid="pipeline-history-btn"
          @click="showHistory = !showHistory"
        >
          History →
        </button>
        <button
          v-if="auth.canJudge"
          type="button"
          class="btn btn-primary"
          data-testid="new-pipeline-btn"
          @click="showNewModal = true"
        >
          + New pipeline
        </button>
      </div>
    </div>

    <!-- Change strip (FR-FAC-007) -->
    <div v-if="draft" class="change-strip" data-testid="pipeline-change-strip">
      <div class="strip-summary">
        <strong>Draft · {{ draft.change_count }} unpublished changes:</strong>
        <span v-if="draft.changes.added_steps.length">
          + {{ draft.changes.added_steps.map((s) => s.key).join(', ') }}
        </span>
        <span v-if="draft.changes.steps_made_live.length">
          live: {{ draft.changes.steps_made_live.join(', ') }}
        </span>
        <span v-if="draft.changes.removed_steps.length">
          removed: {{ draft.changes.removed_steps.join(', ') }}
        </span>
        <span v-if="draft.changes.gate_policy_changes.length">
          gates:
          {{ draft.changes.gate_policy_changes.map((g) => `${g.step}=${g.policy}`).join(', ') }}
        </span>
      </div>
      <div v-if="auth.canJudge" class="strip-actions">
        <button type="button" class="btn" data-testid="draft-discard-btn" @click="discardDraft">
          Discard
        </button>
        <button type="button" class="btn" data-testid="draft-measure-btn" @click="measureDraft">
          Measure
        </button>
        <label v-if="!measurementId" class="unmeasured-check">
          <input v-model="confirmUnmeasured" type="checkbox" data-testid="unmeasured-confirm" />
          Publish unmeasured
        </label>
        <button
          type="button"
          class="btn btn-primary"
          :disabled="!measurementId && !confirmUnmeasured"
          data-testid="draft-publish-btn"
          @click="publishDraft"
        >
          Publish
        </button>
      </div>
    </div>
    <div
      v-else-if="activePipeline?.live"
      class="change-strip is-clean"
      data-testid="pipeline-live-strip"
    >
      <span>
        Live version <span class="mono">{{ activePipeline.live.version }}</span> · moved
        {{ activePipeline.live.moved_at }}
      </span>
    </div>

    <div v-if="loading" class="muted">Loading pipelines…</div>

    <div v-else-if="activePipeline" class="pipeline-layout">
      <div class="phases-grid">
        <section
          v-for="stage in activePipeline.stages"
          :key="stage.stage"
          class="phase-col"
          :data-testid="`phase-${stage.stage}`"
        >
          <header class="phase-head">
            <h3 class="phase-title">{{ STAGE_LABELS[stage.stage] }}</h3>
            <button
              v-if="auth.canJudge"
              type="button"
              class="add-step-btn"
              :data-testid="`add-step-${stage.stage}`"
              @click="openBuilderForStage(stage.stage)"
            >
              + Add a step
            </button>
          </header>

          <div class="step-list">
            <button
              v-for="step in stage.steps"
              :key="step.key"
              type="button"
              class="step-card"
              :class="{
                'is-selected': selectedStepKey === step.key,
                'is-shadow': step.shadow,
              }"
              :data-testid="`step-${step.key}`"
              @click="selectedStepKey = step.key"
            >
              <div class="step-top">
                <span class="step-name">{{ step.key }}</span>
                <span v-if="step.shadow" class="badge is-shadow">shadow</span>
                <span v-else-if="step.fixed" class="badge">fixed</span>
              </div>
              <div class="step-meta">
                <span>who: {{ step.who }}</span>
                <span v-if="step.gate" class="gate-badge">
                  gate: {{ step.gate.policy }} ({{ step.gate.deciding_role }})
                </span>
              </div>
            </button>
          </div>
        </section>
      </div>

      <!-- Step inspector panel (FR-FAC-013) -->
      <aside v-if="selectedStepInfo" class="step-panel" data-testid="step-inspector">
        <h3 class="panel-title">{{ selectedStepInfo.step.key }}</h3>
        <p class="muted">Phase: {{ STAGE_LABELS[selectedStepInfo.stage] }}</p>
        <p class="muted">Who: {{ selectedStepInfo.step.who }}</p>

        <div v-if="selectedStepInfo.step.gate" class="panel-block">
          <label class="field-label" for="gate-policy-select">Gate policy</label>
          <select
            v-if="auth.canJudge"
            id="gate-policy-select"
            :value="selectedStepInfo.step.gate.policy"
            class="select"
            data-testid="gate-policy-select"
            @change="
              onGatePolicyChange(
                selectedStepInfo.step.key,
                ($event.target as HTMLSelectElement).value as GatePolicy,
              )
            "
          >
            <option value="always_asks">Always asks</option>
            <option value="asks_if_unsure">Asks if unsure</option>
            <option value="never_asks">Never asks</option>
          </select>
          <span v-else class="mono">{{ selectedStepInfo.step.gate.policy }}</span>
        </div>

        <div v-if="auth.canJudge" class="panel-actions">
          <button
            v-if="selectedStepInfo.step.shadow"
            type="button"
            class="btn btn-primary"
            data-testid="step-go-live-btn"
            @click="onGoLiveStep(selectedStepInfo.step.key)"
          >
            Go live
          </button>
          <button
            type="button"
            class="btn"
            data-testid="step-remove-btn"
            @click="onRemoveStep(selectedStepInfo.step)"
          >
            Remove step
          </button>
        </div>

        <p v-if="removeError" class="err-box" data-testid="step-remove-error">{{ removeError }}</p>
      </aside>
    </div>

    <!-- Version history drawer -->
    <section v-if="showHistory" class="history-box" data-testid="pipeline-history-panel">
      <h3>Definition history</h3>
      <table class="table">
        <thead>
          <tr>
            <th>Version</th>
            <th>Saved by</th>
            <th>Created</th>
            <th v-if="auth.canJudge">Action</th>
          </tr>
        </thead>
        <tbody>
          <tr v-for="v in versions" :key="v.id">
            <td class="mono">{{ v.id }}</td>
            <td>{{ v.saved_by }}</td>
            <td>{{ v.created_at }}</td>
            <td v-if="auth.canJudge">
              <button
                v-if="activePipeline?.live?.version !== v.id"
                type="button"
                class="btn"
                @click="makeVersionLive(v.id)"
              >
                Make live
              </button>
              <span v-else class="badge">live</span>
            </td>
          </tr>
        </tbody>
      </table>
    </section>

    <!-- New pipeline modal -->
    <div v-if="showNewModal" class="modal-backdrop" data-testid="new-pipeline-modal">
      <div class="modal-card">
        <h3>New pipeline</h3>
        <label class="field-label">
          Name (lowercase, digits, hyphens)
          <input v-model="newName" type="text" class="input" data-testid="new-pipeline-name" />
        </label>
        <label class="field-label">
          Copy of (optional)
          <select v-model="newCopyOf" class="select">
            <option value="">Blank pipeline</option>
            <option v-for="p in pipelines" :key="p.id" :value="p.id">{{ p.name }}</option>
          </select>
        </label>
        <p v-if="newError" class="err-box">{{ newError }}</p>
        <div class="modal-actions">
          <button type="button" class="btn" @click="showNewModal = false">Cancel</button>
          <button
            type="button"
            class="btn btn-primary"
            data-testid="create-pipeline-submit"
            @click="createPipeline"
          >
            Create draft
          </button>
        </div>
      </div>
    </div>

    <AgentBuilderModal
      :open="builderOpen"
      mode="step"
      agent-id="def_reviewer"
      :stage="builderStage"
      @close="builderOpen = false"
      @saved="loadPipelineDetails"
    />
  </div>
</template>

<style scoped>
.pipeline-tab {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.top-bar {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.picker-group,
.top-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.view-toggle {
  display: inline-flex;
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  overflow: hidden;
}
.toggle-btn {
  padding: var(--space-1) var(--space-2);
  border: none;
  background: transparent;
  color: var(--ink-secondary);
  cursor: pointer;
}
.toggle-btn.is-active {
  background: var(--ground-raised);
  color: var(--ink-primary);
}
.change-strip {
  display: flex;
  justify-content: space-between;
  align-items: center;
  flex-wrap: wrap;
  gap: var(--space-2);
  padding: var(--space-3);
  border: 1px solid var(--accent);
  border-radius: var(--radius-md, 8px);
  background: var(--ground-canvas);
  font-size: var(--text-sm);
}
.change-strip.is-clean {
  border-color: var(--line);
}
.strip-summary {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}
.strip-actions {
  display: flex;
  align-items: center;
  gap: var(--space-2);
}
.unmeasured-check {
  display: inline-flex;
  align-items: center;
  gap: var(--space-1);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.pipeline-layout {
  display: grid;
  grid-template-columns: 1fr 290px;
  gap: var(--space-4);
  align-items: start;
}
.phases-grid {
  display: grid;
  grid-template-columns: repeat(4, minmax(0, 1fr));
  gap: var(--space-3);
}
.phase-col {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.phase-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}
.phase-title {
  margin: 0;
  font-size: var(--text-sm);
}
.add-step-btn {
  border: none;
  background: transparent;
  color: var(--accent);
  font-size: var(--text-xs);
  cursor: pointer;
}
.step-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.step-card {
  text-align: left;
  padding: var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.step-card.is-shadow {
  border-style: dashed;
}
.step-card.is-selected {
  border-color: var(--accent);
}
.step-top {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: var(--space-1);
}
.step-name {
  font-weight: 600;
  font-size: var(--text-sm);
}
.step-meta {
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.gate-badge {
  color: var(--ink-secondary);
}
.badge {
  font-size: var(--text-xs);
  padding: 1px 6px;
  border-radius: var(--radius-sm, 4px);
  border: 1px solid var(--line);
}
.badge.is-shadow {
  border-style: dashed;
}
.step-panel,
.history-box {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.panel-title {
  margin: 0;
  font-size: var(--text-md);
}
.panel-block {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}
.panel-actions {
  display: flex;
  gap: var(--space-2);
  flex-wrap: wrap;
  margin-top: var(--space-2);
}
.field-label {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
.select,
.input {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-sm);
}
.btn {
  padding: var(--space-1) var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm, 6px);
  background: var(--ground-raised);
  color: var(--ink-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}
.btn-primary {
  background: var(--accent);
  border-color: var(--accent);
  color: var(--ink-inverse, var(--ink-primary));
}
.table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}
.table th,
.table td {
  text-align: left;
  padding: var(--space-2);
  border-bottom: 1px solid var(--line);
}
.err-box {
  padding: var(--space-2);
  border-radius: var(--radius-sm, 6px);
  border: 1px solid var(--status-failed);
  color: var(--status-failed);
  font-size: var(--text-xs);
}
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 50;
  background: var(--backdrop, var(--ground-shell));
  display: flex;
  align-items: center;
  justify-content: center;
}
.modal-card {
  width: min(420px, 92vw);
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-4);
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.modal-actions {
  display: flex;
  justify-content: flex-end;
  gap: var(--space-2);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
