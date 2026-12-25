// The Agents tab's reads and draft writes. Configs are kept per agent id, so
// a late answer can only ever land on the agent it was asked for.
import { computed, ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'
import { idempotencyKey } from '../../shared/idempotency'

type Schemas = components['schemas']
type Agent = Schemas['Agent']
type AgentConfig = Schemas['AgentConfig']
type AgentDraft = Schemas['AgentDraft']
type Version = Schemas['AgentVersion']
type Source = Schemas['ModelSourcePage']['items'][number]
type Change = AgentDraft['changes'][number]

export function useAgents(scope: () => 'instance' | 'project', projectId: () => string | null) {
  const ui = useUiStore()
  const agents = ref<Agent[]>([])
  const configs = ref<Record<string, AgentConfig>>({})
  const sources = ref<Source[]>([])
  const selectedId = ref<string | null>(null)
  const draft = ref<AgentDraft | null>(null)
  const versions = ref<Version[]>([])
  const busy = ref(false)
  const errors = ref<Record<string, string>>({})
  /** The catalog read did not answer: say so instead of an empty list. */
  const failed = ref(false)
  const confirming = ref(false)
  // A measurement publishes only the draft it measured.
  const measurement = ref<{ id: string; agent: string; etag: string } | null>(null)
  let round = 0

  const selected = computed(() => agents.value.find((a) => a.id === selectedId.value) ?? null)
  const config = computed(() =>
    selectedId.value ? (configs.value[selectedId.value] ?? null) : null,
  )

  async function quiet<T>(read: Promise<{ data?: T }>): Promise<T | null> {
    try {
      return (await read).data ?? null
    } catch {
      return null
    }
  }

  async function loadConfig(id: string): Promise<void> {
    const mine = round
    const project = scope() === 'project' ? projectId() : null
    const data = await quiet(
      controlPlane.GET('/agents/{agent_id}/config', {
        params: { path: { agent_id: id }, ...(project ? { query: { project } } : {}) },
      }),
    )
    if (data && mine === round) configs.value = { ...configs.value, [id]: data }
  }

  async function loadDraft(id: string): Promise<void> {
    const mine = round
    const data = await quiet(
      controlPlane.GET('/agents/{agent_id}/draft', {
        params: { path: { agent_id: id }, query: { scope: scope() } },
      }),
    )
    if (mine === round && id === selectedId.value) draft.value = data
  }

  async function loadVersions(id: string): Promise<void> {
    const data = await quiet(
      controlPlane.GET('/agents/{agent_id}/versions', { params: { path: { agent_id: id } } }),
    )
    if (id === selectedId.value) versions.value = data?.items ?? []
  }

  async function loadAgents(): Promise<void> {
    const data = await quiet(controlPlane.GET('/agents'))
    failed.value = !data
    if (!data) return
    agents.value = data.items
    for (const agent of data.items) void loadConfig(agent.id)
  }

  async function loadSources(): Promise<void> {
    const data = await quiet(controlPlane.GET('/models'))
    sources.value = data?.items ?? []
  }

  /** The draft, the versions and the config of the agent on screen. */
  async function loadSelected(): Promise<void> {
    const id = selectedId.value
    if (!id) return
    await Promise.all([loadConfig(id), loadDraft(id), loadVersions(id)])
  }

  function select(id: string): void {
    if (id === selectedId.value) return
    selectedId.value = id
    draft.value = null
    versions.value = []
    errors.value = {}
    confirming.value = false
    void Promise.all([loadDraft(id), loadVersions(id)])
  }

  /** Writes changes into the draft; refusals are kept under `row`. */
  async function patch(row: string, changes: Change[]): Promise<void> {
    const id = selectedId.value
    if (!id || busy.value) return
    busy.value = true
    errors.value = {}
    confirming.value = false
    const fallback = 'Could not update agent draft'
    try {
      const { data, error, response } = await controlPlane.PATCH('/agents/{agent_id}/draft', {
        params: {
          path: { agent_id: id },
          query: { scope: scope() },
          header: { 'If-Match': draft.value?.etag ?? '"0"' },
        },
        body: { changes },
      })
      if (response.ok && data) {
        if (id === selectedId.value) draft.value = data
        return
      }
      errors.value = { [row]: error?.detail ?? fallback }
      if (response.status === 412) await loadDraft(id)
    } catch {
      errors.value = { [row]: fallback }
    } finally {
      busy.value = false
    }
  }

  async function write(
    fallback: string,
    send: (id: string, etag: string) => Promise<string | null>,
  ): Promise<void> {
    const id = selectedId.value
    const etag = draft.value?.etag
    if (!id || !etag || busy.value) return
    busy.value = true
    try {
      const refused = await send(id, etag)
      if (refused !== null) ui.toast(refused || fallback, 'failed')
    } catch {
      ui.toast(fallback, 'failed')
    } finally {
      busy.value = false
    }
  }

  function discard(): void {
    void write('Could not discard the draft', async (id, etag) => {
      const { error, response } = await controlPlane.DELETE('/agents/{agent_id}/draft', {
        params: { path: { agent_id: id }, query: { scope: scope() }, header: { 'If-Match': etag } },
      })
      if (!response.ok) {
        if (response.status === 412) await loadDraft(id)
        return error?.detail ?? ''
      }
      measurement.value = null
      confirming.value = false
      ui.toast('Agent draft discarded', 'done')
      await loadSelected()
      return null
    })
  }

  function measure(): void {
    void write('Could not start the measurement', async (id, etag) => {
      const { data, error, response } = await controlPlane.POST(
        '/agents/{agent_id}/draft/measure',
        {
          params: {
            path: { agent_id: id },
            header: { 'Idempotency-Key': idempotencyKey('agm') },
          },
        },
      )
      if (!response.ok || !data) return error?.detail ?? ''
      measurement.value = { id: data.id, agent: id, etag }
      ui.toast('Measurement started · the result lands in your Inbox', 'done')
      return null
    })
  }

  function send(body: Schemas['AgentPublishRequest']): void {
    confirming.value = false
    void write('Could not publish draft', async (id) => {
      const { error, response } = await controlPlane.POST('/agents/{agent_id}/publish', {
        params: { path: { agent_id: id }, header: { 'Idempotency-Key': idempotencyKey('agp') } },
        body,
      })
      if (!response.ok) return error?.detail ?? ''
      measurement.value = null
      ui.toast('Agent published', 'done')
      await loadAgents()
      await loadSelected()
      return null
    })
  }

  function publish(): void {
    const held = measurement.value
    if (held && held.agent === selectedId.value && held.etag === draft.value?.etag) {
      send({ measurement_id: held.id })
    } else {
      confirming.value = true
    }
  }

  watch([scope, projectId], () => {
    round += 1
    configs.value = {}
    draft.value = null
    confirming.value = false
    void loadAgents()
    void loadSelected()
  })

  return {
    agents,
    failed,
    configs,
    sources,
    selectedId,
    selected,
    config,
    draft,
    versions,
    busy,
    errors,
    confirming,
    loadAgents,
    loadSources,
    loadSelected,
    select,
    patch,
    discard,
    measure,
    publish,
    publishUnmeasured: () => send({ unmeasured: true }),
    cancelPublish: () => (confirming.value = false),
  }
}
