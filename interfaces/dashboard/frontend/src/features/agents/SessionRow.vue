<script setup lang="ts">
import { PrincipalAvatar } from '@kroker/ui'
import type { quotaRows, sessionView } from './connected.adapter'

defineProps<{
  view: ReturnType<typeof sessionView>
  avatar: string
  usage: 'reading' | 'unavailable' | ReturnType<typeof quotaRows>
  canManage: boolean
  busy: boolean
}>()
defineEmits<{ revoke: [] }>()
</script>

<template>
  <li class="row" :class="{ 'is-off': view.off }" :data-testid="`agent-session-${view.id}`">
    <PrincipalAvatar kind="agent" :name="avatar" :id="view.id" size="sm" :show-label="false" />

    <span class="cell">
      <span class="id" data-testid="session-id">{{ view.id }}</span>
      <span class="sub" data-testid="session-client"
        >{{ view.client }} ·
        <span :class="{ 'is-external': view.zone === 'External' }">{{ view.zone }}</span></span
      >
    </span>

    <span class="cell">
      <span class="main" data-testid="session-behalf">{{ view.behalf }}</span>
      <span class="sub" data-testid="session-where">{{ view.where }}</span>
    </span>

    <span class="cell">
      <span class="main" data-testid="session-role"
        >role
        <span class="locked"
          ><b>{{ view.role }}</b> 🔒</span
        ></span
      >
      <span class="sub" data-testid="session-family">{{ view.family }}</span>
    </span>

    <span class="tools" data-testid="session-tools">{{ view.tools }}</span>

    <span class="quotas" data-testid="session-quotas">
      <span v-if="usage === 'reading'" class="sub">reading usage…</span>
      <span v-else-if="usage === 'unavailable'" class="sub">usage unavailable</span>
      <span v-else-if="usage.length === 0" class="sub">no usage recorded</span>
      <template v-else>
        <span v-for="q in usage" :key="q.key" class="quota" :data-testid="`quota-${q.key}`">
          <span class="quota-label">{{ q.label }}</span>
          <span class="track" aria-hidden="true">
            <span class="fill" :class="`is-${q.level}`" :style="{ width: `${q.ratio * 100}%` }" />
          </span>
          <span class="quota-text">{{ q.text }}</span>
        </span>
      </template>
    </span>

    <span class="end">
      <span class="state" data-testid="session-state">● {{ view.state }}</span>
      <button
        v-if="canManage && view.canRevoke"
        type="button"
        class="revoke"
        :disabled="busy"
        :data-testid="`revoke-session-${view.id}`"
        @click="$emit('revoke')"
      >
        Revoke
      </button>
    </span>
  </li>
</template>

<style scoped>
.row {
  display: grid;
  grid-template-columns: 24px 170px 150px 130px minmax(0, 1fr) 200px 90px;
  gap: 14px;
  align-items: center;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-shell);
  overflow-wrap: anywhere;
}

@media (max-width: 1500px) {
  .row {
    grid-template-columns: 24px 150px 130px 100px minmax(0, 1fr) 170px 90px;
  }
}

.row.is-off {
  opacity: 0.55;
}

.cell {
  display: flex;
  flex-direction: column;
  gap: 2px;
}

.id {
  font-family: var(--font-mono);
  font-size: var(--text-md);
  font-weight: 500;
}

.main {
  font-size: var(--text-sm);
}

.locked {
  white-space: nowrap;
}

.sub {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.is-external {
  color: var(--status-waiting);
}

.tools {
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  line-height: 1.5;
  color: var(--ink-secondary);
}

.quotas {
  display: flex;
  flex-direction: column;
  gap: 3px;
}

.quota {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.quota-label {
  width: 72px;
}

.track {
  flex: 1;
  height: 4px;
  overflow: hidden;
  border-radius: var(--radius-3);
  background: var(--ground-raised);
}

.fill {
  display: block;
  height: 4px;
  background: var(--ink-muted);
}

.fill.is-warn {
  background: var(--status-waiting);
}

.fill.is-full {
  background: var(--status-failed);
}

.quota-text {
  font-family: var(--font-mono);
  white-space: nowrap;
}

.end {
  display: flex;
  flex-direction: column;
  align-items: flex-end;
  gap: 4px;
  text-align: right;
}

.state {
  font-size: var(--text-xs);
  color: var(--status-done);
}

.is-off .state {
  color: var(--ink-muted);
}

.revoke {
  padding: 3px 9px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--status-failed);
  font: inherit;
  font-size: var(--text-xs);
  cursor: pointer;
}
</style>
