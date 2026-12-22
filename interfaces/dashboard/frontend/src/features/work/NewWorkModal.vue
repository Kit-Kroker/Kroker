<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { Modal } from '@kroker/ui'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import ChainOptions from './ChainOptions.vue'
import SwarmOptions from './SwarmOptions.vue'

// T1703 (v14 §4.2; AS-WRK-01/02; FR-WRK-010, FR-WRK-011, FR-WRK-013;
// P:2421-2493): New work item. The design system's Modal is the dialog; the
// form offers the goal and five ways to run it. A chain adds its options
// (ChainOptions); a swarm shows SwarmOptions, which sits higher on the window.

type Run = components['schemas']['Run']
type ChainStartRequest = components['schemas']['ChainStartRequest']
type SwarmStartRequest = components['schemas']['SwarmStartRequest']
type ChainPipeline = 'triage' | 'default' | 'default-research' | 'seeded'
type RunChoice = ChainPipeline | 'swarm'

// v14 §4.2 "Maps to graph": the spec's label, and under it the graph.
const CHOICES: ReadonlyArray<{ value: RunChoice; label: string; graph: string }> = [
  { value: 'triage', label: 'Let Kroker pick', graph: 'triage' },
  { value: 'default', label: 'Standard', graph: 'default' },
  { value: 'default-research', label: 'Research first', graph: 'default-research' },
  { value: 'seeded', label: 'Code only', graph: 'seeded' },
  { value: 'swarm', label: 'Swarm', graph: 'swarm' },
]

const emit = defineEmits<{
  created: [run: Run]
}>()

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const goal = ref('')
const runChoice = ref<RunChoice>('triage')
const budgetUsd = ref<number | null>(null)
const projectId = ref('')

const criteria = ref<string[]>([''])
const rosterTemplate = ref<'standard' | 'lean' | 'research_heavy'>('standard')
const swarmBudget = ref<20 | 40 | 80>(40)
const swarmMaxClaims = ref<20 | 30 | 60>(30)
const swarmWallClock = ref<2 | 4 | 8>(4)
const swarmJoin = ref<'internal_only' | 'also_connected_agents'>('internal_only')

const busy = ref(false)
const goalError = ref<string | null>(null)
const submitError = ref<string | null>(null)
const goalField = ref<HTMLTextAreaElement | null>(null)

const isSwarm = computed(() => runChoice.value === 'swarm')
const ready = computed(() => goal.value.trim().length > 0)

// Once the person writes a goal, the sentence under the field has done its
// job: the footer already promises the work will show in Work.
watch(goal, (text) => {
  if (text.trim()) goalError.value = null
})

// The project follows the shell's selection. With one project it is that
// one; with several and none selected the form asks.
const needsProjectPick = computed(() => !auth.selectedProjectId && auth.projects.length > 1)
const projectForRun = computed(() => {
  if (auth.selectedProjectId) return auth.selectedProjectId
  if (auth.projects.length === 1) return auth.projects[0].project.id
  return projectId.value
})

function syncFromStore(): void {
  goal.value = ui.newWorkGoal
  runChoice.value = ui.newWorkMode === 'swarm' ? 'swarm' : 'triage'
  budgetUsd.value = null
  criteria.value = ['']
  rosterTemplate.value = 'standard'
  swarmBudget.value = 40
  swarmMaxClaims.value = 30
  swarmWallClock.value = 4
  swarmJoin.value = 'internal_only'
  projectId.value = auth.projects[0]?.project.id ?? ''
  goalError.value = null
  submitError.value = null
}

// The goal field takes focus once the Modal has moved focus into the dialog.
async function focusGoal(): Promise<void> {
  await nextTick()
  goalField.value?.focus()
}

watch(
  () => ui.newWorkOpen,
  async (open) => {
    if (!open) return
    syncFromStore()
    await focusGoal()
  },
  { immediate: true, flush: 'post' },
)

function nextKey(): string {
  if (typeof crypto !== 'undefined' && typeof crypto.randomUUID === 'function') {
    return `run_${crypto.randomUUID()}`
  }
  return `run_${Date.now()}_${Math.random().toString(36).slice(2)}`
}

async function submitForm(): Promise<void> {
  const trimmedGoal = goal.value.trim()
  if (!trimmedGoal) {
    goalError.value = 'Describe the work to queue it.'
    return
  }
  const project = projectForRun.value
  if (!project) {
    submitError.value = 'Select a project.'
    return
  }
  goalError.value = null
  submitError.value = null

  // Only what the person chose goes on the wire: no gate policy is sent
  // unless they change one, which the form cannot offer yet.
  let body: ChainStartRequest | SwarmStartRequest
  if (isSwarm.value) {
    const cleanCriteria = criteria.value.map((c) => c.trim()).filter((c) => c.length > 0)
    if (cleanCriteria.length === 0) {
      submitError.value = 'Add at least one acceptance criterion.'
      return
    }
    body = {
      project,
      mode: 'swarm',
      goal: trimmedGoal,
      source: 'console',
      criteria: cleanCriteria,
      roster: { template: rosterTemplate.value },
      bounds: {
        budget_usd: swarmBudget.value,
        max_claims: swarmMaxClaims.value,
        wall_clock_h: swarmWallClock.value,
      },
      join: swarmJoin.value,
    }
  } else {
    const pipeline: ChainPipeline = runChoice.value === 'swarm' ? 'triage' : runChoice.value
    body = {
      project,
      mode: 'chain',
      goal: trimmedGoal,
      source: 'console',
      pipeline,
      budget_usd: budgetUsd.value,
    }
  }

  busy.value = true
  try {
    const res = await controlPlane.POST('/runs', {
      params: { header: { 'Idempotency-Key': nextKey() } },
      body,
    })
    if (res.response.ok && res.data) {
      shell.notifyWorkChanged()
      ui.closeNewWork()
      ui.toast(isSwarm.value ? 'Swarm started' : 'Run queued', 'done')
      emit('created', res.data)
      return
    }
    const problem = res.error as { detail?: string } | undefined
    submitError.value =
      problem?.detail ?? (isSwarm.value ? 'Could not start swarm.' : 'Could not queue run.')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal
    :open="ui.newWorkOpen"
    :top="isSwarm ? 40 : undefined"
    title="New work item"
    size="lg"
    data-testid="new-work-modal"
    @close="ui.closeNewWork()"
  >
    <form
      id="new-work-form"
      class="new-work-form"
      data-testid="new-work-form"
      novalidate
      @submit.prevent="submitForm"
    >
      <div v-if="needsProjectPick" class="field field-row">
        <label class="field-label" for="new-work-project">Project</label>
        <select
          id="new-work-project"
          v-model="projectId"
          class="input"
          data-testid="new-work-project"
        >
          <option v-for="entry in auth.projects" :key="entry.project.id" :value="entry.project.id">
            {{ entry.project.name }}
          </option>
        </select>
      </div>

      <div class="field">
        <label class="field-label" for="new-work-goal" data-testid="new-work-goal-label">
          What should the factory build?
        </label>
        <textarea
          id="new-work-goal"
          ref="goalField"
          v-model="goal"
          class="goal"
          data-testid="new-work-goal"
          placeholder="Describe the work to queue it."
        ></textarea>
        <p v-if="goalError" class="field-error" data-testid="new-work-goal-error">
          {{ goalError }}
        </p>
      </div>

      <div class="field how" role="group" aria-labelledby="new-work-how">
        <span id="new-work-how" class="option-label" data-testid="new-work-how">How to run it</span>
        <div class="choices">
          <button
            v-for="choice in CHOICES"
            :key="choice.value"
            type="button"
            class="choice"
            :class="{ 'is-on': runChoice === choice.value }"
            :aria-pressed="runChoice === choice.value"
            :data-testid="`new-work-mode-${choice.value}`"
            @click="runChoice = choice.value"
          >
            <span class="choice-label" :data-testid="`new-work-choice-${choice.value}-label`">
              {{ choice.label }}
            </span>
            <span class="choice-sub" :data-testid="`new-work-choice-${choice.value}-sub`">
              {{ choice.graph }}
            </span>
          </button>
        </div>
      </div>

      <ChainOptions v-if="!isSwarm" v-model:budget="budgetUsd" />

      <SwarmOptions
        v-else
        v-model:criteria="criteria"
        v-model:roster="rosterTemplate"
        v-model:budget="swarmBudget"
        v-model:claims="swarmMaxClaims"
        v-model:wall-clock="swarmWallClock"
        v-model:join="swarmJoin"
      />

      <p v-if="submitError" class="field-error" data-testid="new-work-submit-error">
        {{ submitError }}
      </p>
    </form>

    <template #footer>
      <span class="foot-note" data-testid="new-work-foot-note">
        {{ ready ? 'You will see it in Work right away.' : 'Describe the work to queue it.' }}
      </span>
      <button
        type="button"
        class="foot-btn"
        data-testid="new-work-cancel"
        @click="ui.closeNewWork()"
      >
        Cancel
      </button>
      <button
        type="submit"
        form="new-work-form"
        class="foot-btn foot-submit"
        :class="{ 'is-ready': ready, 'is-swarm': isSwarm }"
        data-testid="new-work-submit"
        :disabled="busy"
      >
        {{ isSwarm ? 'Start swarm' : 'Queue run' }}
      </button>
    </template>
  </Modal>
</template>

<style scoped>
.new-work-form {
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.field {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.field-label {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.option-label {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-primary);
}

.goal {
  width: 100%;
  min-height: 110px;
  padding: 11px 13px;
  border-radius: var(--radius-9);
  border: 1px solid var(--line-strong);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: 14px;
  line-height: 1.5;
  resize: vertical;
  outline: none;
}

.goal:focus-visible {
  outline: 2px solid var(--ink-secondary);
  outline-offset: 2px;
}

/* the Project select, shown when several projects exist and none is selected:
   the dialog's own label-and-control row, as the spending limit (P:2466) */
.field-row {
  flex-direction: row;
  align-items: center;
  gap: 12px;
}

.field-row .input {
  flex: 1;
  min-width: 0;
  width: auto;
}

.input {
  width: 100%;
  padding: var(--space-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-size: var(--text-sm);
}

.how {
  gap: 8px;
}

.choices {
  display: grid;
  grid-template-columns: repeat(5, minmax(0, 1fr));
  gap: 8px;
}

.choice {
  cursor: pointer;
  display: flex;
  flex-direction: column;
  gap: 4px;
  text-align: left;
  padding: 10px 12px;
  border-radius: var(--radius-9);
  border: 1px solid var(--line);
  background: transparent;
  color: var(--ink-primary);
  font-family: inherit;
}

.choice.is-on {
  border-color: var(--ink-primary);
  background: var(--ground-canvas);
}

.choice-label {
  font-size: var(--text-md);
  font-weight: 600;
}

.choice-sub {
  font-size: var(--text-xs);
  line-height: 1.4;
  color: var(--ink-muted);
}

.field-error {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.foot-note {
  flex: 1;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.foot-btn {
  cursor: pointer;
  padding: 8px 14px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line-strong);
  background: none;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-md);
  font-weight: 500;
}

.foot-submit {
  padding: 8px 16px;
  font-weight: 600;
  background: var(--ground-raised);
  color: var(--ink-secondary);
}

.foot-submit.is-ready {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.foot-submit.is-swarm {
  border: none;
  background: var(--ink-primary);
  color: var(--ground-canvas);
}
</style>
