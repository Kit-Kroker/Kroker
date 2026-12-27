<script setup lang="ts">
import { computed } from 'vue'
import type { components } from '../../api/generated/control-plane/schema'
import { decodeClassB } from '../../shared/classB'
import { clock, markKind, markName, markText } from './principalMark'

// T1503 (v14 §2.2; P:762-778): one message of the thread. System events are
// a quiet line; every other kind is an avatar, a head and a body, and a
// card (the default slot) hangs under the body.

type Message = components['schemas']['Message']

const props = defineProps<{ message: Message }>()

const principal = computed(() => (props.message.kind === 'kroker' ? null : props.message.principal))
const kind = computed(() => (props.message.kind === 'card' ? 'kroker' : markKind(principal.value)))
const name = computed(() => (kind.value === 'kroker' ? 'Kroker' : markName(principal.value)))
const text = computed(() => decodeClassB(props.message.text))
const role = computed(() => {
  const agent = props.message.agent
  if (props.message.kind !== 'agent' || !agent) return ''
  return `${agent.agent ?? name.value} · ${agent.harness ?? 'harness'} · ${agent.task ?? 'task'}`
})
</script>

<template>
  <div
    v-if="message.kind === 'system'"
    class="msg-system"
    :class="`msg-${message.kind}`"
    data-testid="chat-message"
  >
    <span class="glyph" aria-hidden="true">•</span>
    <span class="sys-text">{{ text }}</span>
    <span class="time">{{ clock(message.created_at) }}</span>
  </div>
  <div v-else class="msg" :class="`msg-${message.kind}`" data-testid="chat-message">
    <span class="avatar" :class="`avatar-${kind}`" aria-hidden="true" data-testid="chat-avatar">{{
      kind === 'kroker' ? 'K' : markText(principal)
    }}</span>
    <div class="col">
      <div class="head">
        <span class="name">{{ name }}</span>
        <span class="role">{{ role }}</span>
        <span class="grow"></span>
        <span class="time">{{ clock(message.created_at) }}</span>
      </div>
      <div v-if="text" class="body">{{ text }}</div>
      <slot />
    </div>
  </div>
</template>

<style scoped>
.msg-system {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
  padding-left: 40px;
  font-size: var(--text-sm);
  color: var(--ink-muted);
}

.glyph {
  flex: none;
  width: 12px;
  text-align: center;
  color: var(--ink-secondary);
}

.sys-text {
  flex: 1;
  line-height: 1.45;
}

.time {
  flex: none;
  font-family: var(--font-mono);
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.msg {
  display: flex;
  gap: 10px;
  align-items: flex-start;
}

.avatar {
  flex: none;
  width: 30px;
  height: 30px;
  border-radius: var(--radius-9);
  display: flex;
  align-items: center;
  justify-content: center;
  font-size: var(--text-xs);
  font-weight: 600;
  background: var(--ground-raised);
  border: 1px solid var(--line-strong);
  color: var(--ink-primary);
}

.avatar-kroker {
  background: var(--ink-primary);
  border-color: var(--ink-primary);
  color: var(--ink-inverse);
  font-family: var(--font-mono);
}

.avatar-agent {
  border-style: dashed;
  color: var(--ink-secondary);
  font-family: var(--font-mono);
}

.col {
  flex: 1;
  min-width: 0;
  display: flex;
  flex-direction: column;
  gap: 6px;
}

.head {
  display: flex;
  align-items: baseline;
  gap: var(--space-2);
}

.name {
  font-size: var(--text-md);
  font-weight: 600;
}

.role {
  font-size: var(--text-xs);
  color: var(--ink-muted);
}

.grow {
  flex: 1;
}

.body {
  font-size: var(--text-md);
  line-height: 1.55;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
</style>
