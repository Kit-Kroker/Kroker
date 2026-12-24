<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'
import AgentBuilderModal from './AgentBuilderModal.vue'
import { stepWho, type Kind } from './builder.adapter'
import ChangeStrip from './ChangeStrip.vue'
import { draftLine, lastChangeLine } from './factory.adapter'
import NewPipelineModal from './NewPipelineModal.vue'
import PhaseColumns from './PhaseColumns.vue'
import PipelineTopBar from './PipelineTopBar.vue'
import StepPanel from './StepPanel.vue'
import { stepInfo } from './steps.adapter'
import { useStepContext } from './useStepContext'

type Pipeline = components['schemas']['Pipeline']
type PipelineDraft = components['schemas']['PipelineDraft']
type PipelineVersion = components['schemas']['PipelineVersion']
type PipelineStep = components['schemas']['Pipeline']['stages'][number]['steps'][number]
type CanonicalStage = 'understand' | 'design' | 'build' | 'ship'

const props = defineProps<{
  scope: 'instance' | 'project'
  projectId: string | null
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
// A measurement publishes only the draft it measured.
const measurement = ref<{ id: string; pipeline: string; etag: string } | null>(null)
const confirming = ref(false)
const busy = ref(false)
const loading = ref(false)
const loadError = ref<string | null>(null)
const showNewModal = ref(false)
// The last model move of this page session, for the change strip (v14 §7.2).
const moved = ref<string | null>(null)

const {
  routing,
  sources,
  mappings,
  members,
  busy: routingBusy,
  setModel,
} = useStepContext(() => (props.scope === 'project' ? props.projectId : null))

// Routing is written by the project's owner or tech lead (FR-CON-012).
const canRoute = computed(() => {
  const role = auth.projects.find((p) => p.project.id === props.projectId)?.role
  return (
    auth.canJudge &&
    props.scope === 'project' &&
    !!routing.value &&
    (role === 'owner' || role === 'tech_lead')
  )
})

async function moveModel(role: string, model: string, source: string): Promise<void> {
  if (await setModel(role, model, source)) moved.value = `${role} to ${model} · ${source}`
}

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

const selectedStep = computed<{ stage: CanonicalStage; step: PipelineStep } | null>(() => {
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
  const steps = activePipeline.value?.stages.flatMap((st) => st.steps) ?? []
  selectedStepKey.value = (steps.find((st) => st.key === 'code') ?? steps[0])?.key ?? null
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
  moved.value = null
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
  const sent = await controlPlane
    .PATCH('/pipelines/{pipeline_id}/draft', {
      params: {
        path: { pipeline_id: activePipeline.value.id },
        header: { 'If-Match': draft.value?.etag ?? '"0"' },
      },
      body: patch,
    })
    .catch(() => null)
  if (!sent) {
    ui.toast('Draft update refused', 'failed')
    return
  }
  const { data, response } = sent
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

function openAgent(role: string): void {
  void router.push({ path: '/factory', query: { tab: 'agents', agent: role } })
}

function openBuilderForStage(stage: CanonicalStage): void {
  builderStage.value = stage
  builderOpen.value = true
}

const builderAfter = computed(() => {
  const steps = activePipeline.value?.stages.find((s) => s.stage === builderStage.value)?.steps
  const last = steps?.[steps.length - 1]
  return last ? stepInfo(last.key).name : ''
})

// The new agent joins the draft after the stage's last step, in shadow.
async function addStep(made: { name: string }, kind: Kind): Promise<void> {
  const stage = builderStage.value
  await patchDraft({ added_steps: [{ key: made.name, stage, who: stepWho(kind) }] })
  if (activePipeline.value?.stages.some((s) => s.steps.some((st) => st.key === made.name))) {
    selectedStepKey.value = made.name
  }
}

watch(
  () => props.scope,
  () => {
    moved.value = null
    void loadPipelines()
  },
)
watch(
  () => props.projectId,
  () => (moved.value = null),
)

onMounted(() => {
  void loadPipelines()
  void loadPeople()
})
</script>

<template>
  <div class="pipeline-tab" data-testid="factory-pipeline-tab">
    <div class="main" data-testid="pipeline-main">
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
        :draft-text="draft?.change_count ? draftLine(draft) : null"
        :last="lastChange"
        :can-judge="auth.canJudge"
        :confirming="confirming"
        :busy="busy"
        :moved="moved"
        @compare="router.push('/compare')"
        @discard="discardDraft"
        @measure="measureDraft"
        @publish="publishDraft"
        @confirm="publish({ unmeasured: true })"
        @cancel="confirming = false"
        @history="router.push('/graphs')"
      />

      <div v-if="loading" class="muted">Loading pipelines…</div>

      <PhaseColumns
        v-else-if="activePipeline"
        :stages="activePipeline.stages"
        :selected-key="selectedStepKey"
        :routing="routing"
        :mappings="mappings"
        :can-judge="auth.canJudge"
        @select="selectedStepKey = $event"
        @add="openBuilderForStage"
      />
    </div>

    <StepPanel
      v-if="!loading && selectedStep"
      :stage="selectedStep.stage"
      :step="selectedStep.step"
      :routing="routing"
      :sources="sources"
      :mappings="mappings"
      :members="members"
      :can-judge="auth.canJudge"
      :can-route="canRoute"
      :busy="routingBusy"
      @model="moveModel"
      @policy="
        patchDraft({ gate_policy_changes: [{ step: selectedStep.step.key, policy: $event }] })
      "
      @golive="patchDraft({ steps_made_live: [selectedStep.step.key] })"
      @remove="patchDraft({ removed_steps: [selectedStep.step.key] })"
      @settings="openAgent"
    />

    <NewPipelineModal
      v-if="showNewModal"
      :pipelines="pipelines"
      @created="created"
      @close="showNewModal = false"
    />

    <AgentBuilderModal
      :open="builderOpen"
      mode="step"
      :stage="builderStage"
      :after="builderAfter"
      :project-id="projectId"
      @close="builderOpen = false"
      @created="addStep"
    />
  </div>
</template>

<style scoped>
.pipeline-tab {
  display: flex;
  align-items: stretch;
  min-height: 100%;
}
.main {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 14px;
  padding: 18px 28px 40px 36px;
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
