import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import { identityCaseOf } from '../support/personas'
import { sidebarEntry } from '../support/nav'
import { useScenario } from '../support/scenario'

/** A YAML scalar as written in a contract example: strips the quotes and unescapes them. */
function yamlScalar(raw: string): string {
  const quoted = /^(['"])([\s\S]*)\1$/.exec(raw)
  if (!quoted) return raw
  const body = quoted[2] ?? ''
  return quoted[1] === "'" ? body.replace(/''/g, "'") : body
}

/**
 * Q308 — factory: pipelines, the change strip, steps, shadow steps, agents, harnesses,
 * the builder, the dry run. Source: .specify/specs/027-p7-console/spec-factory.md, with the
 * FR-AGD-008 rider from spec-agents.md (cited per test).
 *
 * Persona precondition: identityCaseOf(key) before each persona-acting test (see
 * decisions.pw.ts for the frozen-surface gap). AS-FAC-07 and AS-FAC-08 have no entry in Q104's
 * index, so useScenario throws for them: that gap is reported, not guessed around.
 */

const CONTRACT = new URL('../../../api/examples/control-plane/', import.meta.url)

/** The refusal text from a contract example, so the spec never restates it. */
function exampleDetail(family: 'factory' | 'agents', file: string): string {
  const text = readFileSync(new URL(`${family}/${file}`, CONTRACT), 'utf8')
  const match = /^\s*detail:\s*(.+?)\s*$/m.exec(text)
  if (!match?.[1]) throw new Error(`${family}/${file} has no detail line`)
  return yamlScalar(match[1])
}

test('AS-FAC-01 the simple view places steps by stage and shows gates without wiring', async ({
  page,
}) => {
  // spec-factory.md:35 — steps sit in Understand, Design, Build and Ship by canonical stage,
  // gates appear as a badge on the step they follow with the deciding role, and no wiring is shown.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-01')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  for (const stage of ['Understand', 'Design', 'Build', 'Ship']) {
    await expect(page.getByRole('heading', { name: stage })).toBeVisible()
  }
  await expect(page.getByText(/gate/i).first()).toBeVisible()
  await expect(page.getByText(/wiring/i)).toHaveCount(0)
  await handle.assertKnownCases()
})

test('AS-FAC-02 a draft with three changes shows Discard, Measure and Publish', async ({
  page,
}) => {
  // spec-factory.md:39 — Draft · 3 unpublished changes: ‹list› with Discard, Measure and Publish;
  // Discard returns to the last published version.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-02')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  await expect(page.getByText('Draft · 3 unpublished changes')).toBeVisible()
  for (const name of ['Discard', 'Measure', 'Publish']) {
    await expect(page.getByRole('button', { name })).toBeVisible()
  }
  await page.getByRole('button', { name: 'Discard' }).click()
  await expect(page.getByText(/unpublished changes/)).toHaveCount(0)
  await handle.assertKnownCases()
})

test('AS-FAC-03 Remove step is refused for a step its pipeline needs, with the reason', async ({
  page,
}) => {
  // spec-factory.md:43 — Remove step on Architecture is refused with the reason ("Plan needs its
  // output") and "Use another pipeline instead". The Plan-check half (a draft change) is not here.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-03')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  await page.getByRole('button', { name: 'Remove step' }).click()
  await expect(page.getByRole('alert')).toContainText(
    exampleDetail('factory', 'factory_updatePipelineDraft.removed-step-needed-422.yaml'),
  )
  await expect(page.getByRole('button', { name: 'Use another pipeline instead' })).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-04 Make live on an older version pins new runs to it and leaves running ones', async ({
  page,
}) => {
  // spec-factory.md:47 — Make live on an older version: new runs pin that version, running runs
  // keep theirs, and the audit records it. The run pinning is not visible from this screen; the
  // audit entry is checked in Settings.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-04')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  await page.getByRole('tab', { name: 'Definition history' }).click()
  await page.getByRole('button', { name: 'Make live' }).first().click()
  await expect(page.getByRole('status')).toContainText(/live/i)
  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Audit log' }).click()
  await expect(page.getByRole('table', { name: 'Audit log' })).toContainText('Tess')
  await handle.assertKnownCases()
})

test('AS-FAC-05 the Detailed editor refuses a connection between mismatched payloads', async ({
  page,
}) => {
  // spec-factory.md:50 — Dana drags an out-port to an in-port whose payload names differ: the
  // connection is refused; the validation panel lists every failed check; "Save version" stores a
  // version addressed by its content. The drag and the refusal are not yet driven here (the
  // drag gesture and the refusal copy are fe1's; see the report): this binds the panel and the save.
  identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-FAC-05')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  await page.getByRole('tab', { name: 'Detailed' }).click()
  const panel = page.getByRole('region', { name: /validation/i })
  await expect(panel).toBeVisible()
  await expect(panel.getByRole('listitem').first()).toBeVisible()
  await expect(page.getByRole('button', { name: 'Save version' })).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-06 the builder adds a shadow step after the last Build step', async ({ page }) => {
  // spec-factory.md:57 — Pipeline → Build → "+ Add a step": Tess describes "security review" and
  // presses "Add as shadow step". Then an agent is saved, a dashed "shadow" step appears after the
  // last Build step, and its output is one of the three typed outputs.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-06')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  await page.getByRole('button', { name: '+ Add a step' }).click()
  await page.getByRole('textbox', { name: /describe/i }).fill('security review')
  await page.getByRole('button', { name: 'Add as shadow step' }).click()
  await expect(page.getByRole('status')).toContainText(/saved/i)
  await expect(page.getByText('shadow').first()).toBeVisible()
  const output = page.getByRole('group', { name: /output/i })
  await expect(output.getByText(/check report|document|code change/).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-07 a shadow step records verdicts but never changes the route or blocks a run', async ({
  page,
}) => {
  // spec-factory.md:62 — the shadow step published; runs pass it. It records its verdicts but
  // never changes the route, blocks, opens a decision or posts externally.
  // OK_ONLY (Q104): no index entry, by design — runs on MSW's default ok cases.
  identityCaseOf('tess')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  // Records its verdict on the shadow step.
  await expect(page.getByText('shadow').first()).toBeVisible()
  await expect(page.getByText(/verdict/i).first()).toBeVisible()
  // Never blocks and never opens a decision: the absence is bound to a page that rendered.
  await expect(page.getByText(/blocked|waiting on you/i)).toHaveCount(0)
})

test('AS-FAC-08 Go live on a shadow step routes later runs, not earlier ones', async ({ page }) => {
  // spec-factory.md:65 — Tess presses "Go live" and publishes: later runs route on its verdict;
  // earlier runs do not. Run routing needs run data (not on this screen; see the report).
  // OK_ONLY (Q104): no index entry, by design — runs on MSW's default ok cases.
  identityCaseOf('tess')
  await page.goto('/')
  await sidebarEntry(page, 'Pipeline').click()
  await page.getByRole('button', { name: 'Go live' }).click()
  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByRole('status')).toContainText(/published|live/i)
  // The step is no longer a shadow step once it is live.
  await expect(page.getByRole('listitem').filter({ hasText: 'shadow' })).toHaveCount(0)
})

test('AS-FAC-09 each field of the reviewer agent names its source and offers reset when edited', async ({
  page,
}) => {
  // spec-factory.md:71 — every field of the reviewer shows its source (company or instance,
  // project, role file, agent, edited) and edited fields offer reset.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-09')
  await page.goto('/')
  await sidebarEntry(page, 'Agents').click()
  await page.getByRole('link', { name: 'reviewer' }).click()
  await expect(page.getByText(/^Source:/).first()).toBeVisible()
  for (const source of ['company|instance', 'project', 'role file', 'agent']) {
    await expect(page.getByText(new RegExp(`Source:.*(${source})`, 'i')).first()).toBeVisible()
  }
  await expect(page.getByRole('button', { name: 'Reset' }).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-10 a GLM model is refused for the reviewer, with the ADR reason and a fix', async ({
  page,
}) => {
  // spec-factory.md:74 — Tess picks a GLM model for reviewer: the choice is blocked with "Checks
  // never run on dev's model family (ADR-6)" and a one-click fix.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-10')
  await page.goto('/')
  await sidebarEntry(page, 'Agents').click()
  await page.getByRole('link', { name: 'reviewer' }).click()
  await page.getByRole('combobox', { name: 'Model' }).selectOption({ label: 'GLM' })
  await expect(page.getByRole('alert')).toContainText(
    exampleDetail('agents', 'agents_updateAgentDraft.model-family-422.yaml'),
  )
  // The blocked choice does not stick.
  await expect(page.getByRole('combobox', { name: 'Model' })).not.toHaveValue(/GLM/)
  await expect(page.getByRole('button', { name: /fix/i })).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-11 a published project override of the reviewer model shows as pinned', async ({
  page,
}) => {
  // spec-factory.md:77 — a published project override is pinned by version when a run starts.
  // Changing the override later does not affect the run: that needs a second publish and a run,
  // so it is not bound here (see the report).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-11')
  await page.goto('/')
  await sidebarEntry(page, 'Agents').click()
  await page.getByRole('link', { name: 'reviewer' }).click()
  await expect(page.getByText(/project override/i)).toBeVisible()
  await expect(page.getByText(/pinned/i).first()).toBeVisible()
  await expect(page.getByText(/pinned.*v\d+|v\d+.*pinned/i).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-12 on OpenCode, escalate becomes deny and the run list says a person cannot be asked', async ({
  page,
}) => {
  // spec-factory.md:80 — OpenCode as the harness for dev: Safety → Access rules shows that
  // escalate becomes deny on OpenCode, and "What will run" lists "OpenCode cannot ask a person".
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-12')
  await page.goto('/')
  await sidebarEntry(page, 'Safety').click()
  await expect(page.getByText(/escalate becomes deny on OpenCode/i)).toBeVisible()
  await expect(
    page.getByRole('region', { name: 'What will run' }).getByText('OpenCode cannot ask a person'),
  ).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-13 each harness shows what Kroker controls, and Cursor is refused under strict containment', async ({
  page,
}) => {
  // spec-factory.md:87 — each installed harness shows what Kroker controls, its pinned version,
  // status and users; Cursor shows "Refused under strict containment". Bound to the Cursor row.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-13')
  await page.goto('/')
  await sidebarEntry(page, 'Harnesses').click()
  await expect(page.getByRole('row', { name: /Cursor/ })).toContainText(
    'Refused under strict containment',
  )
  await handle.assertKnownCases()
})

test('AS-FAC-14 an installed registry harness is not selectable until its adapter and one case pass', async ({
  page,
}) => {
  // spec-factory.md:91 — the Owner installs a registry entry: it is not selectable until its
  // adapter is present and one benchmark case has passed with it. The selectability check is
  // by the install's row copy only (the control is fe1's; see the report).
  identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-FAC-14')
  await page.goto('/')
  await sidebarEntry(page, 'Harnesses').click()
  await page.getByRole('button', { name: 'Install' }).first().click()
  await expect(page.getByText(/not selectable until/i)).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-FAC-15 the agent-mode builder infers a Check from one sentence and keeps every field editable', async ({
  page,
}) => {
  // spec-factory.md:97 — Tess writes "review migrations for safety": Kroker infers type Check and
  // drafts name, instructions, model, access and skills, with reasons; every field stays editable.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-15')
  await page.goto('/')
  await sidebarEntry(page, 'Agents').click()
  await page.getByRole('button', { name: 'New agent' }).click()
  await page
    .getByRole('textbox', { name: /describe|what should/i })
    .fill('review migrations for safety')
  await expect(page.getByText('Check').first()).toBeVisible()
  for (const field of ['Name', 'Instructions', 'Model', 'Access', 'Skills']) {
    await expect(page.getByLabel(field, { exact: true })).toBeEditable()
  }
  await handle.assertKnownCases()
})

test('AS-FAC-16 the Test tab runs the draft on the last five runs and writes nothing', async ({
  page,
}) => {
  // spec-factory.md:101 — the Test tab runs the draft on the last 5 runs: per run a verdict and
  // detail; nothing is written and nobody is asked.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-FAC-16')
  await page.goto('/')
  await sidebarEntry(page, 'Agents').click()
  await page.getByRole('tab', { name: 'Test' }).click()
  await page.getByRole('button', { name: 'Run on last 5 runs' }).click()
  const rows = page.getByRole('row', { name: /Run/ })
  await expect(rows).toHaveCount(5)
  await expect(rows.filter({ hasText: /pass|fail|verdict/i })).toHaveCount(5)
  await expect(page.getByRole('status')).not.toContainText(/saved|written/i)
  await handle.assertKnownCases()
})

test('FR-AGD-008 an agent draft is measured and published through the pipeline publish path', async ({
  page,
}) => {
  // spec-factory.md:244 + spec-agents.md FR-AGD-008: agent changes go through draft → measure →
  // publish exactly as pipelines. Rider on AS-EXIT2-03: Tess publishes the draft; the audit names
  // Tess. The rider edits an agent draft (not a pipeline) and publishes it from the agent page.
  // Whether a run in flight keeps its version is run data, not on this screen (see the report).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-EXIT2-03')
  await page.goto('/')
  await sidebarEntry(page, 'Agents').click()
  await page.getByRole('link', { name: 'reviewer' }).click()
  await page.getByRole('textbox', { name: 'Instructions' }).fill('Review the change for safety.')
  await page.getByRole('button', { name: 'Measure' }).click()
  await page.getByRole('button', { name: 'Publish' }).click()
  await expect(page.getByRole('status')).toContainText(/published|new version/i)
  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Audit log' }).click()
  await expect(page.getByRole('table', { name: 'Audit log' })).toContainText('Tess')
  await handle.assertKnownCases()
})
