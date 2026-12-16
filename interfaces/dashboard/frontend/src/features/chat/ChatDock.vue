<script setup lang="ts">
import { computed } from 'vue'
import { useRouter } from 'vue-router'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import ChatView from './ChatView.vue'

const ui = useUiStore()
const shell = useShellStore()
const router = useRouter()

const activeThreadId = computed(() => ui.chatDockThreadId ?? shell.threads[0]?.id ?? null)

function openFull(): void {
  const id = activeThreadId.value
  ui.closeChatDock()
  void router.push(id ? `/chat/${id}` : '/chat')
}

function closeDock(): void {
  ui.closeChatDock()
}
</script>

<template>
  <aside v-if="ui.chatDockOpen" class="chat-dock" aria-label="Chat dock" data-testid="chat-dock">
    <header class="chat-dock-header">
      <span class="chat-dock-title">Chat</span>
      <div class="chat-dock-actions">
        <button type="button" class="dock-btn" data-testid="chat-dock-open-full" @click="openFull">
          Open full
        </button>
        <button type="button" class="dock-btn" data-testid="chat-dock-close" @click="closeDock">
          Close
        </button>
      </div>
    </header>
    <div class="chat-dock-body">
      <ChatView :thread-id="activeThreadId" compact />
    </div>
  </aside>
</template>

<style scoped>
.chat-dock {
  position: fixed;
  top: 0;
  right: 0;
  bottom: 0;
  width: min(440px, 92vw);
  background: var(--ground-shell);
  border-left: 1px solid var(--line);
  display: flex;
  flex-direction: column;
  z-index: 40;
  box-shadow: var(--shadow-overlay);
}

.chat-dock-header {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-3) var(--space-4);
  border-bottom: 1px solid var(--line);
}

.chat-dock-title {
  font-weight: 600;
  font-size: var(--text-sm);
  color: var(--ink-primary);
}

.chat-dock-actions {
  display: flex;
  gap: var(--space-2);
}

.dock-btn {
  padding: var(--space-1) var(--space-2);
  border: 1px solid var(--line);
  border-radius: var(--radius-sm);
  background: var(--ground-raised);
  color: var(--ink-primary);
  font-size: var(--text-xs);
  cursor: pointer;
}

.chat-dock-body {
  flex: 1;
  min-height: 0;
  overflow-y: auto;
}
</style>
