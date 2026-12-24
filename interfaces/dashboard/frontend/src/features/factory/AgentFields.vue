<script setup lang="ts">
import { computed } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import {
  disabledReason,
  offReason,
  packMatches,
  PACKS,
  ROWS,
  sourceWord,
  whereOptions,
  wordCount,
  type AgentKind,
  type Option,
  type Row,
  type SectionId,
} from './agents.adapter'

type Schemas = components['schemas']
type Source = Schemas['ModelSourcePage']['items'][number]

const props = defineProps<{
  section: SectionId
  config: Schemas['AgentConfig']
  draft: Schemas['AgentDraft'] | null
  /** The effective value per field: served, overlaid with the draft. */
  values: Record<string, unknown>
  exec: string
  kind: AgentKind
  sources: Source[]
  versions: Schemas['AgentVersion'][]
  canJudge: boolean
  busy: boolean
  errors: Record<string, string>
}>()

const emit = defineEmits<{
  patch: [row: string, changes: { field: string; value: unknown }[]]
}>()

interface Pill {
  value: string | number | null
  label: string
  pressed: boolean
  disabled: boolean
  reason: string | null
}

interface View extends Row {
  off: string | null
  source: string | null
  resettable: boolean
  resetTitle: string | undefined
  pills: Pill[]
  text: string
  checked: boolean
  lines: string[]
  note: { text: string; tone: 'failed' | 'waiting' | 'muted' } | null
}

const known = new Set(Object.values(ROWS).flatMap((rows) => rows.map((r) => r.field)))

/** A served field v14 §8.3 does not name is still shown, under its own name. */
const rows = computed<Row[]>(() => {
  if (props.section !== 'essentials') return ROWS[props.section]
  const extra = props.config.fields
    .filter((f) => !known.has(f.name))
    .map((f): Row => ({ field: f.name, label: f.name, hint: '', control: 'text' }))
  return [...ROWS.essentials, ...extra]
})

const changed = computed(
  () => new Set((props.draft?.changes ?? []).filter((c) => c.value !== null).map((c) => c.field)),
)

function optionsOf(row: Row): Option[] {
  if (row.field === 'source') return props.sources.map((s) => ({ value: s.id, label: s.id }))
  if (row.field === 'model') {
    const source = props.sources.find((s) => s.id === props.values.source)
    return (source?.models ?? []).map((m) => ({ value: m, label: m }))
  }
  if (row.field === 'where') return whereOptions(props.exec)
  return row.options ?? []
}

function pillsOf(row: Row): Pill[] {
  if (row.control !== 'seg' && row.control !== 'chips') return []
  const options = optionsOf(row)
  const value =
    row.field === 'harness' ? props.exec || undefined : (props.values[row.field] ?? undefined)
  const chosen: string[] =
    row.field === 'pack'
      ? packMatches(props.values)
      : value !== undefined
        ? ([] as unknown[]).concat(value).map(String)
        : props.values[row.field] === null
          ? ['null']
          : []
  // Budget none is served as null or as the word.
  if (row.field === 'budget' && chosen[0] === 'none') chosen[0] = 'null'
  const pills = options.map((o) => {
    const reason = disabledReason(row.field, o.value, props.kind.template)
    return {
      value: o.value,
      label: o.label,
      pressed: chosen.includes(String(o.value)),
      disabled: Boolean(reason) || Boolean(o.disabled),
      reason,
    }
  })
  const unlisted = chosen.filter((c) => !options.some((o) => String(o.value) === c))
  return [
    ...pills,
    ...(row.field === 'pack' ? [] : unlisted).map((c) => ({
      value: c,
      label: c,
      pressed: true,
      disabled: false,
      reason: null,
    })),
  ]
}

function linesOf(row: Row): string[] {
  const value = props.values[row.field]
  if (row.field === 'access_rules') {
    return props.config.rules
      .filter((r) => r.rule === 'escalate')
      .flatMap((r) =>
        Object.entries(r.verdicts).map(([harness, v]) => `${harness} · escalate → ${v}`),
      )
  }
  if (row.field === 'versions') {
    return props.versions.map(
      (v) => `${v.changed ?? v.id} · ${v.saved_at.slice(0, 10)}${v.live ? ' · live' : ''}`,
    )
  }
  if (value === undefined) return []
  if (row.field === 'eval_cases') return [`${value} cases`]
  return ([] as unknown[]).concat(value).map(String)
}

function noteOf(row: Row): View['note'] {
  if (row.field === 'model' && props.config.what_will_run.includes('same_family_as_dev')) {
    return {
      text: 'Same family as dev: a judge on the same weights tends to agree with it (ADR-6).',
      tone: 'failed',
    }
  }
  const prompt = props.values.prompt
  if (row.field === 'prompt' && typeof prompt === 'string' && wordCount(prompt) < 100) {
    return {
      text: 'Short prompts underperform: add the process, a checklist and an example.',
      tone: 'waiting',
    }
  }
  if (row.field === 'eval_cases' && props.values.eval_cases === 0) {
    return {
      text: 'No eval cases: changes to this agent are not checked. Add cases from past runs.',
      tone: 'waiting',
    }
  }
  if (row.field === 'pack') {
    const matches = packMatches(props.values)
    return matches.length ? { text: `Matches: ${matches.join(', ')}`, tone: 'muted' } : null
  }
  if (row.field === 'access_rules') {
    if (props.exec === 'opencode') {
      return {
        text: 'OpenCode enforces native rules only; escalate becomes deny.',
        tone: 'waiting',
      }
    }
    if (props.exec === 'cursor') {
      return {
        text: 'Cursor enforces none of these; with strict containment it refuses to run.',
        tone: 'waiting',
      }
    }
  }
  return null
}

const views = computed<View[]>(() =>
  rows.value.map((row) => {
    const served = props.config.fields.find((f) => f.name === row.field)
    const edited = changed.value.has(row.field)
    const off = offReason(row.field, props.exec, props.kind)
    const value = props.values[row.field]
    // A pack and the access rules are not fields of their own: no source to name.
    const sourceless = ['pack', 'access_rules', 'versions'].includes(row.field)
    return {
      ...row,
      off,
      source: off || sourceless ? null : sourceWord(edited ? 'edited' : served?.source),
      // The server says which served values can go back; a draft change always can.
      resettable: !off && props.canJudge && (edited || Boolean(served?.reset)),
      resetTitle: served?.reset,
      pills: pillsOf(row),
      text: value === undefined || value === null ? '' : String(value),
      checked: value === true,
      lines: row.control === 'info' ? linesOf(row) : [],
      note: off ? null : noteOf(row),
    }
  }),
)

const locked = (row: View): boolean => !props.canJudge || props.busy || Boolean(row.planned)

function choose(row: View, pill: Pill): void {
  const field = row.field
  if (field === 'pack') {
    emit(
      'patch',
      field,
      Object.entries(PACKS[pill.label]).map(([name, value]) => ({ field: name, value })),
    )
  } else if (row.control === 'chips') {
    const current = row.pills.filter((p) => p.pressed).map((p) => p.value)
    const value = pill.pressed ? current.filter((v) => v !== pill.value) : [...current, pill.value]
    emit('patch', field, [{ field, value }])
  } else if (field === 'source') {
    const models = props.sources.find((s) => s.id === pill.value)?.models ?? []
    const keeps = models.includes(String(props.values.model))
    emit('patch', field, [
      { field, value: pill.value },
      ...(keeps || !models.length ? [] : [{ field: 'model', value: models[0] }]),
    ])
  } else {
    // A null value resets a field, so "no budget" travels as the word.
    emit('patch', field, [{ field, value: pill.value ?? 'none' }])
  }
}

function type(row: View, event: Event): void {
  const value = (event.target as HTMLInputElement | HTMLTextAreaElement).value
  emit('patch', row.field, [{ field: row.field, value }])
}
</script>

<template>
  <div class="fields" data-testid="agent-fields">
    <div v-for="r in views" :key="r.field" class="row" :data-testid="`agent-row-${r.field}`">
      <div>
        <div class="label">{{ r.label }}</div>
        <div v-if="r.hint" class="hint">{{ r.hint }}</div>
      </div>

      <div class="control">
        <span v-if="r.off" class="off" :data-testid="`agent-off-${r.field}`">
          Not set here · {{ r.off }}
        </span>
        <template v-else>
          <div v-if="r.control === 'seg' || r.control === 'chips'" class="pills">
            <button
              v-for="p in r.pills"
              :key="String(p.value)"
              type="button"
              class="pill"
              :class="{ 'is-on': p.pressed }"
              :aria-pressed="p.pressed"
              :disabled="p.disabled || locked(r)"
              :title="p.reason ?? undefined"
              :data-testid="`agent-opt-${r.field}-${p.value}`"
              @click="choose(r, p)"
            >
              {{ p.label }}
            </button>
            <span v-if="!r.pills.length" class="off">
              {{ r.field === 'source' ? 'No source connected' : 'Pick a source first' }}
            </span>
          </div>
          <button
            v-else-if="r.control === 'toggle'"
            type="button"
            role="switch"
            class="switch"
            :class="{ 'is-on': r.checked }"
            :aria-checked="r.checked"
            :aria-label="r.label"
            :disabled="locked(r)"
            :data-testid="`agent-switch-${r.field}`"
            @click="$emit('patch', r.field, [{ field: r.field, value: !r.checked }])"
          >
            <span class="knob" />
          </button>
          <textarea
            v-else-if="r.control === 'text' || r.control === 'textarea'"
            class="input"
            :rows="r.control === 'textarea' ? 9 : 2"
            :value="r.text"
            :aria-label="r.label"
            :disabled="locked(r)"
            :data-testid="`agent-input-${r.field}`"
            @change="type(r, $event)"
          />
          <div v-else class="lines">
            <span v-for="line in r.lines" :key="line">{{ line }}</span>
            <span v-if="!r.lines.length" class="off">Not reported</span>
          </div>
        </template>
        <span
          v-if="r.note"
          class="note"
          :class="`is-${r.note.tone}`"
          :data-testid="`agent-note-${r.field}`"
        >
          {{ r.note.text }}
        </span>
        <span
          v-if="errors[r.field]"
          role="alert"
          class="note is-failed"
          :data-testid="`agent-error-${r.field}`"
        >
          {{ errors[r.field] }}
        </span>
      </div>

      <div class="origin">
        <span
          v-if="r.source"
          class="source"
          :class="{ 'is-edited': r.source === 'edited' }"
          :data-testid="`agent-src-${r.field}`"
        >
          {{ r.source }}
        </span>
        <button
          v-if="r.resettable"
          type="button"
          class="reset"
          :title="r.resetTitle"
          :disabled="busy"
          :data-testid="`agent-reset-${r.field}`"
          @click="$emit('patch', r.field, [{ field: r.field, value: null }])"
        >
          reset
        </button>
        <span v-if="r.planned" class="planned" :data-testid="`agent-planned-${r.field}`">
          planned
        </span>
      </div>
    </div>
  </div>
</template>

<style scoped>
.row {
  display: grid;
  grid-template-columns: 200px minmax(0, 1fr) 120px;
  gap: var(--space-4);
  padding: 14px 0;
  border-bottom: 1px solid var(--line);
}
/* A narrow page column: label and source share a line, the control takes its own. */
@container (max-width: 600px) {
  .row {
    grid-template-columns: minmax(0, 1fr) auto;
    row-gap: var(--space-2);
  }
  .control {
    grid-column: 1 / -1;
    grid-row: 2;
  }
  .origin {
    grid-column: 2;
    grid-row: 1;
  }
}
.label {
  font-size: var(--text-md);
  font-weight: 600;
}
.hint {
  margin-top: 3px;
  font-size: var(--text-xs);
  line-height: 1.45;
  color: var(--ink-muted);
}
.control {
  display: flex;
  flex-direction: column;
  gap: 6px;
  min-width: 0;
}
.pills {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
.pill {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-sm);
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-sm);
  cursor: pointer;
}
.pill.is-on {
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
}
.pill:disabled:not(.is-on) {
  opacity: 0.45;
  cursor: default;
}
.pill:disabled {
  cursor: default;
}
.switch {
  position: relative;
  align-self: flex-start;
  width: 34px;
  height: 20px;
  padding: 0;
  border: none;
  border-radius: var(--radius-10);
  background: var(--line-strong);
  cursor: pointer;
}
.knob {
  position: absolute;
  top: 3px;
  left: 3px;
  width: 14px;
  height: 14px;
  border-radius: var(--radius-round);
  background: var(--ink-secondary);
}
.switch.is-on {
  background: var(--ink-primary);
}
.switch.is-on .knob {
  left: 17px;
  background: var(--ground-canvas);
}
.switch:disabled {
  opacity: 0.45;
  cursor: default;
}
.input {
  width: 100%;
  padding: 9px 11px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-md);
  background: var(--ground-canvas);
  color: var(--ink-primary);
  font-family: inherit;
  font-size: var(--text-13-5);
  line-height: 1.5;
  resize: vertical;
}
.lines {
  display: flex;
  flex-direction: column;
  gap: 3px;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}
.off {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.note {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
.note.is-failed {
  color: var(--status-failed);
}
.note.is-waiting {
  color: var(--status-waiting);
}
.origin {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: var(--space-1);
  font-size: var(--text-xs);
}
.source {
  color: var(--ink-muted);
}
.source.is-edited,
.planned {
  color: var(--status-waiting);
}
.reset {
  border: none;
  background: none;
  padding: 0;
  color: var(--ink-muted);
  font-size: var(--text-xs);
  text-decoration: underline;
  cursor: pointer;
}
</style>
