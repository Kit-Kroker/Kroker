<script setup lang="ts">
// T1704 (v14 §4.2, the four "(Swarm)" rows; FR-SWM-001; P:2441-2481): the
// swarm form's options inside New work item — the criteria, the roster, the
// bounds and who may join. Six models, bound by the dialog; on their own
// when nothing binds them.

type Roster = 'standard' | 'lean' | 'research_heavy'
type Join = 'internal_only' | 'also_connected_agents'

const criteria = defineModel<string[]>('criteria', { required: true })
const roster = defineModel<Roster>('roster', { required: true })
const budget = defineModel<20 | 40 | 80>('budget', { required: true })
const claims = defineModel<20 | 30 | 60>('claims', { required: true })
const wallClock = defineModel<2 | 4 | 8>('wall-clock', { required: true })
const join = defineModel<Join>('join', { required: true })

// The spec's names for the three roster templates. The wire lists no
// template's entries, so a card says its name and nothing more (FR-X-018).
const ROSTERS: ReadonlyArray<{ id: Roster; label: string }> = [
  { id: 'standard', label: 'Standard roster' },
  { id: 'lean', label: 'Lean roster' },
  { id: 'research_heavy', label: 'Research-heavy' },
]

const BUDGETS: ReadonlyArray<20 | 40 | 80> = [20, 40, 80]
const CLAIMS: ReadonlyArray<20 | 30 | 60> = [20, 30, 60]
const WALLS: ReadonlyArray<2 | 4 | 8> = [2, 4, 8]

const JOINS: ReadonlyArray<{ id: Join; label: string }> = [
  { id: 'internal_only', label: 'Internal roles only' },
  { id: 'also_connected_agents', label: "Also people's connected agents" },
]

function setCriterion(index: number, event: Event): void {
  const value = (event.target as HTMLInputElement).value
  criteria.value = criteria.value.map((c, i) => (i === index ? value : c))
}

function addCriterion(): void {
  criteria.value = [...criteria.value, '']
}

function removeCriterion(index: number): void {
  criteria.value = criteria.value.filter((_, i) => i !== index)
}
</script>

<template>
  <div class="swarm-options" data-testid="swarm-options">
    <section class="part">
      <span class="part-label" data-testid="swarm-criteria-title">Acceptance criteria</span>
      <span class="hint" data-testid="swarm-criteria-note">
        The swarm is done when Kroker or a person verifies every one. Agents only say "done".
      </span>
      <div class="criteria-list" data-testid="swarm-criteria">
        <div
          v-for="(_, index) in criteria"
          :key="index"
          class="criterion-row"
          :data-testid="`swarm-row-${index + 1}`"
        >
          <span class="criterion-n">{{ index + 1 }}</span>
          <input
            class="criterion-input"
            type="text"
            aria-label="Criterion"
            :value="criteria[index]"
            :data-testid="`swarm-criterion-${index + 1}`"
            @input="setCriterion(index, $event)"
          />
          <button
            type="button"
            class="criterion-x"
            aria-label="Remove criterion"
            :data-testid="`swarm-remove-${index + 1}`"
            @click="removeCriterion(index)"
          >
            ×
          </button>
        </div>
      </div>
      <button type="button" class="add" data-testid="swarm-add-criterion" @click="addCriterion">
        + Add a criterion
      </button>
    </section>

    <section class="part">
      <span class="part-label">Agent roster</span>
      <div class="roster" role="group" aria-label="Agent roster" data-testid="swarm-roster">
        <button
          v-for="template in ROSTERS"
          :key="template.id"
          type="button"
          class="roster-card"
          :class="{ 'is-on': roster === template.id }"
          :aria-pressed="roster === template.id"
          :data-testid="`swarm-roster-${template.id}`"
          @click="roster = template.id"
        >
          {{ template.label }}
        </button>
      </div>
    </section>

    <div class="bounds">
      <div class="bound">
        <span class="part-label" :data-testid="`swarm-label-budget`">Budget</span>
        <div class="segment" role="group" aria-label="Budget" data-testid="swarm-bound-budget">
          <button
            v-for="option in BUDGETS"
            :key="option"
            type="button"
            class="segment-btn"
            :class="{ 'is-on': budget === option }"
            :aria-pressed="budget === option"
            :data-testid="`swarm-budget-${option}`"
            @click="budget = option"
          >
            ${{ option }}
          </button>
        </div>
      </div>
      <div class="bound">
        <span class="part-label" :data-testid="`swarm-label-claims`">Max claims</span>
        <div class="segment" role="group" aria-label="Max claims" data-testid="swarm-bound-claims">
          <button
            v-for="option in CLAIMS"
            :key="option"
            type="button"
            class="segment-btn"
            :class="{ 'is-on': claims === option }"
            :aria-pressed="claims === option"
            :data-testid="`swarm-claims-${option}`"
            @click="claims = option"
          >
            {{ option }}
          </button>
        </div>
      </div>
      <div class="bound">
        <span class="part-label" :data-testid="`swarm-label-wall`">Wall-clock</span>
        <div class="segment" role="group" aria-label="Wall-clock" data-testid="swarm-bound-wall">
          <button
            v-for="option in WALLS"
            :key="option"
            type="button"
            class="segment-btn"
            :class="{ 'is-on': wallClock === option }"
            :aria-pressed="wallClock === option"
            :data-testid="`swarm-wall-clock-${option}`"
            @click="wallClock = option"
          >
            {{ option }}h
          </button>
        </div>
      </div>
    </div>

    <div class="join">
      <span class="part-label">Who may join</span>
      <div class="join-pills" role="group" aria-label="Who may join" data-testid="swarm-join">
        <button
          v-for="choice in JOINS"
          :key="choice.id"
          type="button"
          class="join-btn"
          :class="{ 'is-on': join === choice.id }"
          :aria-pressed="join === choice.id"
          :data-testid="`swarm-join-${choice.id}`"
          @click="join = choice.id"
        >
          {{ choice.label }}
        </button>
      </div>
    </div>

    <p class="foot" data-testid="swarm-foot-note">
      The swarm stops at the first bound reached. A swarm ends at the same merge gate as a chain.
    </p>
  </div>
</template>

<style scoped>
.swarm-options {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px 16px;
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  border: 1px solid var(--line);
  color: var(--ink-primary);
}

.part {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.part-label {
  font-size: var(--text-sm);
  font-weight: 600;
  color: var(--ink-primary);
}

.hint {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.criteria-list {
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.criterion-row {
  display: flex;
  align-items: center;
  gap: 6px;
}

.criterion-n {
  width: 16px;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.criterion-input {
  flex: 1;
  min-width: 0;
  padding: 6px 9px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-sm);
}

.criterion-x {
  cursor: pointer;
  width: 26px;
  height: 26px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line);
  background: none;
  color: var(--ink-muted);
}

.add {
  align-self: flex-start;
  cursor: pointer;
  padding: 4px 10px;
  border-radius: var(--radius-6);
  border: 1px dashed var(--line-strong);
  background: none;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-xs);
}

.roster {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 6px;
}

.roster-card {
  cursor: pointer;
  text-align: left;
  padding: 8px 10px;
  border-radius: var(--radius-md);
  border: 1px solid var(--line);
  background: transparent;
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-sm);
  font-weight: 600;
}

.roster-card.is-on {
  border-color: var(--ink-primary);
  background: var(--ground-canvas);
}

.bounds {
  display: flex;
  flex-wrap: wrap;
  gap: 14px;
}

.bound {
  display: flex;
  align-items: center;
  gap: 6px;
}

.segment {
  display: flex;
  padding: 2px;
  gap: 2px;
  border-radius: var(--radius-7);
  border: 1px solid var(--line);
}

.segment-btn {
  cursor: pointer;
  padding: 3px 9px;
  border: none;
  border-radius: var(--radius-5);
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-xs);
}

.segment-btn.is-on {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.join {
  display: flex;
  align-items: center;
  flex-wrap: wrap;
  gap: 8px;
}

.join-pills {
  display: flex;
  gap: 6px;
}

.join-btn {
  cursor: pointer;
  padding: 4px 10px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line);
  background: transparent;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-xs);
}

.join-btn.is-on {
  background: var(--ink-primary);
  color: var(--ink-inverse);
}

.foot {
  margin: 0;
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-muted);
}
</style>
