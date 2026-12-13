<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'

type Run = components['schemas']['Run']
type GatePolicy = 'always_asks' | 'asks_if_unsure' | 'does_not_stop'
type DecidingRole =
  'owner' | 'tech_lead' | 'product_owner' | 'developer' | 'designer' | 'qa' | 'viewer'
type ChainPipeline = 'triage' | 'default' | 'default-research' | 'seeded'
type RunSelection = ChainPipeline | 'swarm'

interface GateTile {
  gate: string
  label: string
  policy: GatePolicy
  deciding_role: DecidingRole
}

const emit = defineEmits<{
  created: [run: Run]
}>()

const auth = useAuthStore()
const shell = useShellStore()
const ui = useUiStore()

const goal = ref('')
const projectId = ref('')
const runSelection = ref<RunSelection>('triage')
const budgetUsd = ref<number | null>(null)
const gateTiles = ref<GateTile[]>([
  { gate: 'clarify', label: 'Clarify', policy: 'always_asks', deciding_role: 'product_owner' },
  {
    gate: 'gate.architecture',
    label: 'Architecture',
    policy: 'always_asks',
    deciding_role: 'tech_lead',
  },
  { gate: 'gate.plan', label: 'Plan', policy: 'always_asks', deciding_role: 'tech_lead' },
  { gate: 'gate.merge', label: 'Merge', policy: 'always_asks', deciding_role: 'tech_lead' },
])

const criteria = ref<string[]>(['All unit and integration tests pass'])
const rosterTemplate = ref<'standard' | 'lean' | 'research_heavy'>('standard')
const swarmBudget = ref<20 | 40 | 80>(20)
const swarmMaxClaims = ref<20 | 30 | 60>(20)
const swarmWallClock = ref<2 | 4 | 8>(2)
const swarmJoin = ref<'internal_only' | 'also_connected_agents'>('internal_only')

const busy = ref(false)
const goalError = ref<string | null>(null)
const submitError = ref<string | null>(null)

const isSwarm = computed(() => runSelection.value === 'swarm')

function syncFromStore(): void {
  goal.value = ui.newWorkGoal
  runSelection.value = ui.newWorkMode === 'swarm' ? 'swarm' : 'triage'
  projectId.value = auth.selectedProjectId ?? auth.projects[0]?.project.id ?? ''
  goalError.value = null
  submitError.value = null
}

watch(
  () => ui.newWorkOpen,
  (open) => {
    if (open) syncFromStore()
  },
  { immediate: true },
)

function addCriterion(): void {
  criteria.value.push('')
}

function removeCriterion(index: number): void {
  if (criteria.value.length <= 1) return
  criteria.value.splice(index, 1)
}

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
  if (!projectId.value) {
    submitError.value = 'Select a project.'
    return
  }
  goalError.value = null
  submitError.value = null

  if (isSwarm.value) {
    const cleanCriteria = criteria.value.map((c) => c.trim()).filter((c) => c.length > 0)
    if (cleanCriteria.length === 0) {
      submitError.value = 'Add at least one acceptance criterion.'
      return
    }

    busy.value = true
    try {
      const res = await controlPlane.POST('/runs', {
        params: { header: { 'Idempotency-Key': nextKey() } },
        body: {
          project: projectId.value,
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
        },
      })
      if (res.response.ok && res.data) {
        shell.notifyWorkChanged()
        ui.closeNewWork()
        ui.toast('Swarm started', 'done')
        emit('created', res.data)
        return
      }
      const problem = res.error as { detail?: string; code?: string } | undefined
      submitError.value = problem?.detail ?? 'Could not start swarm.'
    } finally {
      busy.value = false
    }
    return
  }

  const chainPipeline: ChainPipeline =
    runSelection.value === 'swarm' ? 'triage' : runSelection.value

  busy.value = true
  try {
    const res = await controlPlane.POST('/runs', {
      params: { header: { 'Idempotency-Key': nextKey() } },
      body: {
        project: projectId.value,
        mode: 'chain',
        goal: trimmedGoal,
        source: 'console',
        pipeline: chainPipeline,
        budget_usd: budgetUsd.value,
        gate_overrides: gateTiles.value.map((tile) => ({
          gate: tile.gate,
          policy: tile.policy,
          deciding_role: tile.deciding_role,
        })),
      },
    })
    if (res.response.ok && res.data) {
      shell.notifyWorkChanged()
      ui.closeNewWork()
      ui.toast('Run queued', 'done')
      emit('created', res.data)
      return
    }
    const problem = res.error as { detail?: string } | undefined
    submitError.value = problem?.detail ?? 'Could not queue run.'
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <div v-if="ui.newWorkOpen" class="modal-backdrop" data-testid="new-work-modal">
    <div class="modal-card" role="dialog" aria-modal="true" aria-labelledby="new-work-title">
      <header class="modal-header">
        <h2 id="new-work-title">New work item</h2>
        <button
          type="button"
          class="close-btn"
          data-testid="new-work-close"
          aria-label="Close"
          @click="ui.closeNewWork()"
        >
          ×
        </button>
      </header>

      <form class="modal-form" @submit.prevent="submitForm">
        <label class="field">
          <span class="field-label">Project</span>
          <select v-model="projectId" class="input" data-testid="new-work-project">
            <option
              v-for="entry in auth.projects"
              :key="entry.project.id"
              :value="entry.project.id"
            >
              {{ entry.project.name }}
            </option>
          </select>
        </label>

        <label class="field">
          <span class="field-label">What should the factory build?</span>
          <textarea
            v-model="goal"
            rows="3"
            class="input"
            data-testid="new-work-goal"
            placeholder="Describe the change or paste an issue link…"
          />
          <span v-if="goalError" class="field-error" data-testid="new-work-goal-error">
            {{ goalError }}
          </span>
        </label>

        <fieldset class="field">
          <legend class="field-label">How to run it</legend>
          <div class="pill-row">
            <button
              type="button"
              class="choice-pill"
              :class="{ active: runSelection === 'triage' }"
              data-testid="new-work-mode-triage"
              @click="runSelection = 'triage'"
            >
              Let Kroker pick
            </button>
            <button
              type="button"
              class="choice-pill"
              :class="{ active: runSelection === 'default' }"
              data-testid="new-work-mode-default"
              @click="runSelection = 'default'"
            >
              Standard
            </button>
            <button
              type="button"
              class="choice-pill"
              :class="{ active: runSelection === 'default-research' }"
              data-testid="new-work-mode-default-research"
              @click="runSelection = 'default-research'"
            >
              Research first
            </button>
            <button
              type="button"
              class="choice-pill"
              :class="{ active: runSelection === 'seeded' }"
              data-testid="new-work-mode-seeded"
              @click="runSelection = 'seeded'"
            >
              Code only
            </button>
            <button
              type="button"
              class="choice-pill"
              :class="{ active: runSelection === 'swarm' }"
              data-testid="new-work-mode-swarm"
              @click="runSelection = 'swarm'"
            >
              Swarm
            </button>
          </div>
        </fieldset>

        <template v-if="!isSwarm">
          <fieldset class="field">
            <legend class="field-label">Spending limit</legend>
            <div class="pill-row">
              <button
                type="button"
                class="choice-pill"
                :class="{ active: budgetUsd === null }"
                data-testid="new-work-budget-none"
                @click="budgetUsd = null"
              >
                No limit
              </button>
              <button
                type="button"
                class="choice-pill"
                :class="{ active: budgetUsd === 10 }"
                data-testid="new-work-budget-10"
                @click="budgetUsd = 10"
              >
                $10
              </button>
              <button
                type="button"
                class="choice-pill"
                :class="{ active: budgetUsd === 20 }"
                data-testid="new-work-budget-20"
                @click="budgetUsd = 20"
              >
                $20
              </button>
            </div>
            <span v-if="budgetUsd !== null" class="note">
              The run pauses and asks before going over ${{ budgetUsd }}.
            </span>
          </fieldset>

          <fieldset class="field">
            <legend class="field-label">Gates (this run only)</legend>
            <div class="gate-grid">
              <div v-for="tile in gateTiles" :key="tile.gate" class="gate-tile">
                <div class="gate-top">
                  <strong>{{ tile.label }}</strong>
                  <span class="muted">{{ tile.deciding_role }}</span>
                </div>
                <select
                  v-model="tile.policy"
                  class="input"
                  :data-testid="`gate-policy-${tile.gate}`"
                >
                  <option value="always_asks">Always asks</option>
                  <option value="asks_if_unsure">Asks if unsure</option>
                  <option value="does_not_stop">Does not stop</option>
                </select>
              </div>
            </div>
          </fieldset>
        </template>

        <template v-else>
          <fieldset class="field">
            <legend class="field-label">Acceptance criteria</legend>
            <div class="criteria-list">
              <div v-for="(_, idx) in criteria" :key="idx" class="criteria-row">
                <input
                  v-model="criteria[idx]"
                  type="text"
                  class="input"
                  :data-testid="`swarm-criterion-${idx}`"
                  placeholder="Criterion of done…"
                />
                <button
                  v-if="criteria.length > 1"
                  type="button"
                  class="choice-pill"
                  @click="removeCriterion(idx)"
                >
                  Remove
                </button>
              </div>
              <button
                type="button"
                class="choice-pill"
                data-testid="swarm-add-criterion"
                @click="addCriterion"
              >
                + Add criterion
              </button>
            </div>
          </fieldset>

          <div class="swarm-grid">
            <label class="field">
              <span class="field-label">Roster</span>
              <select v-model="rosterTemplate" class="input" data-testid="swarm-roster">
                <option value="standard">Standard</option>
                <option value="lean">Lean</option>
                <option value="research_heavy">Research heavy</option>
              </select>
            </label>
            <label class="field">
              <span class="field-label">Budget</span>
              <select v-model.number="swarmBudget" class="input" data-testid="swarm-budget">
                <option :value="20">$20</option>
                <option :value="40">$40</option>
                <option :value="80">$80</option>
              </select>
            </label>
            <label class="field">
              <span class="field-label">Max claims</span>
              <select v-model.number="swarmMaxClaims" class="input" data-testid="swarm-claims">
                <option :value="20">20</option>
                <option :value="30">30</option>
                <option :value="60">60</option>
              </select>
            </label>
            <label class="field">
              <span class="field-label">Wall clock</span>
              <select v-model.number="swarmWallClock" class="input" data-testid="swarm-wall-clock">
                <option :value="2">2h</option>
                <option :value="4">4h</option>
                <option :value="8">8h</option>
              </select>
            </label>
          </div>

          <label class="field">
            <span class="field-label">Who may join</span>
            <select v-model="swarmJoin" class="input" data-testid="swarm-join">
              <option value="internal_only">Internal agents only</option>
              <option value="also_connected_agents">Internal + connected agents</option>
            </select>
          </label>
        </template>

        <div v-if="submitError" class="field-error" data-testid="new-work-submit-error">
          {{ submitError }}
        </div>

        <footer class="modal-footer">
          <span class="note">You will see it in Work right away.</span>
          <button type="submit" class="submit-btn" data-testid="new-work-submit" :disabled="busy">
            {{ isSwarm ? 'Start swarm' : 'Queue run' }}
          </button>
        </footer>
      </form>
    </div>
  </div>
</template>

<style scoped>
.modal-backdrop {
  position: fixed;
  inset: 0;
  z-index: 40;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: var(--space-4);
  background: var(--ground-scrim, var(--ground-canvas));
}

.modal-card {
  width: min(680px, 100%);
  max-height: 90vh;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
  padding: var(--space-5);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  color: var(--ink-primary);
}

.modal-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
}

.modal-header h2 {
  margin: 0;
  font-size: var(--text-lg);
}

.close-btn {
  border: none;
  background: transparent;
  color: var(--ink-secondary);
  font-size: var(--text-lg);
  cursor: pointer;
}

.modal-form {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}

.field {
  border: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
}

.field-label {
  font-size: var(--text-xs);
  font-weight: 500;
  color: var(--ink-secondary);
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

.pill-row {
  display: flex;
  flex-wrap: wrap;
  gap: var(--space-2);
}

.choice-pill {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--ink-secondary);
  cursor: pointer;
  font-size: var(--text-xs);
}

.choice-pill.active {
  border-color: var(--accent-primary);
  color: var(--ink-primary);
}

.gate-grid,
.swarm-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
  gap: var(--space-2);
}

.gate-tile {
  display: flex;
  flex-direction: column;
  gap: var(--space-1);
  padding: var(--space-2);
  border: 1px solid var(--line-subtle);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  font-size: var(--text-xs);
}

.gate-top {
  display: flex;
  justify-content: space-between;
  gap: var(--space-1);
}

.criteria-list {
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}

.criteria-row {
  display: flex;
  gap: var(--space-2);
}

.note,
.muted {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.field-error {
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.modal-footer {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: var(--space-2);
  padding-top: var(--space-2);
  border-top: 1px solid var(--line-subtle);
}

.submit-btn {
  padding: var(--space-2) var(--space-4);
  border: 1px solid var(--accent-primary);
  border-radius: var(--radius-sm);
  background: var(--ground-canvas);
  color: var(--accent-primary);
  cursor: pointer;
  font-size: var(--text-sm);
}
</style>
