// The builder's side of the conversation (v14 §10.3). It is a fixed script, not a
// model: it says only what it has written into the draft.
import type { components } from '../../api/generated/control-plane/schema'
import {
  allowedKinds,
  family,
  harnessKey,
  inferKind,
  instructionsFor,
  KIND_IO,
  KIND_LABEL,
  labelName,
  slugName,
  STAGE_LABEL,
  templates,
  TRIGGERS,
  type Draft,
  type Kind,
  type Mode,
  type OnProblem,
  type Stage,
} from './builder.adapter'

export type Harness = components['schemas']['Harness']
export interface ModelChoice {
  source: string
  model: string
}

export type Turn = 'describe' | 'trigger' | 'question' | 'refine'

export interface Context {
  mode: Mode
  stage: Stage
  turn: Turn
  draft: Draft | null
  models: ModelChoice[]
  devModel: string
  harnesses: Harness[]
}

export interface Reply {
  text: string
  chips: string[]
  turn: Turn
  draft: Draft | null
  tab?: 'configure' | 'test'
}

const TRY = 'Try it on the last 5 runs'
const DONE = 'That’s it'
const BROWSE = 'Browse all harnesses'

export const installed = (harnesses: Harness[]): Harness[] =>
  harnesses.filter((h) => h.status === 'installed')

/** A check never runs on the family dev runs on (ADR-6). */
export function modelRefused(kind: Kind, model: string, devModel: string): boolean {
  const dev = family(devModel)
  return kind === 'check' && dev !== '' && family(model) === dev
}

/** What a change of kind takes with it: access, harness and the model rule. */
export function withKind(
  draft: Draft,
  kind: Kind,
  ctx: Pick<Context, 'models' | 'devModel' | 'harnesses'>,
): Draft {
  const next: Draft = { ...draft, kind }
  if (kind === 'do') {
    const first = installed(ctx.harnesses)[0]
    next.harness = next.harness || (first ? harnessKey(first) : 'claude_code')
    next.access = 'write'
    return next
  }
  if (next.access === 'write') next.access = 'read'
  if (kind !== 'check') return next
  if (next.model === null || modelRefused(kind, next.model, ctx.devModel)) {
    const pick = ctx.models.find((m) => !modelRefused(kind, m.model, ctx.devModel))
    next.source = pick?.source ?? ''
    next.model = pick?.model ?? null
  }
  return next
}

export function newDraft(
  ctx: Pick<Context, 'mode' | 'models' | 'devModel' | 'harnesses'>,
  seed: {
    name: string
    description: string
    kind: Kind
    instructions?: string
    trigger?: string
  },
): Draft {
  const { kind } = seed
  const skills = kind === 'check' ? ['review-checklist'] : []
  if (kind === 'check' && /secur/i.test(seed.description)) skills.push('security-basics')
  if (kind === 'do') skills.push('repo-conventions')
  const base: Draft = {
    name: seed.name,
    description: seed.description,
    kind,
    instructions: seed.instructions || instructionsFor(kind, seed.description, seed.name),
    source: '',
    model: null,
    harness: '',
    access: ctx.mode === 'automation' && kind === 'check' ? 'comment' : 'read',
    integrations: kind === 'ask' ? ['Linear', 'Slack'] : kind === 'research' ? ['Web'] : ['GitHub'],
    skills,
    readsMemory: kind !== 'research',
    onProblem: ctx.mode === 'automation' ? 'comment' : 'block',
    asks: kind === 'write' ? 'tech-lead' : 'product-owner',
    trigger: seed.trigger ?? '',
    runAs: 'service',
  }
  return withKind(base, kind, ctx)
}

export function intro(mode: Mode, stage: Stage, after: string): string {
  if (mode === 'automation') {
    return 'Let’s set up an automation. Describe what should happen and when, or start from a template.'
  }
  if (mode === 'agent') return 'Describe the agent you want, or start from a template.'
  const kinds = allowedKinds(mode, stage)
    .map((k) => KIND_LABEL[k].toLowerCase())
    .join(' or ')
  const where = after ? `${STAGE_LABEL[stage]}, after ${after}` : STAGE_LABEL[stage]
  return `Adding a step to ${where}. Here a step can ${kinds}. Describe what it should do, or pick one of these.`
}

const slugOf = (label: string): string => label.toLowerCase().replace(/ /g, '-')

function question(mode: Mode, draft: Draft, harnesses: Harness[]): [string, string[]] {
  switch (draft.kind) {
    case 'check':
      return [
        'What should happen when it finds a problem?',
        mode === 'automation'
          ? ['Only comment on the PR', 'Request changes on the PR', 'Ask the Tech lead']
          : ['Block and send back to Code', 'Ask the Tech lead', 'Only comment on the PR'],
      ]
    case 'ask':
      return ['Who should answer its questions?', ['Product owner', 'Designer', 'Tech lead']]
    case 'research':
      return ['Where should it look?', ['The web', 'Web + Linear and Sentry history']]
    case 'write':
      return [
        'Who approves the document?',
        ['Nobody, just attach it', 'Tech lead', 'Product owner'],
      ]
    case 'do':
      return [
        'It needs a harness to run in. Which one?',
        [...installed(harnesses).map((h) => h.name), BROWSE],
      ]
  }
}

const suggestedSkill = (draft: Draft): string | null => {
  const want = draft.kind === 'check' && !draft.skills.includes('sql-safety')
  const skill = want ? 'sql-safety' : 'repo-conventions'
  return draft.skills.includes(skill) ? null : skill
}

function nextChips(draft: Draft): string[] {
  const skill = suggestedSkill(draft)
  return [TRY, ...(skill ? [`Add the skill ${skill}`] : []), DONE]
}

function modelLine(ctx: Context, draft: Draft): string | null {
  if (draft.kind === 'do') return null
  if (draft.model === null) {
    return draft.kind === 'check'
      ? '• Model: none allowed yet. Connect a model outside dev’s family before it runs.'
      : '• Model: the project default.'
  }
  if (draft.kind !== 'check' || !ctx.devModel) return `• Model: ${draft.model}.`
  return `• Model: ${draft.model}. Dev runs on ${ctx.devModel}, and a checker on the same weights tends to agree with it (ADR-6).`
}

function describe(text: string, ctx: Context): Reply {
  const { mode, stage } = ctx
  const template = templates(mode, stage).find((row) => row.label === text)
  const description = (template?.description ?? text).replace(/\s+/g, ' ').trim()
  const kind = template?.kind ?? inferKind(description, allowedKinds(mode, stage))
  const name = template && mode !== 'automation' ? labelName(template.label) : slugName(description)
  const draft = newDraft(ctx, { name, description, kind, trigger: template?.trigger })

  const what = mode === 'automation' ? 'automation' : mode === 'step' ? 'step' : 'agent'
  const article = kind === 'ask' ? 'an' : 'a'
  const access = {
    read: 'read-only',
    comment: 'read and comment on PRs',
    write: 'write in its own branch',
  }[draft.access]
  const lines = [
    `Drafted ${name}, ${article} ${KIND_LABEL[kind]} ${what}: ${KIND_IO[kind]}.`,
    modelLine(ctx, draft),
    `• Access: ${access}${draft.readsMemory ? '; reads gotchas and gate decisions from project memory' : ''}.`,
    draft.skills.length ? `• Skills: ${draft.skills.join(', ')}.` : null,
    mode === 'automation' ? '• Runs as a service account on the team budget.' : null,
    '',
  ].filter((line): line is string => line !== null)

  if (mode === 'automation' && !draft.trigger) {
    lines.push('When should it run?')
    return { text: lines.join('\n'), chips: TRIGGERS.slice(0, 6), turn: 'trigger', draft }
  }
  const [ask, chips] = question(mode, draft, ctx.harnesses)
  const runs = mode === 'automation' ? `It runs on: ${draft.trigger}. ` : ''
  lines.push(`${runs}One question: ${ask}`)
  return { text: lines.join('\n'), chips, turn: 'question', draft }
}

const same = (a: string, b: string): boolean => a.toLowerCase() === b.toLowerCase()

function answer(choice: string, ctx: Context, draft: Draft): Reply {
  if (choice === BROWSE) {
    return {
      text: 'The full list is on the right: installed harnesses first, then the registry. Pick one there; I’ll keep the rest as it is.',
      chips: [TRY, DONE],
      turn: 'refine',
      draft,
      tab: 'configure',
    }
  }
  const next = { ...draft }
  let note = ''
  if (next.kind === 'check') {
    const onProblem: OnProblem = /block|request changes/i.test(choice)
      ? 'block'
      : /ask/i.test(choice)
        ? 'ask'
        : 'comment'
    next.onProblem = onProblem
  } else if (next.kind === 'ask') {
    next.asks = slugOf(choice)
  } else if (next.kind === 'write') {
    next.asks = /nobody/i.test(choice) ? 'nobody' : slugOf(choice)
  } else if (next.kind === 'research') {
    next.integrations = /linear/i.test(choice) ? ['Web', 'Linear', 'Sentry'] : ['Web']
  } else {
    const harness = ctx.harnesses.find((h) => h.name === choice)
    if (harness) {
      next.harness = harnessKey(harness)
      if (!harness.asks_a_person) {
        note = ` Note: ${harness.name} cannot pause for a person, so access rules that should ask will deny instead.`
      }
    }
  }
  return { text: `Done.${note}`, chips: nextChips(next), turn: 'refine', draft: next }
}

const INTEGRATIONS = ['GitHub', 'Linear', 'Slack', 'Sentry', 'Figma', 'Web']

function useModel(word: string, ctx: Context, draft: Draft): [string, Draft] {
  if (draft.kind === 'do') {
    return ['A Do agent runs in a harness, which picks its own model.', draft]
  }
  const matches = ctx.models.filter((m) => m.model.toLowerCase().includes(word.toLowerCase()))
  if (!matches.length) return [`No connected model matches ${word}.`, draft]
  const pick = matches.find((m) => !modelRefused(draft.kind, m.model, ctx.devModel))
  if (!pick) {
    return [
      `${word} is in the same family as dev’s model (${ctx.devModel}), so a check cannot use it (ADR-6).`,
      draft,
    ]
  }
  return [`Switched to ${pick.model}.`, { ...draft, source: pick.source, model: pick.model }]
}

function refine(text: string, ctx: Context, draft: Draft): Reply {
  const reply = (said: string, next: Draft, chips: string[] = [TRY, DONE]): Reply => ({
    text: said,
    chips,
    turn: 'refine',
    draft: next,
  })
  if (/^try it/i.test(text)) {
    const rest = nextChips(draft).slice(1)
    return {
      ...reply('The Test tab runs it on recent runs of this project.', draft, rest),
      tab: 'test',
    }
  }
  const skill = text.match(/^add the skill (\S+)$/i)?.[1]
  if (skill) {
    const skills = draft.skills.includes(skill) ? draft.skills : [...draft.skills, skill]
    return reply(`Added ${skill}.`, { ...draft, skills })
  }
  if (/^(that.?s it|done|ok)\.?$/i.test(text)) {
    return reply(
      'Ready. It starts in shadow: it watches runs and decides nothing until you make it live.',
      draft,
      [],
    )
  }
  const word = text.match(/^use\s+([\w.-]+)$/i)?.[1]
  if (word) {
    const [said, next] = useModel(word, ctx, draft)
    return reply(said, next)
  }
  const added = text.match(/^also read (\w+)$/i)?.[1]
  const integration = INTEGRATIONS.find((name) => added && same(name, added))
  if (integration) {
    const integrations = draft.integrations.includes(integration)
      ? draft.integrations
      : [...draft.integrations, integration]
    return reply(`It can now use ${integration} through the project’s connection.`, {
      ...draft,
      integrations,
    })
  }
  if (/\b(remember|learn)/i.test(text)) {
    return reply('Learning from corrections is planned, so nothing changed.', draft)
  }
  return reply('Added that to its instructions.', {
    ...draft,
    instructions: `${draft.instructions}\n\nAlso: ${text}`,
  })
}

export function respond(text: string, ctx: Context): Reply {
  const { draft } = ctx
  if (ctx.turn === 'describe' || !draft) return describe(text, ctx)
  if (ctx.turn === 'trigger') {
    const trigger = TRIGGERS.find((label) => same(label, text))
    if (trigger) {
      const next = { ...draft, trigger }
      const [ask, chips] = question(ctx.mode, next, ctx.harnesses)
      return { text: `It runs on: ${trigger}. ${ask}`, chips, turn: 'question', draft: next }
    }
  }
  if (ctx.turn === 'question') {
    const choice = question(ctx.mode, draft, ctx.harnesses)[1].find((chip) => same(chip, text))
    if (choice) return answer(choice, ctx, draft)
  }
  return refine(text, ctx, draft)
}

/** What a seeded draft (Duplicate) opens with. */
export const seeded = (name: string): Reply => ({
  text: `Copied ${name}. Change anything on the right, or tell me what to change.`,
  chips: [TRY, DONE],
  turn: 'refine',
  draft: null,
})
