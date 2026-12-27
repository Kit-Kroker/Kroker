<script setup lang="ts">
import { computed, nextTick, ref, watch } from 'vue'
import { useRouter } from 'vue-router'
import { decodeClassB } from '../../shared/classB'
import { useShellStore } from '../../app/shell.store'
import { useUiStore } from '../../app/ui.store'
import ChatView from './ChatView.vue'

// T1506 (v14 §2.2; P:2526-2532): the chat dock. The same thread as a
// floating panel over any screen: a slim header with the thread's title,
// Open full and a close, then the thread and the composer under it.

const ui = useUiStore()
const shell = useShellStore()
const router = useRouter()

const activeThreadId = computed(() => ui.chatDockThreadId ?? shell.threads[0]?.id ?? null)

// The thread's title as the sidebar lists it; "Chat" when there is none.
const title = computed(() => {
  const listed = shell.threads.find((thread) => thread.id === activeThreadId.value)
  return decodeClassB(listed?.title ?? '') || 'Chat'
})

// Opening moves focus to the message input (the composer takes it when it
// mounts); closing hands it back (NFR-P7-12). The dock is not modal.
const dock = ref<HTMLElement | null>(null)
const closeButton = ref<HTMLButtonElement | null>(null)
let opener: HTMLElement | null = null

watch(
  () => ui.chatDockOpen,
  async (open) => {
    if (open) {
      opener = document.activeElement as HTMLElement | null
      await nextTick()
      // nothing to type into (yet): at least land inside the dock
      if (!dock.value?.contains(document.activeElement)) closeButton.value?.focus()
      return
    }
    const held = dock.value?.contains(document.activeElement)
    await nextTick()
    if (held || document.activeElement === document.body) opener?.focus()
    opener = null
  },
  { immediate: true },
)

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
  <section
    v-if="ui.chatDockOpen"
    ref="dock"
    class="chat-dock"
    aria-label="Chat"
    data-testid="chat-dock"
  >
    <header class="chat-dock-header" data-testid="chat-dock-header">
      <span class="chat-dock-title" data-testid="chat-dock-title">{{ title }}</span>
      <button type="button" class="dock-open" data-testid="chat-dock-open-full" @click="openFull">
        Open full
      </button>
      <button
        ref="closeButton"
        type="button"
        class="dock-close"
        aria-label="Close chat"
        data-testid="chat-dock-close"
        @click="closeDock"
      >
        ×
      </button>
    </header>
    <div class="chat-dock-body">
      <ChatView :thread-id="activeThreadId" compact />
    </div>
  </section>
</template>

<style scoped>
.chat-dock {
  position: fixed;
  right: 0;
  top: 52px;
  bottom: 30px;
  width: 460px;
  max-width: 100vw;
  z-index: 30;
  display: flex;
  flex-direction: column;
  background: var(--ground-shell);
  border-left: 1px solid var(--line-strong);
  box-shadow: var(--shadow-overlay);
}

.chat-dock-header {
  flex: none;
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 12px 14px 12px 18px;
  border-bottom: 1px solid var(--line);
}

.chat-dock-title {
  flex: 1;
  min-width: 0;
  font-size: var(--text-md);
  font-weight: 600;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.dock-open {
  cursor: pointer;
  padding: 4px 9px;
  border-radius: var(--radius-6);
  border: 1px solid var(--line);
  background: none;
  color: var(--ink-secondary);
  font-family: inherit;
  font-size: var(--text-sm);
}

.dock-close {
  cursor: pointer;
  width: 28px;
  height: 28px;
  border-radius: var(--radius-6);
  border: none;
  background: none;
  color: var(--ink-muted);
  font-family: inherit;
  font-size: var(--text-18);
  line-height: 1;
}

.chat-dock-body {
  flex: 1;
  min-height: 0;
  display: flex;
  flex-direction: column;
}

.chat-dock-body :deep(.chat-view) {
  flex: 1;
  min-height: 0;
}
</style>
