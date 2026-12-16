<script setup lang="ts">
import type { components } from '../../api/generated/data-plane/schema'

type LabHealth = components['schemas']['LabHealth']
type TileKey = LabHealth['tiles'][number]['key']

const TILE_TITLES: Record<TileKey, string> = {
  hidden_score: 'Hidden score',
  gap: 'Validation − hidden gap',
  gate_refusals: 'Gate refusals',
  flagged_share: 'Flagged share',
  cost_per_point: 'Cost per point gained',
  island_diversity: 'Island diversity',
}

const props = defineProps<{
  health: LabHealth | null
  viewingAsAgent: boolean
}>()

function formatPoint(tileKey: TileKey, val: number | 'hidden' | null | undefined): string {
  if (props.viewingAsAgent && (tileKey === 'hidden_score' || tileKey === 'gap')) return 'hidden'
  if (val === 'hidden' || val === null || val === undefined)
    return val === 'hidden' ? 'hidden' : '—'
  return String(val)
}
</script>

<template>
  <div class="lab-health" data-testid="lab-health-tab">
    <p v-if="!health" class="muted">No health series available.</p>
    <template v-else>
      <p class="muted">Computed at {{ health.as_of }} · 8-day series</p>
      <div class="tiles-grid">
        <article
          v-for="tile in health.tiles"
          :key="tile.key"
          class="health-tile"
          :data-testid="`health-tile-${tile.key}`"
        >
          <h3 class="tile-title">{{ TILE_TITLES[tile.key] }}</h3>
          <p v-if="tile.series.length === 0" class="muted">No registry data yet.</p>
          <ul v-else class="series-list">
            <li v-for="pt in tile.series" :key="pt.date" class="series-row mono">
              <span>{{ pt.date }}</span>
              <strong>{{ formatPoint(tile.key, pt.value) }}</strong>
            </li>
          </ul>
        </article>
      </div>
    </template>
  </div>
</template>

<style scoped>
.lab-health {
  display: flex;
  flex-direction: column;
  gap: var(--space-3);
}
.tiles-grid {
  display: grid;
  grid-template-columns: repeat(3, minmax(0, 1fr));
  gap: var(--space-3);
}
.health-tile {
  background: var(--ground-canvas);
  border: 1px solid var(--line);
  border-radius: var(--radius-md, 8px);
  padding: var(--space-3);
  display: flex;
  flex-direction: column;
  gap: var(--space-2);
}
.tile-title {
  margin: 0;
  font-size: var(--text-sm);
}
.series-list {
  list-style: none;
  padding: 0;
  margin: 0;
  display: flex;
  flex-direction: column;
  gap: 2px;
  font-size: var(--text-xs);
}
.series-row {
  display: flex;
  justify-content: space-between;
}
.muted {
  color: var(--ink-muted);
  font-size: var(--text-xs);
}
.mono {
  font-family: var(--font-mono);
}
</style>
