<script setup lang="ts">
import type { components } from '../../api/generated/control-plane/schema'
import { decisionKind, gateBadge, stepInfo } from './steps.adapter'

type Stage = components['schemas']['Pipeline']['stages'][number]
type Step = Stage['steps'][number]
type Routing = components['schemas']['Routing']
type Mapping = components['schemas']['Deciders']['mappings'][number]

const props = defineProps<{
  stages: Stage[]
  selectedKey: string | null
  routing: Routing | null
  mappings: Mapping[]
  canJudge: boolean
}>()
defineEmits<{ select: [key: string]; add: [stage: Stage['stage']] }>()

const PHASES: Record<Stage['stage'], [string, string]> = {
  understand: ['Understand', 'what is asked'],
  design: ['Design', 'how to build it'],
  build: ['Build', 'code and checks'],
  ship: ['Ship', 'merge and release'],
}

function who(step: Step): string {
  const info = stepInfo(step.key)
  if (info.kind !== 'agent') return info.doneBy
  const role = info.roles[0]
  if (!role) return step.who
  const model = props.routing?.items.find((e) => e.role === role)?.model
  return model ? `${role} · ${model}` : role
}

function badge(step: Step): string {
  const kind = decisionKind(step.key)
  return gateBadge(step, props.mappings.find((m) => m.decision_kind === kind)?.role)
}

function marks(step: Step): string {
  const info = stepInfo(step.key)
  return [info.loop ? '↻ up to 2 revisions' : '', info.mark, step.shadow ? 'shadow' : '']
    .filter(Boolean)
    .join(' · ')
}

// The ADR-6 check is the server's; the code card only points at it.
function flag(step: Step): string {
  if (!stepInfo(step.key).roles.includes('dev')) return ''
  return props.routing?.check.findings.find((f) => f.role !== 'dev')?.detail ?? ''
}
</script>

<template>
  <div class="phases">
    <div class="legend" data-testid="phase-legend">
      <span><i class="dot is-agent" />agent</span>
      <span><i class="dot" />automatic</span>
      <span>✋ a person decides</span>
      <span><i class="dashed" />shadow: watches, does not decide</span>
    </div>

    <div class="columns">
      <template v-for="(stage, index) in stages" :key="stage.stage">
        <span v-if="index > 0" class="arrow" aria-hidden="true" data-testid="phase-arrow">→</span>
        <section class="column" :data-testid="`phase-${stage.stage}`">
          <header class="head">
            <span class="label">{{ PHASES[stage.stage][0] }}</span>
            <span class="sub">{{ PHASES[stage.stage][1] }}</span>
          </header>
          <button
            v-for="step in stage.steps"
            :key="step.key"
            type="button"
            class="card"
            :class="{ 'is-shadow': step.shadow }"
            :aria-pressed="selectedKey === step.key"
            :data-testid="`step-${step.key}`"
            @click="$emit('select', step.key)"
          >
            <span class="top">
              <i class="dot" :class="{ 'is-agent': stepInfo(step.key).kind === 'agent' }" />
              <span class="name" :data-testid="`step-name-${step.key}`">
                {{ stepInfo(step.key).name }}
              </span>
              <span
                v-if="flag(step)"
                class="flag"
                :title="flag(step)"
                :data-testid="`step-flag-${step.key}`"
                >●</span
              >
            </span>
            <span class="who" :title="who(step)" :data-testid="`step-who-${step.key}`">{{
              who(step)
            }}</span>
            <span v-if="badge(step)" class="gate" :data-testid="`step-gate-${step.key}`">
              {{ badge(step) }}
            </span>
            <span v-if="marks(step)" class="marks" :data-testid="`step-marks-${step.key}`">
              {{ marks(step) }}
            </span>
          </button>
          <button
            v-if="canJudge"
            type="button"
            class="add"
            title="Add a step here"
            :data-testid="`add-step-${stage.stage}`"
            @click="$emit('add', stage.stage)"
          >
            + Add a step
          </button>
        </section>
      </template>
    </div>

    <p class="note">
      Click a step to see who does it and who decides. Changes go into a draft; Publish makes a new
      version for new runs. Wiring and data types live in Detailed.
    </p>
  </div>
</template>

<style scoped>
.phases {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.legend {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.legend span {
  display: flex;
  align-items: center;
  gap: 6px;
}

.dot {
  flex: none;
  width: 8px;
  height: 8px;
  border: 1.5px solid var(--ink-muted);
  border-radius: 2px;
}

.dot.is-agent {
  border: 0;
  border-radius: var(--radius-round);
  background: var(--status-running);
}

.dashed {
  width: 14px;
  height: 9px;
  border: 1px dashed var(--ink-muted);
  border-radius: var(--radius-3);
}

.phases {
  container-type: inline-size;
}

.columns {
  display: flex;
  align-items: stretch;
}

.column {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px;
  border: 1px solid var(--line);
  border-radius: 12px;
  background: var(--ground-shell);
}

.arrow {
  flex: none;
  width: 22px;
  display: flex;
  align-items: center;
  justify-content: center;
  color: var(--ink-muted);
  font-size: var(--text-14);
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 0 8px;
  padding: 0 2px 4px;
}

.label {
  font-size: var(--text-sm);
  font-weight: 600;
  letter-spacing: 0.04em;
  text-transform: uppercase;
  color: var(--ink-secondary);
}

.sub {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.card {
  display: flex;
  flex-direction: column;
  gap: 5px;
  min-width: 0;
  padding: 10px 12px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font: inherit;
  text-align: left;
  cursor: pointer;
}

.card.is-shadow {
  border-style: dashed;
}

.card[aria-pressed='true'] {
  border-color: var(--ink-primary);
  background: var(--ground-raised);
}

.top {
  display: flex;
  align-items: center;
  gap: 7px;
}

.name {
  min-width: 0;
  overflow-wrap: break-word;
  font-size: var(--text-14);
  font-weight: 600;
}

.flag {
  margin-left: auto;
  font-size: var(--text-10);
  color: var(--status-failed);
}

.who {
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.gate {
  align-self: flex-start;
  padding: 2px 7px;
  border-radius: 5px;
  background: var(--status-waiting-tint);
  color: var(--status-waiting);
  font-size: var(--text-xs);
  font-weight: 500;
}

.marks {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.add {
  padding: 6px;
  border: 1px dashed var(--line-strong);
  border-radius: var(--radius-md);
  background: none;
  color: var(--ink-muted);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

/* Beside the 400px panel on a small desktop the four columns stay, tighter. */
@container (max-width: 700px) {
  .column {
    padding: 8px;
  }

  .arrow {
    width: 12px;
  }

  .card {
    padding: 10px 8px;
  }

  .top {
    gap: 5px;
  }

  .name {
    font-size: var(--text-md);
  }
}

.note {
  max-width: 900px;
  margin: 0;
  font-size: var(--text-sm);
  line-height: 1.5;
  color: var(--ink-muted);
}

/* NFR-P7-13, D3: narrow windows. */
@media (max-width: 1279px) {
  .columns {
    overflow-x: auto;
  }

  .column {
    min-width: 140px;
  }
}
</style>
