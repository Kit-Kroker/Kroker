<script setup lang="ts">
import type { components } from '../../api/generated/control-plane/schema'

type PlaneHealth = components['schemas']['PlaneHealth']

defineProps<{
  health: PlaneHealth | null
  loading: boolean
  error: string | null
}>()

const CONTENT_CLASSES = [
  {
    kind: 'Customer content (code, diffs, prompts, logs)',
    plane: 'Data plane',
    store: 'Data Postgres + Object store',
    contentClass: 'Class A',
  },
  {
    kind: 'Work metadata, chat titles, decision leads',
    plane: 'Control plane',
    store: 'Control Postgres',
    contentClass: 'Class B',
  },
  {
    kind: 'Pipelines, agent definitions, project settings',
    plane: 'Control plane',
    store: 'Control Postgres',
    contentClass: 'Class C',
  },
  {
    kind: 'Principals, memberships, audit log, capabilities',
    plane: 'Control plane',
    store: 'Control Postgres',
    contentClass: 'Class D',
  },
]
</script>

<template>
  <section class="settings-section" data-testid="settings-where-data-lives">
    <h2 class="section-title">Where data lives</h2>
    <p v-if="loading" class="muted">Checking plane health…</p>
    <p v-else-if="error" class="err">{{ error }}</p>
    <div v-else-if="health" class="plane-grid">
      <article class="plane-card" data-testid="plane-control">
        <div class="plane-head">
          <strong>Control plane</strong>
          <span class="status">{{ health.control_plane.status }}</span>
        </div>
        <div class="plane-detail">Version: {{ health.control_plane.version }}</div>
        <div class="plane-detail">Holds: Identity, projects, work metadata, decisions, audit.</div>
      </article>
      <article class="plane-card" data-testid="plane-data">
        <div class="plane-head">
          <strong>Data plane</strong>
          <span class="status">{{ health.data_plane.status }}</span>
        </div>
        <div class="plane-detail">Version: {{ health.data_plane.version }}</div>
        <div class="plane-detail" data-testid="data-plane-heartbeat">
          Last heartbeat: {{ health.data_plane.last_heartbeat_at ?? 'No heartbeat yet' }}
        </div>
        <div class="plane-detail">Holds: Artifacts, sessions, Company Brain, Lab, secrets.</div>
      </article>
    </div>

    <table class="data-table">
      <thead>
        <tr>
          <th>Data kind</th>
          <th>Plane</th>
          <th>Store</th>
          <th>Class</th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="row in CONTENT_CLASSES" :key="row.kind">
          <td>{{ row.kind }}</td>
          <td>{{ row.plane }}</td>
          <td>{{ row.store }}</td>
          <td class="mono">{{ row.contentClass }}</td>
        </tr>
      </tbody>
    </table>
  </section>
</template>

<style scoped>
.section-title {
  margin: 0 0 var(--space-3);
  font-size: var(--text-lg);
}

.plane-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(240px, 1fr));
  gap: var(--space-3);
  margin-bottom: var(--space-4);
}

.plane-card {
  padding: var(--space-3);
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  background: var(--ground-raised);
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.plane-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
}

.status,
.mono {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
}

.plane-detail,
.muted {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.err {
  color: var(--status-failed);
  font-size: var(--text-sm);
}

.data-table {
  width: 100%;
  border-collapse: collapse;
  font-size: var(--text-xs);
}

.data-table th,
.data-table td {
  text-align: left;
  padding: 6px 8px;
  border-bottom: 1px solid var(--line);
}
</style>
