<script setup lang="ts">
defineProps<{
  draftText: string | null
  last: { text: string; when: string }
  canJudge: boolean
  confirming: boolean
  busy: boolean
  moved: string | null
}>()
defineEmits<{
  discard: []
  measure: []
  publish: []
  confirm: []
  cancel: []
  history: []
  compare: []
}>()
</script>

<template>
  <div v-if="draftText !== null" class="strip is-draft" data-testid="pipeline-change-strip">
    <span class="tag">Draft</span>
    <span class="text">{{ draftText }}</span>
    <span class="grow" />
    <template v-if="canJudge && confirming">
      <span class="ask" data-testid="publish-confirm">
        Not measured. Publish anyway? The audit records it.
      </span>
      <button
        type="button"
        class="btn is-primary"
        :disabled="busy"
        data-testid="publish-unmeasured-btn"
        @click="$emit('confirm')"
      >
        Publish unmeasured
      </button>
      <button type="button" class="btn" data-testid="publish-cancel-btn" @click="$emit('cancel')">
        Cancel
      </button>
    </template>
    <template v-else-if="canJudge">
      <button
        type="button"
        class="btn"
        :disabled="busy"
        data-testid="draft-discard-btn"
        @click="$emit('discard')"
      >
        Discard
      </button>
      <button
        type="button"
        class="btn"
        :disabled="busy"
        data-testid="draft-measure-btn"
        @click="$emit('measure')"
      >
        Measure
      </button>
      <button
        type="button"
        class="btn is-primary"
        :disabled="busy"
        data-testid="draft-publish-btn"
        @click="$emit('publish')"
      >
        Publish
      </button>
    </template>
  </div>

  <div v-else-if="moved" class="strip" data-testid="pipeline-live-strip">
    <span>You moved {{ moved }}</span>
    <span class="muted">just now · not measured</span>
    <span class="grow" />
    <button
      type="button"
      class="link"
      data-testid="pipeline-measure-link"
      @click="$emit('compare')"
    >
      Measure →
    </button>
  </div>

  <div v-else class="strip" data-testid="pipeline-live-strip">
    <span class="muted">Last change</span>
    <span>{{ last.text }}</span>
    <span class="muted">{{ last.when }}</span>
    <span class="grow" />
    <button type="button" class="link" data-testid="pipeline-history-btn" @click="$emit('history')">
      History →
    </button>
  </div>
</template>

<style scoped>
.strip {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  padding: 9px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
  font-size: var(--text-sm);
}

.strip.is-draft {
  border-color: var(--status-waiting);
  background: var(--status-waiting-tint);
}

.tag {
  font-weight: 600;
  color: var(--status-waiting);
}

.text {
  min-width: 0;
  overflow-wrap: anywhere;
}

.grow {
  flex: 1;
}

.muted {
  color: var(--ink-muted);
}

.btn {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.btn.is-primary {
  border-color: transparent;
  background: var(--ink-primary);
  color: var(--ink-inverse);
  font-weight: 600;
}

.link {
  padding: 0;
  border: none;
  background: none;
  color: var(--ink-secondary);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}
</style>
