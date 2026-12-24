<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'
import AgentBuilderModal from './AgentBuilderModal.vue'
import ChangeStrip from './ChangeStrip.vue'
import { draftLine, lastChangeLine } from './factory.adapter'
import NewPipelineModal from './NewPipelineModal.vue'
import PipelineTopBar from './PipelineTopBar.vue'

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

const emit = defineEmits<{ changed: [] }>()

const auth = useAuthStore()
const ui = useUiStore()
const route = useRoute()
const router = useRouter()

const pipelines = ref<Pipeline[]>([])
const selectedPipelineId = ref<string | null>(null)
const draft = ref<PipelineDraft | null>(null)
const draftState = ref<'loading' | 'ready' | 'failed'>('loading')
const versions = ref<PipelineVersion[]>([])
const people = ref(new Map<string, string>())
const now = ref(new Date())
const selectedStepKey = ref<string | null>(null)
const removeError = ref<string | null>(null)
// A measurement publishes only the draft it measured.
const measurement = ref<{ id: string; pipeline: string; etag: string } | null>(null)
const confirming = ref(false)
const busy = ref(false)
const loading = ref(false)
const loadError = ref<string | null>(null)
const showNewModal = ref(false)

const selected = computed(
  () => pipelines.value.find((p) => p.id === selectedPipelineId.value) ?? null,
)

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

const activePipeline = computed<Pipeline | null>(() => draft.value?.definition ?? selected.value)

const selectedStepInfo = computed<{ stage: CanonicalStage; step: PipelineStep } | null>(() => {
  if (!activePipeline.value || !selectedStepKey.value) return null
  for (const st of activePipeline.value.stages) {
    const found = st.steps.find((s) => s.key === selectedStepKey.value)
    if (found) return { stage: st.stage, step: found }
  }
  return null
})

// Each read is numbered, so a late answer for another pipeline or scope is
// dropped.
let listRead = 0
let detailRead = 0

async function loadPipelines(): Promise<void> {
  const read = ++listRead
  loading.value = true
  loadError.value = null
  try {
    const { data, response } = await controlPlane.GET('/pipelines', {
      params: { query: props.scope === 'instance' ? { scope: 'instance' } : {} },
    })
    if (read !== listRead) return
    if (!response.ok || !data) throw new Error('pipelines')
    pipelines.value = data.items
    const listed = (id: unknown) => data.items.find((p) => p.id === id)?.id
    // A link may name the definition to show (the Graphs screen's New graph).
    selectedPipelineId.value =
      listed(selectedPipelineId.value) ?? listed(route.query.pipeline) ?? data.items[0]?.id ?? null
    await loadPipelineDetails()
  } catch {
    if (read !== listRead) return
    pipelines.value = []
    selectedPipelineId.value = null
    loadError.value = 'Could not load pipelines'
    void loadPipelineDetails()
  } finally {
    if (read === listRead) loading.value = false
  }
}

async function loadPipelineDetails(): Promise<void> {
  const read = ++detailRead
  const id = selectedPipelineId.value
  draft.value = null
  versions.value = []
  draftState.value = 'loading'
  removeError.value = null
  confirming.value = false
  if (!id) return
  const params = { path: { pipeline_id: id } }
  const [draftRes, versionRes] = await Promise.all([
    controlPlane.GET('/pipelines/{pipeline_id}/draft', { params }).catch(() => null),
    controlPlane.GET('/pipelines/{pipeline_id}/versions', { params }).catch(() => null),
  ])
  if (read !== detailRead) return
  draft.value = draftRes?.response.ok ? (draftRes.data ?? null) : null
  draftState.value = draftRes?.response.ok || draftRes?.response.status === 404 ? 'ready' : 'failed'
  versions.value = versionRes?.data?.items ?? []
  now.value = new Date()
  selectedStepKey.value = activePipeline.value?.stages[0]?.steps[0]?.key ?? null
}

// Without the directory the strip names the saver by id.
async function loadPeople(): Promise<void> {
  try {
    const res = await controlPlane.GET('/people')
    if (res.data) people.value = new Map(res.data.items.map((p) => [p.id, p.display_name]))
  } catch {
    people.value = new Map()
  }
}

const lastChange = computed(() => {
  const change = selected.value?.last_change
  const saver = versions.value.find((v) => v.id === change?.version)?.saved_by
  return lastChangeLine(change, saver && (people.value.get(saver) ?? saver), now.value)
})

function selectPipeline(id: string): void {
  if (id === selectedPipelineId.value) return
  selectedPipelineId.value = id
  measurement.value = null
  void loadPipelineDetails()
}

async function created(pipeline: Pipeline): Promise<void> {
  showNewModal.value = false
  pipelines.value = [...pipelines.value, pipeline]
  ui.toast(`Pipeline "${pipeline.name}" opened as a draft`, 'done')
  selectPipeline(pipeline.id)
  emit('changed')
}

async function patchDraft(patch: components['schemas']['PipelineDraftPatch']): Promise<void> {
  if (!activePipeline.value) return
  const read = detailRead
  const { data, response } = await controlPlane.PATCH('/pipelines/{pipeline_id}/draft', {
    params: {
      path: { pipeline_id: activePipeline.value.id },
      header: { 'If-Match': draft.value?.etag ?? '"0"' },
    },
    body: patch,
  })
  if (response.ok && data) {
    if (read === detailRead) {
      draft.value = data
      draftState.value = 'ready'
    }
    ui.toast('Draft updated', 'done')
  } else if (response.status === 412) {
    ui.toast('Draft changed elsewhere — reloaded', 'failed')
    await loadPipelineDetails()
  } else {
    ui.toast('Draft update refused', 'failed')
  }
}

// One draft write at a time; a refusal shows the server's words.
async function draftWrite(fallback: string, write: () => Promise<string | null>): Promise<void> {
  if (busy.value) return
  busy.value = true
  try {
    const refused = await write()
    if (refused !== null) ui.toast(refused || fallback, 'failed')
  } catch {
    ui.toast(fallback, 'failed')
  } finally {
    busy.value = false
  }
}

async function reload(): Promise<void> {
  measurement.value = null
  confirming.value = false
  emit('changed')
  await loadPipelines()
}

function discardDraft(): void {
  const id = selectedPipelineId.value
  const etag = draft.value?.etag
  if (!id || !etag) return
  void draftWrite('Could not discard the draft', async () => {
    const res = await controlPlane.DELETE('/pipelines/{pipeline_id}/draft', {
      params: { path: { pipeline_id: id }, header: { 'If-Match': etag } },
    })
    if (!res.response.ok) {
      if (res.response.status === 412) await loadPipelineDetails()
      return res.error?.detail ?? ''
    }
    ui.toast('Draft discarded · returned to last published version', 'done')
    await reload()
    return null
  })
}

function measureDraft(): void {
  const id = selectedPipelineId.value
  const etag = draft.value?.etag
  if (!id || !etag) return
  void draftWrite('Could not start the measurement', async () => {
    const res = await controlPlane.POST('/pipelines/{pipeline_id}/draft/measure', {
      params: {
        path: { pipeline_id: id },
        header: { 'Idempotency-Key': idempotencyKey('meas') },
      },
    })
    if (!res.response.ok || !res.data) return res.error?.detail ?? ''
    measurement.value = { id: res.data.id, pipeline: id, etag }
    ui.toast('Measurement started · the result lands in your Inbox', 'done')
    return null
  })
}

function publishDraft(): void {
  const held = measurement.value
  if (held && held.pipeline === selectedPipelineId.value && held.etag === draft.value?.etag) {
    publish({ measurement_id: held.id })
  } else {
    confirming.value = true
  }
}

function publish(body: components['schemas']['PipelinePublishRequest']): void {
  const id = selectedPipelineId.value
  if (!id) return
  confirming.value = false
  void draftWrite('Could not publish draft', async () => {
    const res = await controlPlane.POST('/pipelines/{pipeline_id}/publish', {
      params: {
        path: { pipeline_id: id },
        header: { 'Idempotency-Key': idempotencyKey('pub') },
      },
      body,
    })
    if (!res.response.ok) return res.error?.detail ?? ''
    ui.toast('Pipeline published · running runs keep theirs', 'done')
    await reload()
    return null
  })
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

watch(
  () => props.scope,
  () => void loadPipelines(),
)

onMounted(() => {
  void loadPipelines()
  void loadPeople()
})
</script>

<template>
  <div class="pipeline-tab" data-testid="factory-pipeline-tab">
    <PipelineTopBar
      :pipelines="pipelines"
      :selected="selected"
      :can-judge="auth.canJudge"
      @select="selectPipeline"
      @detailed="openDetailed"
      @create="showNewModal = true"
    />

    <p v-if="loadError" class="err-box" data-testid="pipelines-error">{{ loadError }}</p>
    <p v-else-if="selected && draftState === 'failed'" class="err-box" data-testid="draft-error">
      Could not load the draft
    </p>
    <ChangeStrip
      v-else-if="selected && draftState === 'ready'"
      :draft-text="draft ? draftLine(draft) : null"
      :last="lastChange"
      :can-judge="auth.canJudge"
      :confirming="confirming"
      :busy="busy"
      @discard="discardDraft"
      @measure="measureDraft"
      @publish="publishDraft"
      @confirm="publish({ unmeasured: true })"
      @cancel="confirming = false"
      @history="router.push('/graphs')"
    />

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

    <NewPipelineModal
      v-if="showNewModal"
      :pipelines="pipelines"
      @created="created"
      @close="showNewModal = false"
    />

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
  gap: 14px;
  padding: 18px 28px 40px 36px;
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
  color: var(--ink-primary);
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
  border-color: var(--ink-primary);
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
.step-panel {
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
.select {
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
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
}
.err-box {
  margin: 0;
  padding: var(--space-2);
  border-radius: var(--radius-sm, 6px);
  border: 1px solid var(--status-failed);
  color: var(--status-failed);
  font-size: var(--text-xs);
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
</style>
