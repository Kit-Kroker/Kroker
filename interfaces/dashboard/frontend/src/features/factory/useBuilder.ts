// The builder's state: the conversation, the draft, what the panel needs to read,
// and the writes that save it.
import { computed, ref } from 'vue'
import { controlPlane } from '../../api/clients'
import type { components } from '../../api/generated/control-plane/schema'
import { useAuthStore } from '../../app/auth.store'
import { idempotencyKey } from '../../shared/idempotency'
import {
  agentSlug,
  allowedKinds,
  draftChanges,
  inferKind,
  NAME_SHAPE,
  templateFor,
  templates,
  triggerBody,
  type Draft,
  type Kind,
  type Mode,
  type Stage,
} from './builder.adapter'
import {
  intro,
  newDraft,
  respond,
  seeded,
  withKind,
  type Harness,
  type ModelChoice,
  type Turn,
} from './builder.script'

type DryRun = components['schemas']['AgentDryRunResult']['runs'][number]

export interface Message {
  who: 'kroker' | 'person'
  text: string
  chips: string[]
}

export interface Seed {
  name: string
  description: string
  kind?: Kind
  instructions?: string
}

export interface BuilderProps {
  mode: Mode
  stage?: Stage
  after?: string
  projectId: string | null
  seed?: Seed
}

export function useBuilder(props: BuilderProps) {
  const auth = useAuthStore()
  const messages = ref<Message[]>([])
  const draft = ref<Draft | null>(null)
  const turn = ref<Turn>('describe')
  const tab = ref<'configure' | 'test'>('configure')
  const harnesses = ref<Harness[]>([])
  const models = ref<ModelChoice[]>([])
  const devModel = ref('')
  /** The agent once it exists; later saves only write its draft. */
  const saved = ref<{ id: string; etag: string } | null>(null)
  const runs = ref<DryRun[] | null>(null)
  const busy = ref(false)
  const error = ref<string | null>(null)
  // Each open is numbered, so a late answer for a closed builder is dropped.
  let session = 0

  const stage = computed<Stage>(() => props.stage ?? 'build')
  const allowed = computed(() => allowedKinds(props.mode, stage.value))
  const context = () => ({
    mode: props.mode,
    stage: stage.value,
    models: models.value,
    devModel: devModel.value,
    harnesses: harnesses.value,
  })

  async function quiet<T>(read: Promise<{ data?: T }>): Promise<T | null> {
    try {
      return (await read).data ?? null
    } catch {
      return null
    }
  }

  async function loadDevModel(mine: number): Promise<void> {
    const list = await quiet(controlPlane.GET('/agents'))
    const dev = list?.items.find((agent) => agent.template === 'dev')
    if (!dev) return
    const config = await quiet(
      controlPlane.GET('/agents/{agent_id}/config', {
        params: {
          path: { agent_id: dev.id },
          ...(props.projectId ? { query: { project: props.projectId } } : {}),
        },
      }),
    )
    const model = config?.fields.find((field) => field.name === 'model')?.value
    if (mine === session && typeof model === 'string') devModel.value = model
  }

  async function load(mine: number): Promise<void> {
    await Promise.all([
      quiet(controlPlane.GET('/harnesses')).then((data) => {
        if (mine === session) harnesses.value = data?.items ?? []
      }),
      quiet(controlPlane.GET('/models')).then((data) => {
        if (mine !== session) return
        models.value = (data?.items ?? [])
          .filter((s) => !props.projectId || s.projects.some((p) => p.id === props.projectId))
          .flatMap((s) => s.models.map((model) => ({ source: s.id, model })))
      }),
      loadDevModel(mine),
    ])
  }

  /** A fresh conversation; a seed arrives already drafted. */
  function reset(): void {
    session += 1
    messages.value = []
    draft.value = null
    turn.value = 'describe'
    tab.value = 'configure'
    saved.value = null
    runs.value = null
    busy.value = false
    error.value = null
    devModel.value = ''
    const seed = props.seed
    if (seed) {
      const name = agentSlug(seed.name) || 'new-agent'
      const description = seed.description
      const kind = seed.kind ?? inferKind(description, allowed.value)
      draft.value = newDraft(context(), { ...seed, name, description, kind })
      const opening = seeded(name)
      turn.value = opening.turn
      messages.value = [{ who: 'kroker', text: opening.text, chips: opening.chips }]
    } else {
      messages.value = [
        {
          who: 'kroker',
          text: intro(props.mode, stage.value, props.after ?? ''),
          chips: templates(props.mode, stage.value).map((row) => row.label),
        },
      ]
    }
    const mine = session
    void load(mine).then(() => {
      // A draft made before the reads landed still has to meet the model rules.
      if (mine === session && draft.value) {
        draft.value = withKind(draft.value, draft.value.kind, context())
      }
    })
  }

  function say(text: string): void {
    const words = text.trim()
    if (!words || busy.value) return
    const reply = respond(words, { ...context(), turn: turn.value, draft: draft.value })
    messages.value = [
      ...messages.value.map((m) => ({ ...m, chips: [] })),
      { who: 'person', text: words, chips: [] },
      { who: 'kroker', text: reply.text, chips: reply.chips },
    ]
    draft.value = reply.draft
    turn.value = reply.turn
    if (reply.tab) tab.value = reply.tab
  }

  function update(patch: Partial<Draft>): void {
    if (!draft.value) return
    const next = { ...draft.value, ...patch }
    draft.value =
      patch.kind && patch.kind !== draft.value.kind ? withKind(next, patch.kind, context()) : next
  }

  async function patchAgent(agent: { id: string; etag: string }, body: Draft): Promise<boolean> {
    const {
      data,
      error: problem,
      response,
    } = await controlPlane.PATCH('/agents/{agent_id}/draft', {
      params: {
        path: { agent_id: agent.id },
        query: { scope: 'project' },
        header: { 'If-Match': agent.etag },
      },
      body: { changes: draftChanges(body) },
    })
    if (response.ok && data) {
      saved.value = { id: agent.id, etag: data.etag }
      return true
    }
    error.value = problem?.detail ?? 'Could not save the draft'
    if (response.status === 412) {
      const current = await quiet(
        controlPlane.GET('/agents/{agent_id}/draft', {
          params: { path: { agent_id: agent.id }, query: { scope: 'project' } },
        }),
      )
      if (current) saved.value = { id: agent.id, etag: current.etag }
    }
    return false
  }

  /** Creates the agent once, then writes the draft into it. */
  async function save(body: Draft): Promise<string | null> {
    if (!NAME_SHAPE.test(body.name)) {
      error.value = 'A name uses lowercase letters, digits and hyphens.'
      return null
    }
    if (!saved.value) {
      const {
        data,
        error: problem,
        response,
      } = await controlPlane.POST('/agents', {
        params: { header: { 'Idempotency-Key': idempotencyKey('agt') } },
        body: { name: body.name, template: templateFor(body.kind) },
      })
      if (!response.ok || !data) {
        error.value = problem?.detail ?? 'Could not create the agent'
        return null
      }
      saved.value = { id: data.id, etag: data.draft?.etag ?? '"0"' }
    }
    return (await patchAgent(saved.value, body)) ? saved.value.id : null
  }

  async function exclusively<T>(fallback: string, work: () => Promise<T>): Promise<T | null> {
    if (busy.value) return null
    busy.value = true
    error.value = null
    try {
      return await work()
    } catch {
      error.value = fallback
      return null
    } finally {
      busy.value = false
    }
  }

  async function automate(agent: string, body: Draft): Promise<boolean> {
    const trigger = triggerBody(body.trigger ?? '')
    const owner = auth.principal?.id
    if (!trigger || !owner) return false
    const { error: problem, response } = await controlPlane.POST('/automations', {
      params: { header: { 'Idempotency-Key': idempotencyKey('aut') } },
      body: {
        name: body.name,
        trigger,
        action: { kind: 'agent', agent },
        run_as: body.runAs === 'me' ? owner : 'kroker',
        budget_owner: owner,
      },
    })
    if (!response.ok) error.value = problem?.detail ?? 'Could not create the automation'
    return response.ok
  }

  /** The primary button. Answers what was made, or null when something refused. */
  async function create(): Promise<{ agentId: string; name: string; kind: Kind } | null> {
    const body = draft.value
    if (!body) return null
    return exclusively('Could not save the draft', async () => {
      const agentId = await save(body)
      if (!agentId) return null
      if (props.mode === 'automation' && !(await automate(agentId, body))) return null
      return { agentId, name: body.name, kind: body.kind }
    })
  }

  async function tryRuns(): Promise<void> {
    const body = draft.value
    if (!body) return
    await exclusively('Could not run the draft', async () => {
      const agentId = await save(body)
      if (!agentId) return
      const {
        data,
        error: problem,
        response,
      } = await controlPlane.POST('/agents/{agent_id}/dry-run', {
        params: {
          path: { agent_id: agentId },
          header: { 'Idempotency-Key': idempotencyKey('dry') },
        },
      })
      if (response.ok && data) runs.value = data.runs
      else error.value = problem?.detail ?? 'Could not run the draft'
    })
  }

  const ready = computed(
    () =>
      !!draft.value &&
      !busy.value &&
      (props.mode !== 'automation' || triggerBody(draft.value.trigger ?? '') !== null),
  )

  return {
    messages,
    draft,
    tab,
    harnesses,
    models,
    devModel,
    saved,
    runs,
    busy,
    error,
    stage,
    allowed,
    ready,
    reset,
    say,
    update,
    create,
    tryRuns,
  }
}
