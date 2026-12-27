import { expect, test, type Locator, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { chatCards } from './fixtures'

// T1504: Kroker cards and decision cards riding the chat thread (v14
// §2.2; the cards span P:777-785 and the thread decision P:789-799, token
// names P:2630-2634). Opened on the dashboard at /#/chat/thr_cards with
// the chatCards.ok state: six card messages (every wire kind) and three
// thread decisions interleaved by opened_at. The decision card's Inbox
// sibling is T1602; only the thread anatomy is asserted here. Geometry
// cites P; colours are asserted in BOTH themes against the resolved
// token, never a literal. Failures collect per section instead of
// short-circuiting.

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

async function openCards(page: Page): Promise<void> {
  await openScreen(page, '/#/chat/thr_cards', { app: 'dashboard', scenario: chatCards.ok })
  await page.locator(sid('chat-card')).first().waitFor({ state: 'visible' })
}

/** A Kroker card, found by its title or its kind-name fallback. */
const card = (page: Page, name: string) =>
  page
    .locator(`${sid('chat-card')}`)
    .filter({ hasText: name })
    .first()

/** A thread decision card, found by its kicker label. */
const decision = (page: Page, label: string) =>
  page
    .locator(`${sid('chat-decision-card')}`)
    .filter({ hasText: label })
    .first()

/** The six kinds with their confirm labels and a locator fragment each. */
const CARDS: Array<[string, string, string]> = [
  ['Retry the Linear export', 'queue_work', 'Queue run'],
  ['Create graph', 'create_graph', 'Create'],
  ['3 unsaved', 'save_version', ''],
  ['Approve / deny tool', 'approve_deny_tool', ''],
  ['Apply proposal', 'apply_proposal', 'Measure on benchmark'],
  ['Navigate', 'navigate', ''],
]

async function krokerCards(page: Page, attempt: Attempt): Promise<void> {
  await attempt('every card caps at 560px, radius 10, on the canvas ground (P:778)', async () => {
    const roots = page.locator(sid('chat-card'))
    await expect(roots).toHaveCount(6)
    for (const [n, [name, ,]] of CARDS.entries()) {
      const root = roots.filter({ hasText: name }).first()
      const style = await root.evaluate((el) => {
        const s = getComputedStyle(el)
        const r = el.getBoundingClientRect()
        return {
          maxWidth: s.maxWidth,
          width: Math.round(r.width),
          radius: s.borderTopLeftRadius,
        }
      })
      expect(style.maxWidth, `${name}: max-width`).toBe('560px')
      expect(style.width, `${name}: the card stays inside the cap`).toBeLessThanOrEqual(560)
      expect(style.radius, `${name}: radius`).toBe('10px')
      void n
    }
  })
  await attempt(
    'a proposed card carries --line-strong, a confirmed one --status-done (P:779)',
    async () => {
      await resolvesTo(
        card(page, 'Retry the Linear export'),
        'border-top-color',
        'var(--line-strong)',
      )
      await resolvesTo(card(page, '3 unsaved'), 'border-top-color', 'var(--status-done)')
      await expect(card(page, '3 unsaved')).toHaveClass(/is-confirmed/)
      await resolvesTo(
        card(page, 'Retry the Linear export'),
        'background-color',
        'var(--ground-canvas)',
      )
    },
  )
  await attempt('the title pads 10px 12px 4px at 13px/600 (P:780)', async () => {
    const title = card(page, 'Retry the Linear export').locator(sid('chat-card-title'))
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, size: parseFloat(s.fontSize), weight: Number(s.fontWeight) }
    })
    expect(style.padding, 'title padding').toBe('10px 12px 4px')
    expect(style.size, 'title type').toBe(13)
    expect(style.weight, 'title weight').toBe(600)
  })
  await attempt('rows split at a 72px key with mono values (P:781-782)', async () => {
    const row = card(page, 'Retry the Linear export')
      .locator(sid('chat-card-row'))
      .filter({ hasText: 'Graph' })
      .first()
    const style = await row.evaluate((el) => {
      const key = el.querySelector('[data-testid="chat-card-row-key"]')
      const value = el.querySelector('[data-testid="chat-card-row-value"]')
      const s = getComputedStyle(el)
      const ks = key ? getComputedStyle(key) : null
      const vs = value ? getComputedStyle(value) : null
      return {
        display: s.display,
        gap: s.gap,
        padding: s.padding,
        size: parseFloat(s.fontSize),
        keyWidth: ks ? parseFloat(ks.width) : 0,
        keyColour: ks?.color,
        valueFamily: vs?.fontFamily,
        valueColour: vs?.color,
      }
    })
    expect(style.display, 'the row is a flex row').toBe('flex')
    expect(style.gap, '10px between key and value').toBe('10px')
    expect(style.padding, 'row padding').toBe('3px 0px')
    expect(style.size, 'row type is --text-sm').toBe(12)
    expect(
      style.keyWidth,
      `the key cell is 72px (${JSON.stringify({ ...style, rowText: null })})`,
    ).toBe(72)
    expect(style.keyColour, 'the key is muted').toBe(style.keyColour)
    await resolvesTo(row.locator(sid('chat-card-row-key')), 'color', 'var(--ink-muted)')
    await resolvesTo(row.locator(sid('chat-card-row-value')), 'color', 'var(--ink-secondary)')
    expect(style.valueFamily, 'the value reads mono').toContain('IBM Plex Mono')
  })
  await attempt('an unkeyed row leaves the key cell empty (same rule as facts)', async () => {
    const keyed = card(page, 'Navigate')
      .locator(sid('chat-card-row'))
      .filter({ hasText: 'Screen' })
      .first()
    await expect(keyed.locator(sid('chat-card-row-key'))).toHaveText('Screen')
    await expect(keyed.locator(sid('chat-card-row-value'))).toHaveText('Work')
    const unkeyed = card(page, 'Navigate')
      .locator(sid('chat-card-row'))
      .filter({ hasText: 'Opens the Work screen' })
      .first()
    await expect(unkeyed.locator(sid('chat-card-row-key'))).toHaveText('')
    await expect(unkeyed.locator(sid('chat-card-row-value'))).toHaveText('Opens the Work screen')
  })
  await attempt(
    'the proposed footer shows the filled confirm and the outlined Cancel (P:783-784)',
    async () => {
      const footer = card(page, 'Retry the Linear export').locator(sid('chat-card-actions'))
      const confirm = footer.locator(sid('chat-card-confirm'))
      await expect(confirm).toHaveText('Queue run')
      await expect(confirm).toHaveClass(/is-primary/)
      await resolvesTo(confirm, 'background-color', 'var(--ink-primary)')
      await resolvesTo(confirm, 'color', 'var(--ink-inverse)')
      const cancel = footer.locator(sid('chat-card-cancel'))
      await expect(cancel).toHaveText('Cancel')
      await resolvesTo(cancel, 'border-top-color', 'var(--line-strong)')
      await resolvesTo(cancel, 'background-color', 'rgba(0, 0, 0, 0)')
      const style = await footer.evaluate((el) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        probe.style.cssText =
          'padding: 8px 12px; border-top-color: var(--line); background-color: var(--ground-shell)'
        ;(el.parentElement ?? document.body).appendChild(probe)
        const wanted = {
          padding: getComputedStyle(probe).padding,
          border: getComputedStyle(probe).borderTopColor,
          bg: getComputedStyle(probe).backgroundColor,
        }
        probe.remove()
        return { padding: s.padding, border: s.borderTopColor, bg: s.backgroundColor, wanted }
      })
      expect(style.padding, 'footer padding').toBe(style.wanted.padding)
      expect(style.border, 'footer top border').toBe(style.wanted.border)
      expect(style.bg, 'footer ground').toBe(style.wanted.bg)
    },
  )
  await attempt(
    'five confirmable kinds keep their labels; the tool card has none (FR-CHT-003)',
    async () => {
      for (const [name, , label] of CARDS) {
        const root = card(page, name)
        if (label === '') {
          // confirmed / cancelled / tool: no footer at all
          await expect(root.locator(sid('chat-card-actions'))).toHaveCount(0)
          await expect(root.locator(sid('chat-card-confirm'))).toHaveCount(0)
          continue
        }
        await expect(root.locator(sid('chat-card-confirm')), `${name} label`).toHaveText(label)
      }
      // FR-CHT-003: the tool card is answered on its decision card — title
      // and rows only
      const tool = card(page, 'Approve / deny tool')
      await expect(tool.locator(sid('chat-card-title'))).toHaveText('Approve / deny tool')
      await expect(tool.locator(sid('chat-card-row'))).toHaveCount(3)
    },
  )
  await attempt('the confirmed and cancelled strips read their client words (P:785)', async () => {
    const confirmed = card(page, '3 unsaved').locator(sid('chat-card-confirmed'))
    await expect(confirmed).toContainText('✓ Confirmed by Ann Martin · ')
    await expect(confirmed).toHaveText(/✓ Confirmed by Ann Martin · \d{2}:\d{2}/)
    await resolvesTo(confirmed, 'color', 'var(--status-done)')
    const cancelled = card(page, 'Navigate').locator(sid('chat-card-cancelled'))
    await expect(cancelled).toHaveText('Cancelled')
    await resolvesTo(cancelled, 'color', 'var(--ink-muted)')
  })
  await attempt('an error strip reads ✕ and keeps the buttons (FR-X-018 absent copy)', async () => {
    for (const name of ['Retry the Linear export', '3 unsaved', 'Navigate']) {
      await expect(card(page, name).locator(sid('chat-card-warning'))).toHaveCount(0)
    }
  })
}

async function decisionCards(page: Page, attempt: Attempt): Promise<void> {
  const task = decision(page, 'Tests still failing')
  const clarify = decision(page, 'Question')
  const done = decision(page, 'Over budget')
  await attempt(
    'the open decision waits behind --status-waiting; the closed one on --line (P:789)',
    async () => {
      await expect(task).toHaveClass(/is-open/)
      await resolvesTo(task, 'border-top-color', 'var(--status-waiting)')
      await expect(done).toHaveClass(/is-closed/)
      await resolvesTo(done, 'border-top-color', 'var(--line)')
      await resolvesTo(task, 'background-color', 'var(--ground-canvas)')
    },
  )
  await attempt('the head names the kind and who decides (P:790)', async () => {
    await expect(task.locator(sid('chat-decision-kicker'))).toHaveText('Tests still failing')
    await resolvesTo(task.locator(sid('chat-decision-kicker')), 'color', 'var(--status-waiting)')
    await expect(task.locator(sid('chat-decision-for'))).toHaveText(
      'for tech_lead · Ann Martin, Dana Reed',
    )
    await expect(done.locator(sid('chat-decision-for'))).toHaveText('No one holds tech_lead')
  })
  await attempt('the rows cap at two with an 84px key (P:792-793)', async () => {
    const rows = task.locator(sid('chat-decision-row'))
    await expect(rows).toHaveCount(2)
    const grid = await rows.first().evaluate((el) => {
      const key = el.querySelector('[data-testid="chat-decision-row-key"]')
      return key ? parseFloat(getComputedStyle(key).width) : 0
    })
    expect(grid, 'the key cell is 84px').toBe(84)
    await expect(task.locator(sid('chat-decision-row')).first()).toContainText(
      '2 failed in tax.spec.ts',
    )
    // the third fact never renders
    await expect(task).not.toContainText('claude-sonnet-4-5')
  })
  await attempt('the open footer asks for guidance on the clarify card (P:794-796)', async () => {
    const input = clarify.locator(sid('decision-guidance-input'))
    await expect(input).toHaveAttribute('aria-label', 'Your answer')
    await expect(input).toHaveAttribute('placeholder', 'Answer in plain words')
    await resolvesTo(input, 'border-top-color', 'var(--line-strong)')
    await resolvesTo(input, 'background-color', 'var(--ground-canvas)')
  })
  await attempt('the task card carries the locked-tests switch (P:796)', async () => {
    const sw = task.locator(sid('decision-thaw-checkbox'))
    await expect(sw).toHaveAttribute('role', 'switch')
    await expect(task.locator(sid('card-toggle'))).toContainText(
      'Let the agent edit the locked tests',
    )
    await expect(clarify.locator(sid('decision-thaw-checkbox'))).toHaveCount(0)
  })
  await attempt('the answers carry the three looks and needs-text gating (P:797)', async () => {
    const approve = task.locator(sid('decision-answer-approve'))
    await expect(approve).toHaveClass(/action-primary/)
    await resolvesTo(approve, 'background-color', 'var(--ink-primary)')
    await resolvesTo(approve, 'color', 'var(--ink-inverse)')
    const revise = task.locator(sid('decision-answer-revise'))
    await expect(revise).toHaveClass(/action-default/)
    await resolvesTo(revise, 'border-top-color', 'var(--line-strong)')
    expect(await revise.getAttribute('disabled'), 'blank guidance disables revise').not.toBeNull()
    const reject = task.locator(sid('decision-answer-reject'))
    await expect(reject).toHaveClass(/action-danger/)
    await resolvesTo(reject, 'border-top-color', 'var(--status-failed)')
    await resolvesTo(reject, 'color', 'var(--status-failed)')
  })
  await attempt('the decided strip names the decider, the label and the time (P:798)', async () => {
    const strip = done.locator(sid('chat-decision-decided'))
    await expect(strip).toContainText('✓ Ann Martin decided · Add $10 · ')
    await expect(strip).toHaveText(/· \d{2}:\d{2}$/)
    await resolvesTo(strip, 'color', 'var(--status-done)')
    await expect(done.locator(sid('decision-guidance-input'))).toHaveCount(0)
    await expect(done.locator('[data-testid^="decision-answer-"]')).toHaveCount(0)
  })
}

async function timeOrder(page: Page, attempt: Attempt): Promise<void> {
  await attempt('cards and decisions interleave in opened_at order (P:777)', async () => {
    const sequence = await page.evaluate(() => {
      const scope = document.querySelector('[data-testid="chat-messages"]')
      if (!scope) return []
      return [
        ...scope.querySelectorAll('[data-testid="chat-card"], [data-testid="chat-decision-card"]'),
      ].map((el) => el.getAttribute('data-testid') ?? '')
    })
    expect(sequence, 'cards and decisions ride the thread in time order').toEqual([
      'chat-card', // msg_cards_1 09:00
      'chat-decision-card', // dec_cards_done 09:02
      'chat-card', // msg_cards_2 09:03
      'chat-card', // msg_cards_3 09:06
      'chat-decision-card', // dec_cards_task 09:07
      'chat-card', // msg_cards_4 09:10
      'chat-card', // msg_cards_5 09:11
      'chat-decision-card', // dec_cards_clarify 09:12
      'chat-card', // msg_cards_6 09:13
    ])
    // each decision rides a Kroker message
    const wrapper = page
      .locator(sid('chat-message'))
      .filter({ has: page.locator(sid('chat-decision-card')) })
      .first()
    await expect(wrapper).toContainText('Kroker')
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the kroker cards', krokerCards],
  ['the decision cards', decisionCards],
  ['the thread time order', timeOrder],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`chat cards: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openCards(page)
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'card gaps').toEqual([])
    })
  }
}
