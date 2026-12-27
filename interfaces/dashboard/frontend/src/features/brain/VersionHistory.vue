<script setup lang="ts">
import StateNote from '../../shared/StateNote.vue'
import { PrincipalAvatar } from '@kroker/ui'
import type { components } from '../../api/generated/data-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { authorTag, diffRows, whenText } from './brain.adapter'

type Version = components['schemas']['Version']

defineProps<{
  versions: Version[]
  canMutate: boolean
  /** A protected space, read by someone who is not its Owner. */
  ownerNeeded: boolean
  busyId: string | null
  now: Date
}>()
defineEmits<{ revert: [version: Version]; 'revert-session': [version: Version] }>()

const name = (p: Version['author']) => p.display_name ?? p.id
const isAgent = (v: Version) => authorTag(v.author.kind) === 'agent'
const avatarKind = (v: Version) => {
  const tag = authorTag(v.author.kind)
  return tag === 'system' ? 'kroker' : tag
}
</script>

<template>
  <section class="history" data-testid="brain-history">
    <header class="head">
      <h2 class="title">Version history</h2>
      <span class="hint">
        every edit, its author and its diff; reverting one edit keeps the others
      </span>
    </header>
    <StateNote kind="empty" v-if="versions.length === 0">No edits by this author type.</StateNote>

    <article
      v-for="ver in versions"
      :key="ver.id"
      class="card"
      :class="{ 'has-flags': ver.flags.length > 0 }"
      :data-testid="`brain-version-${ver.id}`"
    >
      <div class="top">
        <span class="number">v{{ ver.number }}</span>
        <PrincipalAvatar
          :kind="avatarKind(ver)"
          :name="name(ver.author)"
          :id="ver.author.id"
          size="sm"
          :show-label="false"
        />
        <span class="who">{{ name(ver.author) }}</span>
        <span class="tag" data-testid="version-tag">{{ authorTag(ver.author.kind) }}</span>
        <span class="note">· {{ decodeClassB(ver.note) }}</span>
        <span v-if="ver.reverted_by" class="reverted" data-testid="version-reverted">
          reverted by {{ name(ver.reverted_by) }}
        </span>
        <span class="when">{{ whenText(ver.created_at, now) }}</span>
      </div>

      <div v-if="ver.flags.length > 0" class="flags" data-testid="version-flags">
        <span v-for="flag in ver.flags" :key="flag">⚑ Kroker flagged: {{ flag }}</span>
      </div>

      <div v-if="ver.diff" class="diff">
        <div
          v-for="(row, i) in diffRows(ver.diff)"
          :key="i"
          class="line"
          :class="row.kind"
          :data-testid="`diff-${row.kind}`"
        >
          {{ row.kind === 'add' ? '+ ' : row.kind === 'remove' ? '− ' : '' }}{{ row.text }}
        </div>
      </div>

      <div v-if="canMutate && !ver.reverted_by" class="actions">
        <button
          type="button"
          class="btn"
          :disabled="busyId === ver.id"
          :data-testid="`revert-version-${ver.id}`"
          @click="$emit('revert', ver)"
        >
          {{ ownerNeeded ? 'Ask the Owner to revert' : 'Revert this edit' }}
        </button>
        <button
          v-if="isAgent(ver) && !ownerNeeded"
          type="button"
          class="btn session"
          :disabled="busyId === ver.id || busyId === ver.author.id"
          :data-testid="`revert-session-${ver.author.id}`"
          @click="$emit('revert-session', ver)"
        >
          Revert everything by {{ name(ver.author) }}
        </button>
      </div>
    </article>
  </section>
</template>

<style scoped>
.history {
  display: flex;
  flex-direction: column;
  gap: 14px;
}

.head {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 10px;
  margin-top: 4px;
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
}

.hint {
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.empty {
  margin: 0;
  font-size: var(--text-md);
  color: var(--ink-muted);
}

.card {
  display: flex;
  flex-direction: column;
  gap: 8px;
  padding: 12px 14px;
  border: 1px solid var(--line);
  border-radius: var(--radius-10);
  background: var(--ground-canvas);
}

.card.has-flags {
  border-color: var(--status-waiting);
}

.top {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px;
}

.number {
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  font-weight: 600;
}

.who {
  font-size: var(--text-md);
  font-weight: 500;
}

.tag {
  padding: 0 6px;
  border: 1px solid var(--line);
  border-radius: var(--radius-md);
  font-size: var(--text-10-5);
  color: var(--ink-secondary);
}

.note {
  min-width: 0;
  overflow-wrap: anywhere;
  font-size: var(--text-sm);
  color: var(--ink-secondary);
}

.reverted {
  font-size: var(--text-xs);
  color: var(--status-failed);
}

.when {
  margin-left: auto;
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.flags {
  display: flex;
  flex-direction: column;
  font-size: var(--text-sm);
  color: var(--status-waiting);
}

.diff {
  overflow: hidden;
  border-radius: var(--radius-7);
  font-family: var(--font-mono);
  font-size: var(--text-sm);
  line-height: 1.55;
}

.line {
  padding: 3px 9px;
  white-space: pre-wrap;
  overflow-wrap: anywhere;
}

.line.add {
  background: var(--status-done-tint);
}

.line.remove {
  background: var(--status-failed-tint);
}

.line.context {
  color: var(--ink-muted);
}

.actions {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}

.btn {
  padding: 4px 10px;
  border: 1px solid var(--line-strong);
  border-radius: var(--radius-6);
  background: none;
  color: var(--ink-primary);
  font: inherit;
  font-size: var(--text-xs);
  font-weight: 500;
  cursor: pointer;
}

.btn.session {
  border-color: var(--line);
  color: var(--ink-secondary);
  font-weight: 400;
}

.btn:disabled {
  color: var(--ink-muted);
  cursor: default;
}
</style>
