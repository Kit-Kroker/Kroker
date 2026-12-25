<script setup lang="ts">
import StateNote from '../../../shared/StateNote.vue'
import { PrincipalAvatar } from '@kroker/ui'
import type { components } from '../../../api/generated/control-plane/schema'

type Slot = components['schemas']['SwarmRun']['roster'][number]

defineProps<{ roster: Slot[] }>()

function behalf(slot: Slot): string {
  const who = slot.on_behalf_of?.display_name ?? slot.on_behalf_of?.id
  return who ? `on behalf of ${who}` : 'on behalf of: not recorded'
}

function spend(amount: number | null): string {
  return amount === null ? 'unpriced' : `$${amount.toFixed(2)}`
}
</script>

<template>
  <section class="roster" data-testid="swarm-roster">
    <h2 class="title">Agents</h2>
    <StateNote kind="empty" v-if="roster.length === 0">No agents have joined.</StateNote>
    <div
      v-for="slot in roster"
      :key="slot.session_id"
      class="slot"
      :class="{ 'is-revoked': !slot.active }"
      :data-testid="`roster-slot-${slot.session_id}`"
    >
      <div class="top">
        <PrincipalAvatar
          kind="agent"
          :name="slot.agent"
          :id="slot.session_id"
          :show-label="false"
        />
        <span class="id" :title="slot.session_id">{{ slot.agent }}</span>
        <span class="chip">agent</span>
        <span
          class="kind"
          :class="{ 'is-external': slot.kind === 'external' }"
          data-testid="roster-kind"
        >
          {{ slot.kind === 'external' ? `External · ${slot.harness}` : 'Internal' }}
        </span>
      </div>
      <div class="role" data-testid="roster-role">
        role <b>{{ slot.role }}</b>{{ slot.locked ? ' · locked' : '' }} · {{ slot.family }} ·
        {{ slot.model }}
      </div>
      <div class="fine" data-testid="roster-behalf">
        {{ behalf(slot) }} · {{ slot.harness }} · {{ slot.active ? 'active' : 'revoked' }}
      </div>
      <div class="bottom fine">
        <span class="claim" data-testid="roster-claim">claim: {{ slot.claim ?? 'none' }}</span>
        <span class="spend" data-testid="roster-spend">{{ spend(slot.spend_usd) }}</span>
      </div>
    </div>
  </section>
</template>

<style scoped>
.roster {
  display: flex;
  flex-direction: column;
  gap: 8px;
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.slot {
  display: flex;
  flex-direction: column;
  gap: 4px;
  padding: 9px 11px;
  border: 1px solid var(--line);
  border-radius: var(--radius-9);
}

.slot.is-revoked {
  opacity: 0.5;
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.id {
  max-width: 100%;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
  font-family: var(--font-mono);
  font-size: var(--text-md);
  font-weight: 500;
}

.chip {
  flex: none;
  padding: 0 6px;
  border: 1px solid var(--status-running);
  border-radius: var(--radius-md);
  color: var(--status-running);
  font-size: var(--text-10-5);
}

.kind {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.kind.is-external {
  color: var(--status-waiting);
}

.role {
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.fine {
  margin: 0;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.bottom {
  display: flex;
  gap: 8px;
}

.claim {
  flex: 1;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}

.spend {
  font-family: var(--font-mono);
}
</style>
