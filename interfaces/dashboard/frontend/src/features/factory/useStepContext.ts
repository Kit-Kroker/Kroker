// The project's side of the simple view: which model answers for each role,
// who decides each gate, and the sources a role may move to (FR-CON-012).
import { ref, watch } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useUiStore } from '../../app/ui.store'

type Schemas = components['schemas']
type Routing = Schemas['Routing']
type Source = Schemas['ModelSourcePage']['items'][number]
type Mapping = Schemas['Deciders']['mappings'][number]
type Member = Schemas['Member']

export function useStepContext(projectId: () => string | null) {
  const ui = useUiStore()
  const routing = ref<Routing | null>(null)
  const sources = ref<Source[]>([])
  const mappings = ref<Mapping[]>([])
  const members = ref<Member[]>([])
  const busy = ref(false)
  let round = 0

  async function quiet<T>(read: Promise<{ data?: T }>): Promise<T | null> {
    try {
      return (await read).data ?? null
    } catch {
      return null
    }
  }

  async function loadRouting(mine: number, project: string): Promise<void> {
    const data = await quiet(
      controlPlane.GET('/models/routing', { params: { query: { project } } }),
    )
    if (mine === round) routing.value = data
  }

  function load(): void {
    const mine = ++round
    const project = projectId()
    routing.value = null
    sources.value = []
    mappings.value = []
    members.value = []
    if (!project) return
    const params = { path: { project_id: project } }
    void loadRouting(mine, project)
    void quiet(controlPlane.GET('/models')).then((data) => {
      if (mine !== round || !data) return
      sources.value = data.items.filter((s) => s.projects.some((p) => p.id === project))
    })
    void quiet(controlPlane.GET('/projects/{project_id}/deciders', { params })).then((data) => {
      if (mine === round) mappings.value = data?.mappings ?? []
    })
    void quiet(controlPlane.GET('/projects/{project_id}/members', { params })).then((data) => {
      if (mine === round) members.value = data?.items ?? []
    })
  }

  /** Moves one role to a model; true once the routing is written. */
  async function setModel(role: string, model: string, source: string): Promise<boolean> {
    const current = routing.value
    const project = projectId()
    if (!current || !project || busy.value) return false
    const mine = round
    const listed = current.items.some((e) => e.role === role)
    const items = listed
      ? current.items.map((e) => (e.role === role ? { ...e, model, source } : e))
      : [...current.items, { role, model, source }]
    busy.value = true
    try {
      const { data, error, response } = await controlPlane.PUT('/models/routing', {
        params: { query: { project }, header: { 'If-Match': current.etag } },
        body: { items },
      })
      if (!response.ok || !data) {
        ui.toast(error?.detail ?? 'Could not change the routing', 'failed')
        if (response.status === 412) await loadRouting(mine, project)
        return false
      }
      ui.toast(`${role} → ${model} · ${source} · new runs use it`, 'done')
      if (mine === round) routing.value = data
      return true
    } catch {
      ui.toast('Could not change the routing', 'failed')
      return false
    } finally {
      busy.value = false
    }
  }

  watch(projectId, load, { immediate: true })

  return { routing, sources, mappings, members, busy, setModel }
}
