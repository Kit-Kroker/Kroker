<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { computed } from 'vue'
import type { components } from '../../api/generated/data-plane/schema'
import { healthTiles } from './lab-tabs.adapter'

const props = defineProps<{
  health: components['schemas']['LabHealth'] | null
  viewingAsAgent: boolean
}>()

const tiles = computed(() => healthTiles(props.health?.tiles ?? [], props.viewingAsAgent))
</script>

<template>
  <div data-testid="lab-health-tab">
    <StateNote kind="error" v-if="!health" data-testid="lab-health-error">
      Could not load Lab health
    </StateNote>
    <template v-else>
      <div class="grid">
        <article
          v-for="tile in tiles"
          :key="tile.key"
          class="tile"
          :class="{ 'is-alarm': tile.alarm }"
          :data-testid="`health-tile-${tile.key}`"
        >
          <h2 class="title">{{ tile.title }}</h2>
          <div class="figures">
            <span class="value" data-testid="health-value">{{ tile.value }}</span>
            <span class="bars" aria-hidden="true">
              <span
                v-for="(height, i) in tile.bars"
                :key="i"
                class="bar"
                :style="{ height: `${height}px` }"
                data-testid="health-bar"
              ></span>
            </span>
          </div>
          <span class="note" data-testid="health-note">{{ tile.note }}</span>
        </article>
      </div>
      <p class="foot" data-testid="lab-health-note">
        Last 8 days. Thresholds are set after the first week of real runs.
      </p>
    </template>
  </div>
</template>

<style scoped>
p,
h2 {
  margin: 0;
}

.grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: 12px;
  max-width: 1100px;
}

.tile {
  display: flex;
  flex-direction: column;
  gap: 6px;
  padding: 14px 16px;
  border: 1px solid var(--line);
  border-radius: var(--radius-lg);
  background: var(--ground-shell);
}

.title {
  font-size: var(--text-sm);
  font-weight: 400;
  color: var(--ink-secondary);
}

.figures {
  display: flex;
  align-items: flex-end;
  justify-content: space-between;
  gap: 12px;
}

.value {
  font-size: var(--text-24);
  font-weight: 600;
}

.bars {
  display: flex;
  align-items: flex-end;
  gap: 2px;
  height: 34px;
}

.bar {
  width: 6px;
  border-radius: var(--radius-1);
  background: var(--ink-muted);
}

.note {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.is-alarm .note {
  color: var(--status-waiting);
}

.is-alarm .bar {
  background: var(--status-waiting);
}

.foot {
  margin-top: 14px;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}
</style>
