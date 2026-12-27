<script setup lang="ts">
import { computed } from 'vue'
import { ModeChip } from '@kroker/ui'
import type { components } from '../../../api/generated/control-plane/schema'
import { decodeClassB } from '../../../shared/classB'
import { boundTiles, criteriaLine, swarmState } from './swarm.adapter'

type SwarmRun = components['schemas']['SwarmRun']

const props = defineProps<{
  run: SwarmRun
  canCancel: boolean
  cancelling: boolean
}>()
defineEmits<{ cancel: [] }>()

const state = computed(() => swarmState(props.run))
const goal = computed(() => decodeClassB(props.run.title ?? '') || 'not recorded')
</script>

<template>
  <header class="header" data-testid="swarm-header">
    <div class="main">
      <div class="id-line">
        <ModeChip mode="swarm" data-testid="run-mode-chip" />
        <span data-testid="swarm-run-id">{{ run.id }}</span>
        <span aria-hidden="true">·</span>
        <span data-testid="swarm-observe">Observe</span>
      </div>
      <h1 class="goal" data-testid="swarm-goal">{{ goal }}</h1>
      <div class="state-line">
        <span class="state" data-testid="swarm-state" :data-tone="state.tone">
          {{ state.label }}
        </span>
        <span class="count" data-testid="swarm-criteria-count">
          {{ criteriaLine(run.criteria) }}
        </span>
        <button
          v-if="canCancel"
          type="button"
          class="cancel"
          :disabled="cancelling"
          data-testid="swarm-cancel-btn"
          @click="$emit('cancel')"
        >
          {{ cancelling ? 'Cancelling…' : 'Cancel swarm' }}
        </button>
      </div>
    </div>

    <div class="bounds" data-testid="swarm-bounds">
      <div
        v-for="tile in boundTiles(run.bounds)"
        :key="tile.id"
        class="tile"
        :data-testid="`swarm-bound-${tile.id}`"
      >
        <span class="label">{{ tile.label }}</span>
        <span class="value">
          {{ tile.used }} <span class="cap">/ {{ tile.cap }}</span>
        </span>
        <span class="bar" data-testid="bound-bar" :data-pct="tile.pct" :data-warn="tile.warn">
          <span class="fill" :style="{ width: `${tile.pct}%` }" />
        </span>
      </div>
    </div>
  </header>
</template>

<style scoped>
.header {
  flex: none;
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  gap: 18px;
  padding: 20px 28px 14px;
  border-bottom: 1px solid var(--line);
}

.main {
  flex: 1;
  min-width: 260px;
}

.id-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.goal {
  margin: 6px 0 0;
  font-size: var(--text-22);
  font-weight: 600;
  line-height: 1.3;
  overflow-wrap: anywhere;
}

.state-line {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px;
  margin-top: 6px;
  font-size: var(--text-md);
}

.state {
  display: flex;
  align-items: center;
  gap: 6px;
  color: var(--ink-muted);
}

.state::before {
  content: '';
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: currentColor;
}

.state[data-tone='running'] {
  color: var(--status-running);
}

.state[data-tone='waiting'] {
  color: var(--status-waiting);
}

.state[data-tone='done'] {
  color: var(--status-done);
}

.state[data-tone='failed'] {
  color: var(--status-failed);
}

.count {
  color: var(--ink-muted);
}

.cancel {
  padding: 3px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--status-failed);
  font: inherit;
  font-size: var(--text-sm);
  cursor: pointer;
}

.cancel:disabled {
  color: var(--ink-muted);
  cursor: default;
}

.bounds {
  flex: none;
  display: grid;
  grid-template-columns: repeat(3, 150px);
  gap: 10px;
}

.tile {
  box-sizing: border-box;
  display: flex;
  flex-direction: column;
  gap: 5px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
  background: var(--ground-shell);
}

.label {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.value {
  font-family: var(--font-mono);
  font-size: var(--text-md);
}

.cap {
  color: var(--ink-muted);
}

.bar {
  display: block;
  height: 4px;
  overflow: hidden;
  border-radius: 2px;
  background: var(--ground-raised);
}

.fill {
  display: block;
  height: 4px;
  background: var(--ink-muted);
}

.bar[data-warn='true'] .fill {
  background: var(--status-waiting);
}
</style>
