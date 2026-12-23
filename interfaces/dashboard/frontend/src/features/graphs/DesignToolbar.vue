<script setup lang="ts">
// v14 §5.3 (T1805): the design canvas's bar (P:282-297).
import { computed, ref, watch } from 'vue'
import { useRouter } from 'vue-router'

const props = defineProps<{
  sha: string
  dirty: boolean
  /** Failed validation checks; null before an answer. */
  failed: number | null
  canSave: boolean
  canUndo: boolean
  canRedo: boolean
  fromFactory: boolean
}>()

const emit = defineEmits<{
  undo: []
  redo: []
  'show-validation': []
  save: []
  run: []
}>()

const router = useRouter()
const prompt = ref<string | null>(null)

const shortSha = computed(() => props.sha.replace(/^sha256:/, '').slice(0, 12))
const validText = computed(() => {
  if (props.failed === null) return 'Checking…'
  if (props.failed === 0) return '✓ Valid'
  return `✕ ${props.failed} error${props.failed > 1 ? 's' : ''}`
})

watch(
  () => [props.dirty, props.failed],
  () => (prompt.value = null),
)

function onRun(): void {
  if (props.dirty) prompt.value = 'Save version before running this graph.'
  else if (props.failed) prompt.value = 'Fix the validation errors before running.'
  else if (props.failed === 0) emit('run')
}
</script>

<template>
  <div class="bar" data-testid="design-toolbar">
    <div class="trail">
      <template v-if="fromFactory">
        <button
          type="button"
          class="btn"
          data-testid="design-back"
          @click="router.push('/factory')"
        >
          ← Simple view
        </button>
        <span class="crumb" data-testid="design-crumb">Factory · Pipeline · Detailed</span>
      </template>
      <span class="sha" data-testid="design-sha">
        content_sha {{ shortSha }}{{ dirty ? ' → changes on save' : '' }}
      </span>
      <span class="draft" data-testid="design-draft" :data-dirty="dirty ? 'true' : 'false'">
        <span class="dot" aria-hidden="true" />{{
          dirty ? 'editing a draft · runs pin a saved version' : 'saved'
        }}
      </span>
    </div>

    <div class="actions">
      <button
        type="button"
        class="btn icon"
        data-testid="design-undo"
        aria-label="Undo"
        :disabled="!canUndo"
        @click="emit('undo')"
      >
        ↶
      </button>
      <button
        type="button"
        class="btn icon"
        data-testid="design-redo"
        aria-label="Redo"
        :disabled="!canRedo"
        @click="emit('redo')"
      >
        ↷
      </button>
      <span class="divider" aria-hidden="true" />
      <button
        type="button"
        class="btn valid"
        data-testid="design-valid"
        :data-state="failed === null ? 'checking' : failed ? 'errors' : 'valid'"
        @click="emit('show-validation')"
      >
        {{ validText }}
      </button>
      <button
        v-if="canSave"
        type="button"
        class="btn save"
        data-testid="design-save"
        @click="emit('save')"
      >
        Save version
      </button>
      <button type="button" class="btn run" data-testid="design-run" @click="onRun">Run</button>
    </div>

    <p v-if="prompt" class="prompt" role="status" data-testid="design-run-prompt">{{ prompt }}</p>
  </div>
</template>

<style scoped>
.bar {
  position: relative;
  flex: none;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2) var(--space-3);
  min-height: 56px;
  padding: 6px 18px;
  border-bottom: 1px solid var(--line);
  background: var(--ground-canvas);
}
.trail {
  flex: 1 1 260px;
  min-width: 0;
  display: flex;
  /* a narrow window wraps the trail: the draft line is never clipped away */
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
  white-space: nowrap;
}
.crumb,
.draft {
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
}
.crumb {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}
.sha {
  flex: none;
  padding: 3px 8px;
  border: 1px solid var(--line);
  border-radius: var(--radius-6);
  font-family: var(--font-mono);
  font-size: var(--text-11-5);
  color: var(--ink-muted);
}
.draft {
  font-size: var(--text-12-5);
  color: var(--ink-secondary);
}
.dot {
  display: inline-block;
  width: 7px;
  height: 7px;
  margin-right: 7px;
  border-radius: 50%;
  background: var(--status-done);
}
.draft[data-dirty='true'] .dot {
  background: var(--status-waiting);
}
.actions {
  flex: none;
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: var(--space-2);
}
.btn {
  flex: none;
  padding: 7px 12px;
  border: 1px solid var(--line-strong);
  border-radius: 7px;
  background: none;
  color: var(--ink-primary);
  font-size: var(--text-md);
  font-weight: 500;
  white-space: nowrap;
  cursor: pointer;
}
.btn:disabled {
  cursor: default;
  color: var(--ink-muted);
  opacity: 0.6;
}
.icon {
  width: 34px;
  height: 32px;
  padding: 0;
  border-color: var(--line);
  font-size: var(--text-lg);
}
.divider {
  width: 1px;
  height: 20px;
  background: var(--line);
}
.valid[data-state='valid'] {
  border-color: var(--status-done);
  color: var(--status-done);
}
.valid[data-state='errors'] {
  border-color: var(--status-failed);
  color: var(--status-failed);
}
.save {
  padding: 7px 14px;
}
.run {
  padding: 7px 18px;
  border-color: var(--ink-primary);
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}
.prompt {
  position: absolute;
  top: calc(100% + 8px);
  right: 18px;
  z-index: 10;
  margin: 0;
  padding: 8px 12px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-md);
  background: var(--ground-shell);
  font-size: var(--text-12-5);
}
</style>
