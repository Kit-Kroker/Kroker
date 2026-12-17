import { ref } from 'vue'
import { defineStore } from 'pinia'
import { controlPlane as defaultControlPlane } from '../api/clients'
import type { components } from '../api/generated/control-plane/schema'
import type { EventHintPayload } from './events.store'

export type Thread = components['schemas']['Thread']
export type ControlPlaneClient = typeof defaultControlPlane
type RunCard = components['schemas']['RunCard']

const PAGE = 100
// A bound on cursor paging, far above any real inbox.
const MAX_PAGES = 20

export const useShellStore = defineStore('shell', () => {
  const inboxForMeCount = ref(0)
  const workInFlightCount = ref(0)
  const agentsOnlineCount = ref(0)
  const liveSwarmIds = ref<string[]>([])
  const threads = ref<Thread[]>([])
  const runs = ref<Record<string, RunCard>>({})
  let latest = 0
  const companyName = ref('')
  const graphs = ref<{ name: string; sha: string }[]>([])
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

  // The install has one company and its name rarely changes: read once.
  async function loadCompany(client: ControlPlaneClient = defaultControlPlane): Promise<void> {
    try {
      const res = await client.GET('/company')
      if (res.data) companyName.value = res.data.name
    } catch {
      // The switcher shows the workspace name alone.
    }
  }

  // The shipped graphs change with a release, not while the console runs.
  async function loadGraphs(client: ControlPlaneClient = defaultControlPlane): Promise<void> {
    try {
      const res = await client.GET('/graphs/shipped')
      if (res.data) graphs.value = res.data.graphs.map(({ name, sha }) => ({ name, sha }))
    } catch {
      // The palette goes without its design commands.
    }
  }

  function reset(): void {
    inboxForMeCount.value = 0
    workInFlightCount.value = 0
    agentsOnlineCount.value = 0
    liveSwarmIds.value = []
    threads.value = []
    runs.value = {}
  }

  async function refresh(
    projectIds: string[],
    selectedProjectId: string | null,
    client: ControlPlaneClient = defaultControlPlane,
  ): Promise<void> {
    const ticket = ++latest
    if (projectIds.length === 0) {
      reset()
      return
    }
    loading.value = true
    error.value = null
    const scopeIds = selectedProjectId ? [selectedProjectId] : projectIds
    const project = selectedProjectId ? { project: selectedProjectId } : {}
    // Each read stands alone: a failed one keeps what it fed last time.
    const stale = () => ticket !== latest
    const failed = () => {
      if (!stale()) error.value = 'Failed to refresh shell state'
    }

    async function counters(): Promise<void> {
      const res = await client.GET('/runs/counters', { params: { query: project } })
      if (stale() || !res.data) return
      workInFlightCount.value = res.data.in_progress
    }

    // FR-SH-001: the badge is the caller's "For me" list, which has no count
    // field, so the pages are counted.
    async function inbox(): Promise<void> {
      let count = 0
      let cursor: string | null = null
      for (let page = 0; page < MAX_PAGES; page++) {
        const res: { data?: components['schemas']['DecisionList'] } = await client.GET(
          '/decisions',
          {
            params: {
              query: { tab: 'for_me', limit: PAGE, ...project, ...(cursor ? { cursor } : {}) },
            },
          },
        )
        if (stale() || !res.data) return
        count += res.data.items.length
        cursor = res.data.next_cursor
        if (!cursor) break
      }
      inboxForMeCount.value = count
    }

    async function agents(): Promise<void> {
      const res = await client.GET('/agent-connections')
      if (stale() || !res.data) return
      agentsOnlineCount.value = res.data.items.filter(
        (item) => item.state === 'live' && scopeIds.includes(item.project.id),
      ).length
    }

    async function swarms(): Promise<void> {
      const res = await client.GET('/runs', {
        params: { query: { mode: 'swarm', outcome: 'running', ...project } },
      })
      if (stale() || !res.data) return
      liveSwarmIds.value = res.data.items.map((run) => run.id)
    }

    // The threads, then the runs they point at.
    async function chats(): Promise<void> {
      const [recent, ...pages] = await Promise.all([
        client.GET('/runs', { params: { query: { limit: PAGE, ...project } } }),
        ...scopeIds.map((project_id) =>
          client.GET('/chat/threads', { params: { query: { project_id } } }),
        ),
      ])
      const merged = new Map<string, Thread>()
      for (const res of pages) {
        for (const thread of res.data?.items ?? []) merged.set(thread.id, thread)
      }
      // Rebuilt each time so old runs drop out; a failed read keeps what it had.
      const known: Record<string, RunCard> = recent.data ? {} : { ...runs.value }
      for (const run of recent.data?.items ?? []) known[run.id] = run
      const onPage = new Set(recent.data?.items.map((run) => run.id))
      await Promise.all(
        [...merged.values()].map(async ({ run_id }) => {
          if (!run_id || onPage.has(run_id)) return
          const res = await client.GET('/runs/{run_id}', { params: { path: { run_id } } })
          const run = res.data ?? runs.value[run_id]
          if (run) known[run_id] = run
        }),
      )
      if (stale()) return
      // One project whose threads failed to load must not drop the others.
      if (pages.every((res) => res.data)) threads.value = [...merged.values()]
      else failed()
      runs.value = known
    }

    await Promise.all(
      [counters(), inbox(), agents(), swarms(), chats()].map((read) => read.catch(failed)),
    )
    if (!stale()) loading.value = false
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
    runs,
    companyName,
    loadCompany,
    graphs,
    loadGraphs,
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
