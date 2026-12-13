import { defineStore } from 'pinia'
import { ref } from 'vue'
import type { ToastItem, ToastKind } from '@kroker/ui/components/toasts/Toasts.vue'

export interface Toast extends ToastItem {
  id: number
}

export const useUiStore = defineStore('ui', () => {
  const toasts = ref<Toast[]>([])
  const newWorkOpen = ref(false)
  const newWorkMode = ref<'chain' | 'swarm'>('chain')
  const newWorkGoal = ref('')
  const chatDockOpen = ref(false)
  const chatDockThreadId = ref<string | null>(null)
  let next = 1

  // P7 FR-X-012: success/info last 2.8 s, error toasts 5.2 s.
  function toast(msg: string, kind: ToastKind = 'done') {
    const id = next++
    const duration = kind === 'failed' ? 5200 : 2800
    toasts.value.push({ id, msg, kind })
    setTimeout(() => {
      toasts.value = toasts.value.filter((t) => t.id !== id)
    }, duration)
  }

  function openNewWork(opts?: { mode?: 'chain' | 'swarm'; goal?: string }) {
    newWorkMode.value = opts?.mode ?? 'chain'
    newWorkGoal.value = opts?.goal ?? ''
    newWorkOpen.value = true
  }

  function closeNewWork() {
    newWorkOpen.value = false
  }

  function openChatDock(threadId?: string | null) {
    if (threadId !== undefined) chatDockThreadId.value = threadId
    chatDockOpen.value = true
  }

  function closeChatDock() {
    chatDockOpen.value = false
  }

  function toggleChatDock(threadId?: string | null) {
    if (chatDockOpen.value) {
      closeChatDock()
    } else {
      openChatDock(threadId)
    }
  }

  return {
    toasts,
    newWorkOpen,
    newWorkMode,
    newWorkGoal,
    chatDockOpen,
    chatDockThreadId,
    toast,
    openNewWork,
    closeNewWork,
    openChatDock,
    closeChatDock,
    toggleChatDock,
  }
})
