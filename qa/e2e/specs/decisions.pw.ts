import { readFileSync } from 'node:fs'
import { expect, test, type Page } from '@playwright/test'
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
 * Q307 — decisions: who decides, the decision card, answers, proposals.
 * Source: .specify/specs/027-p7-console/spec-decisions.md (cited per test).
 *
 * Persona precondition: each test that acts as a persona other than Ann calls
 * identityCaseOf(key) first. Until CR-QA-02 gives that persona an identity
 * example it throws, naming the gap.
 *
 * Frozen-surface gap (the report): useScenario steers identity_getMe only for a
 * scenario that touches it, and these decision scenarios do not. So even after
 * the CR, a persona test signs in as the MSW default (Ann) and asserts the routed
 * persona's view. Such an assertion fails on the wrong persona, which is the
 * binding this file can give until identity can be steered per persona.
 */

const CONTRACT = new URL('../../../api/examples/control-plane/decisions/', import.meta.url)

/** The refusal text from a contract example, so the spec never restates it. */
function refusalDetail(example: string): string {
  const match = /^\s*detail:\s*(.+?)\s*$/m.exec(readFileSync(new URL(example, CONTRACT), 'utf8'))
  if (!match?.[1]) throw new Error(`${example} has no detail line`)
  return yamlScalar(match[1])
}

/** The "For me" list in Inbox: the decisions this person answers. */
function forMe(page: Page) {
  return page.getByRole('region', { name: 'For me' })
}

/** The "My projects" list in Inbox: every decision in the person's projects, with who it waits on. */
function myProjects(page: Page) {
  return page.getByRole('region', { name: 'My projects' })
}

/** Presses the first outcome button of the first card in For me. Outcome copy is not in the spec. */
async function answerFirst(page: Page): Promise<void> {
  await forMe(page).getByRole('article').first().getByRole('button').first().click()
}

test('AS-DEC-01 each person sees the decisions their role is mapped to', async ({ browser }) => {
  // spec-decisions.md:63 — Pat's For me holds exactly clarify; Olga's holds budget,
  // lab.finalists and brain.revert_protected; Tess's holds every kind mapped to Tech lead;
  // everyone's My projects holds all of them.
  // Persona note: each iteration gates on its persona (CR-QA-02) and runs on its own page.
  const expectedKinds = {
    pat: { count: 1, kinds: ['clarify'] },
    olga: { count: 3, kinds: ['budget', 'lab.finalists', 'brain.revert_protected'] },
  } as const
  for (const key of ['pat', 'tess', 'olga'] as const) {
    identityCaseOf(key)
    const page = await browser.newPage()
    try {
      const handle = await useScenario(page, 'AS-DEC-01')
      await page.goto('/')
      await sidebarEntry(page, 'Inbox').click()
      if (key === 'tess') {
        // Tess's kinds are the Tech lead mapping, which the spec lists by mapping, not by name.
        await expect(forMe(page).getByRole('article').first()).toBeVisible()
      } else {
        const expected = expectedKinds[key]
        await expect(forMe(page).getByRole('article')).toHaveCount(expected.count)
        for (const kind of expected.kinds) {
          await expect(forMe(page).getByText(kind)).toBeVisible()
        }
      }
      await expect(myProjects(page).getByRole('article').first()).toContainText(/waiting on/)
      await handle.assertKnownCases()
    } finally {
      await page.close()
    }
  }
})

test('AS-DEC-02 an unmapped person cannot answer an open gate.plan; it stays open', async ({
  page,
}) => {
  // spec-decisions.md:69 — Given an open gate.plan in Billing, When Pat (not mapped) tries to
  // answer it through any surface, Then it is refused and the decision stays open.
  identityCaseOf('pat')
  const handle = await useScenario(page, 'AS-DEC-02')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()

  // Pat's For me does not hold a gate.plan card: the decision is routed to Tess.
  await expect(forMe(page).getByText('gate.plan')).toHaveCount(0)
  // The decision is still open in My projects, waiting on the mapped role.
  await expect(myProjects(page).getByRole('article').filter({ hasText: 'gate.plan' })).toContainText(
    /waiting on/,
  )
  // Attempt the answer through the surface Pat can reach: the card in My projects.
  await myProjects(page)
    .getByRole('article')
    .filter({ hasText: 'gate.plan' })
    .getByRole('button')
    .first()
    .click()
  await expect(page.getByRole('alert')).toContainText(
    refusalDetail('decisions_answerDecision.not-in-mapped-role-403.yaml'),
  )
  await expect(myProjects(page).getByRole('article').filter({ hasText: 'gate.plan' })).toContainText(
    /waiting on/,
  )
  await handle.assertKnownCases()
})

test('AS-DEC-03 remapping gate.plan moves the open decision to its new owner', async ({ page }) => {
  // spec-decisions.md:72 — Given an open gate.plan, When Olga remaps gate.plan to Product owner,
  // Then the decision leaves Tess's For me and appears in Pat's, without a reload beyond the
  // real-time budget. Olga's My projects shows the card as waiting on Pat (Pat is the product
  // owner it now routes to); Tess's and Pat's For me lists are a persona check the CR gates.
  identityCaseOf('olga')
  const handle = await useScenario(page, 'AS-DEC-03')
  await page.goto('/')
  await sidebarEntry(page, 'Settings').click()
  await page.getByRole('tab', { name: 'Who decides' }).click()
  await page.getByRole('combobox', { name: 'Who decides: gate.plan' }).selectOption('Product owner')
  await expect(page.getByRole('status')).toContainText(/saved|updated/i)
  await sidebarEntry(page, 'Inbox').click()
  await expect(myProjects(page).getByRole('article').filter({ hasText: 'gate.plan' })).toContainText(
    'waiting on Pat',
  )
  await handle.assertKnownCases()
})

test('AS-DEC-04 two Tech leads answer one decision; exactly one answer takes effect', async ({
  browser,
}) => {
  // spec-decisions.md:76 — Given two Tech leads, When both answer the same decision within a
  // second, one in Inbox and one in the chat, Then exactly one answer takes effect, the answering
  // surface of the other reports "already decided by ‹first› · ‹outcome›" (not success).
  identityCaseOf('tess')
  const inbox = await browser.newPage()
  const chat = await browser.newPage()
  try {
    const handleInbox = await useScenario(inbox, 'AS-DEC-04')
    const handleChat = await useScenario(chat, 'AS-DEC-04')
    await Promise.all([inbox.goto('/'), chat.goto('/')])
    await sidebarEntry(inbox, 'Inbox').click()
    await sidebarEntry(chat, 'Inbox').click()
    // The second Tech lead answers from the decision's chat, as the spec names.
    await forMe(chat).getByRole('article').first().getByRole('link', { name: 'Open the chat →' }).click()

    await Promise.all([answerFirst(inbox), chat.getByRole('article').first().getByRole('button').first().click()])

    // Exactly one of the two surfaces reports the other's answer.
    await expect
      .poll(async () => {
        const inboxSaw = await inbox.getByRole('alert').filter({ hasText: /already decided by .+ · / }).count()
        const chatSaw = await chat.getByRole('alert').filter({ hasText: /already decided by .+ · / }).count()
        return inboxSaw + chatSaw
      })
      .toBe(1)

    await handleInbox.assertKnownCases()
    await handleChat.assertKnownCases()
  } finally {
    await inbox.close()
    await chat.close()
  }
})

test('AS-DEC-08 a decision card reads the same in Inbox, the chat and the swarm view', async ({
  page,
}) => {
  // spec-decisions.md:93 — Given any open decision, When it is opened in Inbox, in the task's
  // chat and (for swarms) in the swarm view, Then the same card shows: kind label, who it is for,
  // a one-sentence lead, facts, one outcome line per button, "Open the chat →", "Also sent to
  // ‹names›" and a collapsed "Technical details". The swarm view is not checked here (the
  // swarm view is Q311's; see the report).
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-DEC-08')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  const card = forMe(page).getByRole('article').first()
  await expect(card.getByRole('link', { name: 'Open the chat →' })).toBeVisible()
  await expect(card.getByText(/Also sent to/)).toBeVisible()
  await expect(card.getByRole('button', { name: 'Technical details' })).toHaveAttribute(
    'aria-expanded',
    'false',
  )
  const heading = card.getByRole('heading').first()
  await expect(heading).toBeVisible()
  const headingText = (await heading.innerText()).trim()

  await card.getByRole('link', { name: 'Open the chat →' }).click()
  await expect(page.getByRole('article').filter({ hasText: headingText }).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-DEC-09 an answered decision leaves every For me list and the chat records it', async ({
  page,
}) => {
  // spec-decisions.md:99 — Given a decision is answered, When any surface shows it afterwards,
  // Then the card is gone from every For me list, the chat holds "‹name› decided · ‹outcome›",
  // and the card shows who decided and when. The fixture is the decided state (merge-decided);
  // "every For me list" is checked for the persona signed in here only.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-DEC-09')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  await expect(forMe(page).getByRole('article')).toHaveCount(0)
  await myProjects(page).getByRole('article').first().getByRole('link', { name: 'Open the chat →' }).click()
  await expect(page.getByText(/decided ·/).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-DEC-10 an escalation shows how many of the run\'s allowed requests it is', async ({
  page,
}) => {
  // spec-decisions.md:103 — Given a tool escalation that is the second of three allowed in the
  // run, When it is shown, Then the facts include "2 of 3 requests this run".
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-DEC-10')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  await expect(forMe(page).getByRole('article').first().getByText('2 of 3 requests this run')).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-DEC-12 agent-written text in a decision is framed as agent zone, never as a check', async ({
  page,
}) => {
  // spec-decisions.md:110 — Given a decision whose facts quote what an agent said, When it is
  // shown in Inbox or Slack, Then agent text is framed as agent zone and Kroker's check results
  // as system zone, and agent text cannot render as a check mark, status or button.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-DEC-12')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  const card = forMe(page).getByRole('article').first()
  const agentZone = card.getByRole('group', { name: /agent/i })
  await expect(agentZone).toBeVisible()
  await expect(card.getByRole('group', { name: /system|check/i })).toBeVisible()
  // Agent text cannot render as a control, a check mark or a status.
  await expect(agentZone.getByRole('button')).toHaveCount(0)
  await expect(agentZone.getByRole('checkbox')).toHaveCount(0)
  await expect(agentZone.getByRole('status')).toHaveCount(0)
  await expect(agentZone.getByRole('img')).toHaveCount(0)
  await handle.assertKnownCases()
})

test('AS-DEC-13 measuring a proposal reports before and after per metric, and changes nothing', async ({
  page,
}) => {
  // spec-decisions.md:117 — Given a proposal from the retro pass, When Dana presses "Measure on
  // benchmark", Then its state becomes "Measuring…", then "Measured · ‹verdict›" with before →
  // after per metric, and nothing changed in any definition.
  // The "nothing changed in any definition" half is not visible from the Inbox; see the report.
  identityCaseOf('dana')
  const handle = await useScenario(page, 'AS-DEC-13')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  await page.getByRole('button', { name: 'Measure on benchmark' }).click()
  await expect(page.getByText(/Measured ·/)).toBeVisible()
  await expect(page.getByText(/→/).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-DEC-14 applying a measured proposal makes a new version and leaves running runs alone', async ({
  page,
}) => {
  // spec-decisions.md:121 — Given a measured proposal, When Tess presses "Apply as new version",
  // Then the change passes the prompt gate and becomes a new version that new runs use; running
  // ones keep theirs. The running-run half needs run data the Inbox does not show; see the report.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-DEC-14')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  await page.getByRole('button', { name: 'Apply as new version' }).click()
  await expect(page.getByRole('status')).toContainText(/new version/i)
  await expect(page.getByText(/v\d+/).first()).toBeVisible()
  await handle.assertKnownCases()
})

test('AS-DEC-15 an unmeasured proposal offers no Apply and refuses the operation', async ({
  page,
}) => {
  // spec-decisions.md:124 — Given an unmeasured proposal, When anyone tries to apply it, Then
  // Apply is not offered and the operation is refused. The refusal half has no UI path to force
  // the call; this test binds the absence of Apply and that the proposal is still offered
  // measurement, which is what makes it unmeasured.
  identityCaseOf('tess')
  const handle = await useScenario(page, 'AS-DEC-15')
  await page.goto('/')
  await sidebarEntry(page, 'Inbox').click()
  await expect(page.getByRole('button', { name: 'Measure on benchmark' })).toBeVisible()
  await expect(page.getByRole('button', { name: 'Apply as new version' })).toHaveCount(0)
  await handle.assertKnownCases()
})
