<script setup lang="ts">
import StateNote from '../../../shared/StateNote.vue'
import { PrincipalAvatar } from '@kroker/ui'
import type { components } from '../../../api/generated/data-plane/schema'
import { decodeClassB } from '../../../shared/classB'
import { clockText, glyphTone, principalKind } from './swarm.adapter'

type ActivityRow = components['schemas']['ActivityRow']

defineProps<{ rows: ActivityRow[]; error: string | null }>()
</script>

<template>
  <section class="activity" data-testid="swarm-activity">
    <header class="head">
      <h2 class="title">Activity</h2>
      <span class="hint">claims · evidence · Brain edits · decisions</span>
    </header>
    <StateNote kind="error" v-if="error">{{ error }}</StateNote>
    <StateNote kind="empty" v-else-if="rows.length === 0">No activity recorded yet.</StateNote>
    <ul v-else class="list">
      <li v-for="(row, i) in rows" :key="i" class="row" data-testid="swarm-activity-row">
        <PrincipalAvatar
          :kind="principalKind(row.principal)"
          :name="row.principal"
          size="sm"
          :show-label="false"
        />
        <span class="body">
          <span class="who">{{ row.principal }}</span>
          <span class="glyph" data-testid="activity-glyph" :data-tone="glyphTone(row.glyph)">
            {{ row.glyph }}
          </span>
          <span class="text">{{ decodeClassB(row.text) }}</span>
        </span>
        <span class="time">{{ clockText(row.time) }}</span>
      </li>
    </ul>
  </section>
</template>

<style scoped>
.activity {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.head {
  flex: none;
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 8px;
  padding: 14px 16px 8px;
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.hint {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.list {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  margin: 0;
  padding: 0 16px 10px;
  list-style: none;
}

.row {
  display: flex;
  align-items: flex-start;
  gap: 9px;
}

.body {
  flex: 1;
  min-width: 0;
  font-size: var(--text-sm);
  line-height: 1.45;
  overflow-wrap: anywhere;
}

.who {
  font-weight: 600;
}

.glyph {
  margin: 0 4px;
  color: var(--ink-muted);
}

.glyph[data-tone='done'] {
  color: var(--status-done);
}

.glyph[data-tone='failed'] {
  color: var(--status-failed);
}

.glyph[data-tone='waiting'] {
  color: var(--status-waiting);
}

.glyph[data-tone='running'] {
  color: var(--status-running);
}

.text {
  color: var(--ink-secondary);
}

.time {
  flex: none;
  font-family: var(--font-mono);
  font-size: var(--text-10-5);
  color: var(--ink-muted);
}

.error {
  margin: 0;
  padding: 0 16px;
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.error {
  color: var(--status-failed);
}
</style>
