<script setup lang="ts">
import { ModeChip } from '@kroker/ui'
import type { components } from '../../api/generated/control-plane/schema'
import { markKind, markName, markText } from './principalMark'

// T1503 (v14 §2.2; P:753-760): the chat header bar. Pure display: the title,
// who can see the chat, Pin, and the people in it.

type Principal = components['schemas']['Principal']

defineProps<{
  title: string
  visibility: 'project' | 'participants_only'
  projectName: string
  pinned: boolean
  members: Principal[]
  /** The mode of the thread's run, when it has one. */
  mode?: string
}>()

defineEmits<{ pin: [] }>()
</script>

<template>
  <header class="chat-header" data-testid="chat-header">
    <h1 class="title" data-testid="chat-title">{{ title }}</h1>
    <ModeChip v-if="mode" :mode="mode" data-testid="chat-mode-chip" />
    <span class="chip" data-testid="chat-visibility-chip">{{
      visibility === 'project' ? `${projectName} · project` : 'Only people here'
    }}</span>
    <button type="button" class="pin" data-testid="chat-pin-btn" @click="$emit('pin')">
      {{ pinned ? 'Unpin' : 'Pin' }}
    </button>
    <span class="grow"></span>
    <span class="members">
      <span
        v-for="member in members"
        :key="member.id"
        class="ring"
        :title="markName(member)"
        data-testid="chat-member"
      >
        <span class="mark" :class="`mark-${markKind(member)}`">{{ markText(member) }}</span>
      </span>
    </span>
  </header>
</template>

<style scoped>
.chat-header {
  flex: none;
  height: 60px;
  display: flex;
  align-items: center;
  gap: var(--space-3);
  padding: 0 24px;
  border-bottom: 1px solid var(--line);
}

.title {
  margin: 0;
  font-size: var(--text-lg);
  font-weight: 600;
  color: var(--ink-primary);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.chip {
  flex: none;
  padding: 2px 8px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line-strong);
  font-size: var(--text-xs);
  color: var(--ink-secondary);
}

.pin {
  flex: none;
  cursor: pointer;
  padding: 3px 9px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line);
  background: none;
  color: var(--ink-secondary);
  font-size: var(--text-xs);
}

.grow {
  flex: 1;
}

.members {
  display: flex;
}

.ring {
  width: 26px;
  height: 26px;
  margin-left: -6px;
  border-radius: var(--radius-round);
  background: var(--ground-canvas);
  box-shadow: 0 0 0 2px var(--ground-canvas);
  display: flex;
  align-items: center;
  justify-content: center;
}

.mark {
  width: 26px;
  height: 26px;
  border-radius: var(--radius-round);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-10);
  font-weight: 600;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  color: var(--ink-primary);
}

.mark-kroker {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
  font-family: var(--font-mono);
}

.mark-agent {
  border-style: dashed;
  color: var(--ink-secondary);
  font-family: var(--font-mono);
}
</style>
