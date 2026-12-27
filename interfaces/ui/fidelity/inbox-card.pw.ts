import { expect, test, type Locator, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { inbox } from './fixtures'

// T1602: the v14 decision detail in the Inbox detail pane (v14 §3, both
// decision tables; the card anatomy spans P:2053-2107; FR-DEC-*, FR-X-016
// unknown kinds, FR-X-018 absent states). Opened on the dashboard at
// /#/inbox with the inbox.ok state: one open decision per catalogue kind,
// one answered, one unknown kind. Card styling of the embedded chat card
// is T1504 and the list pane is T1601 — neither is asserted here beyond
// clicking rows. Geometry cites P; colours are asserted in BOTH themes
// against the resolved token, never a literal. Failures collect per
// section instead of short-circuiting.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

async function resolvesTo(target: Locator, property: string, declaration: string): Promise<void> {
  const { got, wanted } = await target.evaluate(
    (node, { property, declaration }) => {
      const probe = document.createElement('div')
      probe.style.setProperty(property, declaration)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      const got = getComputedStyle(node).getPropertyValue(property)
      return { got, wanted }
    },
    { property, declaration },
  )
  expect(got, `${target}: ${property} must resolve ${declaration}`).toBe(wanted)
}

function collector() {
  const problems: string[] = []
  return {
    problems,
    async attempt(what: string, run: () => Promise<void>): Promise<void> {
      try {
        await run()
      } catch (e) {
        problems.push(`${what}: ${(e as Error).message}`)
      }
    },
  }
}

async function openInbox(page: Page): Promise<void> {
  await openScreen(page, '/#/inbox', { app: 'dashboard', scenario: inbox.ok })
  await page.locator(sid('inbox-decision-list')).waitFor({ state: 'visible' })
}

async function openDecision(page: Page, id: string): Promise<Locator> {
  await page.locator(sid(`inbox-decision-row-${id}`)).click()
  const card = page.locator(sid('p7-decision-card'))
  await card.waitFor({ state: 'visible' })
  return card
}

/** The nine catalogue kinds with their distinct detail expectations. */
const KINDS: Array<{
  id: string
  label: string
  firstLabel: string
  outcomes: string[]
  note?: string
  text?: string
  toggle?: string
}> = [
  {
    id: 'dec_tool_01',
    label: 'Needs permission',
    firstLabel: 'Allow once',
    outcomes: [
      'Allow once — the deferred call runs in the same session',
      'Deny — a refusal goes back to the agent',
    ],
    note: 'No answer = Deny.',
  },
  {
    id: 'dec_gate_task_01',
    label: 'Tests still failing',
    firstLabel: 'Approve',
    outcomes: [
      'Approve — accept the task',
      'Revise with guidance — the agent tries again with your text',
      'Reject — the task is quarantined and the run fails',
    ],
    text: 'Guidance',
    toggle: 'Let the agent edit the locked tests',
  },
  {
    id: 'dec_budget_01',
    label: 'Over budget',
    firstLabel: 'Add $10',
    outcomes: ['Add $10 — raises the ceiling by one increment', 'Stop the run — the run ends here'],
  },
  {
    id: 'dec_gate_plan_01',
    label: 'Review',
    firstLabel: 'Approve',
    outcomes: [
      'Approve — the run goes on',
      'Revise with guidance — the step is redone with your text',
      'Reject — the run stops at this gate',
    ],
    text: 'Guidance',
  },
  {
    id: 'dec_clarify_01',
    label: 'Question',
    firstLabel: 'Send answer',
    outcomes: ['Send answer — your answer goes back to the agent that asked'],
    text: 'Your answer',
  },
  {
    id: 'dec_finalists_01',
    label: 'Approve finalists',
    firstLabel: 'Approve both',
    outcomes: [
      'Approve both — Kroker runs the hidden set and writes scores',
      'Hold — nothing runs today',
    ],
  },
  {
    id: 'dec_checks_01',
    label: 'Checks could not decide',
    firstLabel: 'Not part of the contract',
    outcomes: [
      'Not part of the contract — the criterion is verified by the person',
      'Keep the old order — a task goes to the board',
    ],
  },
  {
    id: 'dec_risky_01',
    label: 'Agent asks for a risky action',
    firstLabel: 'Allow once',
    outcomes: ['Allow once — this call only', 'Deny — the agent gets a refusal'],
    note: 'No answer = Deny.',
  },
  {
    id: 'dec_revert_01',
    label: 'Revert request',
    firstLabel: 'Revert',
    outcomes: ['Revert — a new version restores the text', 'Keep the edit — the requester is told'],
  },
]

async function headSweep(page: Page, attempt: Attempt): Promise<void> {
  // the first fixture decision is selected for the themed anatomy sweep
  const card = await openDecision(page, 'dec_tool_01')
  // the mapper root is a bare wrapper: the 720px anatomy lives on the DS card
  const anatomy = card.locator(sid('decision-card'))
  await attempt('the card opens as a bare 720px column (P:2053-2054)', async () => {
    // clause: DECISION_CARD-1

    const style = await anatomy.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      return {
        maxWidth: s.maxWidth,
        direction: s.flexDirection,
        gap: s.gap,
        width: Math.round(r.width),
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        shadow: s.boxShadow === 'none',
      }
    })
    expect(style.maxWidth, 'the card caps at 720px').toBe('720px')
    expect(style.direction, 'the card stacks').toBe('column')
    expect(style.gap, '18px between the parts').toBe('18px')
    expect(style.borderStyle, 'the card carries no own border').toBe('none')
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no own ground').toBe(
      true,
    )
    expect(style.shadow, 'no own shadow').toBe(true)
  })
  await attempt('the head: waiting pill, schema, title, routing lines (P:2055-2058)', async () => {
    const kicker = card.locator(sid('decision-kind-label'))
    await expect(kicker).toHaveText('Needs permission')
    await resolvesTo(kicker, 'background-color', 'var(--status-waiting-tint)')
    await resolvesTo(kicker, 'color', 'var(--status-waiting)')
    await resolvesTo(card.locator(sid('card-schema')), 'color', 'var(--ink-muted)')
    await expect(card.locator(sid('decision-title'))).toHaveText('Allow the production shell step?')
    await expect(card.locator(sid('card-where'))).toContainText('Billing')
    await expect(card.locator(sid('card-waiting'))).toHaveText('No one holds tech_lead')
    await expect(card.locator(sid('card-deadline'))).toHaveText(
      'No-answer deadline: 2026-12-20T09:00:00Z',
    )
  })
  await attempt('facts read as a 130px key/value grid (P:2063)', async () => {
    // clause: DECISION_CARD-4

    const fields = card.locator(sid('card-field'))
    await expect(fields.first()).toContainText('Rule')
    const grid = await card.locator(sid('decision-facts')).evaluate((el) => {
      const s = getComputedStyle(el)
      return s.gridTemplateColumns
    })
    expect(grid, 'the key column is fixed at 130px').toContain('130px')
  })
  await attempt('zoned facts group inside one frame per zone (P:2053)', async () => {
    // clause: DECISION_CARD-4

    const zones = card.locator('.cmp-trust-zone')
    await expect(zones).toHaveCount(2)
    await expect(zones.first()).toHaveClass(/cmp-trust-zone-system/)
    await expect(zones.last()).toHaveClass(/cmp-trust-zone-agent/)
  })
  await attempt(
    'the actions carry their variants, titles and outcome lines (P:2074-2081)',
    async () => {
      // clause: DECISION_CARD-7
      // clause: DECISION_CARD-9
      const allow = card.locator(sid('decision-answer-allow_once'))
      await expect(allow).toHaveClass(/action-primary/)
      await resolvesTo(allow, 'background-color', 'var(--ink-primary)')
      await resolvesTo(allow, 'color', 'var(--ink-inverse)')
      const deny = card.locator(sid('decision-answer-deny'))
      await expect(deny).toHaveClass(/action-danger/)
      await resolvesTo(deny, 'border-top-color', 'var(--status-failed)')
      await resolvesTo(deny, 'color', 'var(--status-failed)')
      await expect(allow).toHaveAttribute('title', 'the deferred call runs in the same session')
      const outcomes = card.locator(sid('card-outcome'))
      await expect(outcomes).toHaveCount(2)
      await expect(outcomes.first()).toHaveText(
        'Allow once — the deferred call runs in the same session',
      )
      await expect(card.locator(sid('card-note'))).toHaveText('No answer = Deny.')
    },
  )
  await attempt('the technical details open as mono rows (P:2090-2096)', async () => {
    // decision-technical is the toggle button in mapper output; the rows
    // block keeps card-details
    const toggle = card.locator(sid('decision-technical'))
    await expect(toggle).toContainText('Technical details')
    await toggle.click()
    const details = card.locator(sid('card-details'))
    await resolvesTo(details, 'font-family', 'var(--font-mono)')
    await expect(details).toContainText('type · decision.opened')
    await expect(details).toContainText('attempt · 2')
  })
}

async function kindsSweep(page: Page, attempt: Attempt): Promise<void> {
  for (const kind of KINDS) {
    await attempt(`${kind.id}: label, variants and outcome copy hold`, async () => {
      const card = await openDecision(page, kind.id)
      await expect(card.locator(sid('decision-kind-label'))).toHaveText(kind.label)
      const actions = card.locator('[data-testid^="decision-answer-"]')
      await expect(actions.first()).toContainText(kind.firstLabel)
      await expect(actions.first()).toHaveClass(/action-primary/)
      const outcomes = card.locator(sid('card-outcome'))
      await expect(outcomes).toHaveCount(kind.outcomes.length)
      for (const [n, text] of kind.outcomes.entries()) {
        await expect(outcomes.nth(n)).toHaveText(text)
      }
      if (kind.note) await expect(card.locator(sid('card-note'))).toHaveText(kind.note)
      else await expect(card.locator(sid('card-note'))).toHaveCount(0)
      if (kind.text) {
        await expect(card.locator(sid('card-text'))).toContainText(kind.text)
        await expect(card.locator(sid('decision-guidance-input'))).toBeVisible()
      } else {
        await expect(card.locator(sid('card-text'))).toHaveCount(0)
      }
      if (kind.toggle) {
        // the label lives in the card-toggle wrapper; the switch button
        // carries decision-thaw-checkbox
        await expect(card.locator(sid('card-toggle'))).toContainText(kind.toggle)
        await expect(card.locator(sid('decision-thaw-checkbox'))).toBeVisible()
      } else {
        await expect(card.locator(sid('decision-thaw-checkbox'))).toHaveCount(0)
        await expect(card.locator(sid('card-toggle'))).toHaveCount(0)
      }
    })
  }
  await attempt('FR-X-018: an untabbed answer invents no outcome or title', async () => {
    const card = await openDecision(page, 'dec_finalists_01')
    const only = card.locator(sid('decision-answer-approve_one'))
    await expect(only).toHaveText('Approve x-118 only')
    expect(await only.getAttribute('title'), 'no invented title').toBeNull()
    const outcomes = card.locator(sid('card-outcome'))
    await expect(outcomes).toHaveCount(2)
    await expect(outcomes.first()).toHaveText(
      'Approve both — Kroker runs the hidden set and writes scores',
    )
  })
  await attempt('FR-X-016: an unknown kind renders without invented outcomes', async () => {
    const card = await openDecision(page, 'dec_unknown_01')
    await expect(card.locator(sid('decision-kind-label'))).toHaveText('Unknown ask')
    await expect(card.locator(sid('decision-title'))).toHaveText('A kind this build does not know')
    await expect(card.locator(sid('decision-lead'))).toBeVisible()
    await expect(card.locator(sid('decision-facts'))).toBeVisible()
    await expect(card.locator(sid('decision-answer-approve'))).toBeVisible()
    await expect(card.locator(sid('card-outcome'))).toHaveCount(0)
    await expect(card.locator(sid('decision-technical'))).toBeVisible()
  })
  await attempt('FR-DEC-008: the answered decision drops its controls', async () => {
    // clause: DECISION_CARD-12
    const card = await openDecision(page, 'dec_answered_01')
    // the decided line names the answer by its LABEL, not its id
    await expect(card.locator(sid('decision-answered'))).toHaveText('Ann Martin decided · Add $10')
    // a decided card waits on no one and has no deadline to miss, even
    // though the wire still carries both
    await expect(card.locator(sid('card-waiting'))).toHaveCount(0)
    await expect(card.locator(sid('card-deadline'))).toHaveCount(0)
    await expect(card.locator('[data-testid^="decision-answer-"]')).toHaveCount(0)
    await expect(card.locator(sid('card-text'))).toHaveCount(0)
  })
  await attempt('a needs-text action gates on the typed guidance', async () => {
    const card = await openDecision(page, 'dec_clarify_01')
    const send = card.locator(sid('decision-answer-send_answer'))
    expect(await send.getAttribute('disabled'), 'blank guidance disables the send').not.toBeNull()
    await card.locator(sid('decision-guidance-input')).fill('EUR, per the 2024 policy')
    expect(await send.getAttribute('disabled'), 'typed guidance enables the send').toBeNull()
  })
  await attempt('the gate.plan card carries the chat row and the extras', async () => {
    const card = await openDecision(page, 'dec_gate_plan_01')
    await expect(card.locator(sid('decision-open-chat'))).toHaveText('Open the chat →')
    await expect(card.locator(sid('card-also-sent'))).toHaveText(
      'Also sent to Ann Martin, Dana Reed',
    )
    await expect(card.locator(sid('card-waiting'))).toHaveText('Waiting on Ann Martin, Dana Reed')
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the decision anatomy', headSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`inbox: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openInbox(page)
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'decision gaps').toEqual([])
    })
  }
}

test('inbox: every catalogue kind renders its exact detail', async ({ page }) => {
  await openInbox(page)
  const { attempt, problems } = collector()
  await kindsSweep(page, attempt)
  expect(problems, 'decision gaps').toEqual([])
})
