import { ref } from 'vue'
import { defineStore } from 'pinia'
import { controlPlane as defaultControlPlane } from '../api/clients'
import type { components } from '../api/generated/control-plane/schema'
import type { EventHintPayload } from './events.store'

export type Thread = components['schemas']['Thread']
export type ControlPlaneClient = typeof defaultControlPlane

export const useShellStore = defineStore('shell', () => {
  const inboxForMeCount = ref(0)
  const workInFlightCount = ref(0)
  const agentsOnlineCount = ref(0)
  const liveSwarmIds = ref<string[]>([])
  const threads = ref<Thread[]>([])
  const workVersion = ref(0)
  const decisionVersion = ref(0)
  const chatVersion = ref(0)
  const loading = ref(false)
  const error = ref<string | null>(null)

  function notifyWorkChanged(): void {
    workVersion.value += 1
  }

  function notifyDecisionsChanged(): void {
    decisionVersion.value += 1
  }

  function notifyChatChanged(): void {
    chatVersion.value += 1
  }

  async function refresh(
    projectIds: string[],
    selectedProjectId: string | null,
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<void> {
    if (projectIds.length === 0) {
      inboxForMeCount.value = 0
      workInFlightCount.value = 0
      agentsOnlineCount.value = 0
      threads.value = []
      return
    }
    loading.value = true
    error.value = null
    const scopeIds = selectedProjectId ? [selectedProjectId] : projectIds
    const scopeSet = new Set(scopeIds)

    try {
      const [countersRes, connectionsRes, ...threadResponses] = await Promise.all([
        client.GET('/runs/counters', {
          params: { query: selectedProjectId ? { project: selectedProjectId } : {} },
        }),
        client.GET('/agent-connections'),
        ...scopeIds.map((project_id) =>
          client.GET('/chat/threads', { params: { query: { project_id } } }),
        ),
      ])

      if (countersRes.response.ok && countersRes.data) {
        inboxForMeCount.value = countersRes.data.needs_me
        workInFlightCount.value = countersRes.data.in_progress
      }

      if (connectionsRes.response.ok && connectionsRes.data) {
        agentsOnlineCount.value = connectionsRes.data.items.filter(
          (item) => item.state === 'live' && scopeSet.has(item.project.id),
        ).length
      }

      const merged = new Map<string, Thread>()
      for (const res of threadResponses) {
        if (res.response.ok && res.data) {
          for (const thread of res.data.items) merged.set(thread.id, thread)
        }
      }
      threads.value = Array.from(merged.values())
    } catch {
      error.value = 'Failed to refresh shell state'
    } finally {
      loading.value = false
    }
  }

  async function handleHint(
    hint: EventHintPayload,
    projectIds: string[],
    selectedProjectId: string | null,
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<boolean> {
    if (selectedProjectId && hint.project_id !== selectedProjectId) return false
    if (!projectIds.includes(hint.project_id)) return false
    if (
      hint.type === 'run.started' ||
      hint.type === 'run.outcome_changed' ||
      hint.type === 'swarm.counters_changed'
    ) {
      notifyWorkChanged()
    } else if (hint.type === 'decision.opened' || hint.type === 'decision.closed') {
      notifyDecisionsChanged()
    } else if (hint.type === 'message.posted' || hint.type === 'card.proposed') {
      notifyChatChanged()
    }
    await refresh(projectIds, selectedProjectId, client)
    return true
  }

  return {
    inboxForMeCount,
    workInFlightCount,
    agentsOnlineCount,
    liveSwarmIds,
    threads,
    workVersion,
    decisionVersion,
    chatVersion,
    loading,
    error,
    notifyWorkChanged,
    notifyDecisionsChanged,
    notifyChatChanged,
    refresh,
    handleHint,
  }
})
