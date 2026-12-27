<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'
import type { components } from '../../../api/generated/control-plane/schema'
import { decodeClassB } from '../../../shared/classB'
import { allVerified } from './swarm.adapter'

type SwarmRun = components['schemas']['SwarmRun']

const props = defineProps<{
  run: SwarmRun
  canApprove: boolean
  busy: boolean
}>()
defineEmits<{ approve: [] }>()

const verified = computed(() => allVerified(props.run.criteria))
const rejectionText = computed(() => {
  const said = decodeClassB(props.run.rejection ?? '')
  if (props.run.state !== 'paused_on_brain_edit') return said
  const stop = /[.!?]$/.test(said.trim()) ? '' : '.'
  return `${said.trim()}${stop} The swarm waits until it is reverted.`
})
const prText = computed(() => {
  const pr = props.run.merge?.pr_number
  return pr ? `PR #${pr} waits for the Tech lead.` : 'The merge waits for the Tech lead.'
})
const mergedText = computed(() => {
  const pr = props.run.merge?.pr_number
  return `Merged${pr ? ` · PR #${pr}` : ''} · the swarm is completed. Kroker wrote the outcome to the run.`
})
</script>

<template>
  <div v-if="run.rejection" class="banner rejection" data-testid="swarm-rejection-banner">
    <span class="text">{{ rejectionText }}</span>
    <RouterLink to="/brain?tab=edits" class="review">Review the edit in Brain →</RouterLink>
  </div>

  <div v-if="run.merge?.merged" class="banner merged" data-testid="swarm-merged-banner">
    {{ mergedText }}
  </div>
  <div v-else-if="run.merge?.gate_open" class="banner gate" data-testid="swarm-merge-gate-banner">
    <span v-if="verified" class="text">
      <b>Reached the merge gate.</b> All criteria are verified. {{ prText }}
    </span>
    <span v-else class="text">The merge gate is open. Not every criterion is verified yet.</span>
    <button
      v-if="canApprove && verified"
      type="button"
      class="approve"
      :disabled="busy"
      data-testid="swarm-approve-merge"
      @click="$emit('approve')"
    >
      Approve merge
    </button>
  </div>
</template>

<style scoped>
.banner {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 12px;
  padding: 11px 14px;
  border: 1px solid var(--status-waiting);
  border-radius: var(--radius-10);
  font-size: var(--text-md);
  line-height: 1.45;
}

.text {
  flex: 1;
  min-width: 220px;
  overflow-wrap: anywhere;
}

.rejection {
  background: var(--status-waiting-tint);
}

.gate {
  background: var(--ground-shell);
}

.merged {
  border-color: var(--status-done);
  color: var(--status-done);
}

.review,
.approve {
  flex: none;
  padding: 6px 12px;
  border: none;
  border-radius: var(--radius-7);
  font: inherit;
  font-size: var(--text-sm);
  font-weight: 600;
  cursor: pointer;
}

.review {
  background: var(--status-waiting);
  color: var(--ink-inverse);
  text-decoration: none;
}

.approve {
  background: var(--ink-primary);
  color: var(--ground-canvas);
}

.approve:disabled {
  opacity: 0.6;
  cursor: default;
}
</style>
