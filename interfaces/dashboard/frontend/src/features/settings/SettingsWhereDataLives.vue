<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import type { components } from '../../api/generated/control-plane/schema'
import { DATA_ROWS } from './company.adapter'

type PlaneHealth = components['schemas']['PlaneHealth']

defineProps<{
  health: PlaneHealth | null
  loading: boolean
  error: string | null
}>()
</script>

<template>
  <section class="planes" data-testid="settings-where-data-lives">
    <StateNote kind="loading" v-if="loading">Checking plane health…</StateNote>
    <StateNote kind="error" v-else-if="error">{{ error }}</StateNote>
    <div v-else-if="health" class="pair">
      <article class="s-card plane" data-testid="plane-control">
        <span class="name">Control plane</span>
        <span class="holds">People, projects, chat, config, decisions and the run read model.</span>
        <span class="runs">
          kroker-api · Postgres (control) · version {{ health.control_plane.version }}
        </span>
        <span class="status" data-testid="plane-status" :data-status="health.control_plane.status">
          ● {{ health.control_plane.status }}
        </span>
      </article>
      <article class="s-card plane" data-testid="plane-data">
        <span class="name">Data plane</span>
        <span class="holds">Code, artifacts, Brain, memory, secrets and execution.</span>
        <span class="runs">
          worker pools · object storage · Brain service · secret store · version
          {{ health.data_plane.version }}
        </span>
        <span class="status" data-testid="plane-status" :data-status="health.data_plane.status">
          ● {{ health.data_plane.status }}
        </span>
        <span class="runs" data-testid="data-plane-heartbeat">
          {{
            health.data_plane.last_heartbeat_at
              ? `heartbeat ${health.data_plane.last_heartbeat_at}`
              : 'no heartbeat yet'
          }}
        </span>
      </article>
    </div>

    <div role="table">
      <div class="row header" role="row">
        <span role="columnheader">Data</span>
        <span role="columnheader">Plane</span>
        <span role="columnheader">Store</span>
        <span role="columnheader">Content class</span>
      </div>
      <div class="rows">
        <div
          v-for="[data, plane, store, contentClass] in DATA_ROWS"
          :key="data"
          class="s-card row"
          role="row"
          data-testid="plane-row"
        >
          <span role="cell">{{ data }}</span>
          <span role="cell" :class="plane === 'Data' ? 'is-data' : 'is-control'">{{ plane }}</span>
          <span role="cell" class="store">{{ store }}</span>
          <span role="cell" class="is-control">{{ contentClass }}</span>
        </div>
      </div>
    </div>

    <p class="s-note">
      Both planes run in your infrastructure. Content stays in the data plane; the control plane
      holds metadata, config and the run read model.
    </p>
  </section>
</template>

<style scoped src="./settings.page.css"></style>
<style scoped>
.planes {
  max-width: 1100px;
  display: flex;
  flex-direction: column;
  gap: 16px;
}

.pair {
  max-width: 1100px;
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}

.plane {
  min-width: 0;
  padding: 14px 16px;
  display: flex;
  flex-direction: column;
  gap: 6px;
  border-radius: var(--radius-lg);
}

.name {
  font-size: var(--text-lg);
  font-weight: 600;
}

.holds {
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.runs {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
  overflow-wrap: anywhere;
}

.status {
  font-size: var(--text-sm);
  color: var(--status-failed);
}

.status[data-status='healthy'] {
  color: var(--status-done);
}

.status[data-status='degraded'] {
  color: var(--status-waiting);
}

.row {
  display: grid;
  grid-template-columns: minmax(0, 1.4fr) 90px minmax(0, 1fr) minmax(0, 1fr);
  gap: 14px;
  align-items: center;
  padding: 8px 14px;
  font-size: var(--text-sm);
}

.header {
  padding-top: 0;
  color: var(--ink-muted);
}

.rows {
  display: flex;
  flex-direction: column;
  gap: 4px;
}

.is-data {
  color: var(--status-running);
}

.is-control {
  color: var(--ink-secondary);
}

.store {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}
</style>
