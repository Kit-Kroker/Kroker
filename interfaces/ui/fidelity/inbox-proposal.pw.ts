import { expect, test, type Locator, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { inbox } from './fixtures'

// T1603: the proposal detail in the Inbox (v14 §3 Proposals;
// FR-DEC-040..043). The prototype draws no separate proposal detail: it
// builds one on the DECISION card anatomy (the model P:4399-4412, the card
// P:2053-2107), so every geometry assert cites the card's lines. Opened
// per proposal row on the dashboard at /#/inbox with the inbox.ok state
// (four proposals: unmeasured, measured+helped, measured+flat, measuring).
// Colours are asserted in BOTH themes against the resolved token, never a
// literal. Failures collect per section instead of short-circuiting.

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

const DETAIL_PROPOSALS: Array<{ id: string; kicker: string; kickerLabel: string }> = [
  { id: 'prp_inbox_01', kicker: 'Not measured yet', kickerLabel: 'Not measured yet' },
  { id: 'prp_helped_01', kicker: 'Measured · helped', kickerLabel: 'Measured · helped' },
  {
    id: 'prp_flat_01',
    kicker: 'Measured · no observed effect',
    kickerLabel: 'Measured · no observed effect',
  },
  { id: 'prp_measuring_01', kicker: 'Measuring…', kickerLabel: 'Measuring…' },
]

async function openProposal(page: Page, id: string): Promise<Locator> {
  await openScreen(page, '/#/inbox', { app: 'dashboard', scenario: inbox.ok })
  await page.locator(sid(`inbox-proposal-row-${id}`)).click()
  const detail = page.locator(sid('inbox-proposal-detail'))
  await detail.waitFor({ state: 'visible' })
  return detail
}

const HEADS: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> =
  DETAIL_PROPOSALS.map(({ id, kicker }) => [
    `${id}: the head holds the Proposal pill, the state and the title (P:2055-2057)`,
    async (page: Page, attempt: Attempt) => {
      const card = await openProposal(page, id)
      await attempt(`${id}: the pill reads Proposal on the waiting tint (P:2055)`, async () => {
        const pill = card.locator(sid('card-kicker'))
        await expect(pill).toHaveText('Proposal')
        await resolvesTo(pill, 'background-color', 'var(--status-waiting-tint)')
        await resolvesTo(pill, 'color', 'var(--status-waiting)')
      })
      await attempt(`${id}: the schema carries the state (${kicker})`, async () => {
        await expect(card.locator(sid('card-schema'))).toHaveText(kicker)
      })
      await attempt(`${id}: the title reads 22px at 600 (P:2057)`, async () => {
        const title = card.locator(sid('card-title'))
        await expect(title).toBeVisible()
        const style = await title.evaluate((el) => {
          const s = getComputedStyle(el)
          return { size: parseFloat(s.fontSize), weight: Number(s.fontWeight) }
        })
        expect(style.size, 'the title is 22px').toBe(22)
        expect(style.weight, 'the title is 600').toBe(600)
      })
      await attempt(`${id}: the where line is small muted text (P:2058)`, async () => {
        const where = card.locator(sid('card-where'))
        await expect(where).toHaveText('Suggested by the retro after recent runs')
        await resolvesTo(where, 'color', 'var(--ink-muted)')
        await resolvesTo(where, 'font-size', 'var(--text-sm)')
      })
    },
  ])

const FIELDS: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  [
    'the unmeasured card: Now / Proposed / Why on a 130px key column (P:2063)',
    async (page: Page, attempt: Attempt) => {
      const card = await openProposal(page, 'prp_inbox_01')
      await attempt('the facts grid: 130px key column at 13.5px (P:2063)', async () => {
        // the facts CONTAINER carries the grid; its rows are display contents
        const container = card.locator(sid('card-fields'))
        const style = await container.evaluate((el) => {
          const s = getComputedStyle(el)
          return {
            display: s.display,
            columns: s.gridTemplateColumns,
            gap: s.gap,
            size: parseFloat(s.fontSize),
          }
        })
        expect(style.display, 'the facts lay out as a grid').toBe('grid')
        expect(style.columns.startsWith('130px'), 'the key column is 130px').toBe(true)
        expect(style.gap, 'the card grid gaps 10px 16px (P:2063)').toBe('10px 16px')
        expect(style.size, 'facts read 13.5px').toBe(13.5)
        const keyWidth = await card
          .locator(sid('card-field'))
          .first()
          .evaluate((el) => {
            const key = el.querySelector('span')
            return key ? parseFloat(getComputedStyle(key).width) : 0
          })
        expect(keyWidth, 'the key column is 130px').toBe(130)
      })
      await attempt('Now / Proposed / Why render first, in order (P:2063)', async () => {
        const fields = card.locator(sid('card-field'))
        await expect(fields).toHaveCount(3)
        await expect(fields.nth(0)).toContainText('Now')
        await expect(fields.nth(0)).toContainText('The reviewer approves every change itself.')
        await expect(fields.nth(1)).toContainText('Proposed')
        await expect(fields.nth(1)).toContainText(
          'Route the review to an independent checker before merge.',
        )
        await expect(fields.nth(2)).toContainText('Why')
        await expect(fields.nth(2)).toContainText(
          'Removes the self-approval bias the retro pass found.',
        )
      })
      await attempt(
        'the unmeasured card offers a filled Measure and an outlined Dismiss (P:2074)',
        async () => {
          const measure = card.locator(sid('proposal-measure-btn'))
          await expect(measure).toHaveText('Measure on benchmark')
          await expect(measure).toHaveClass(/action-primary/)
          await resolvesTo(measure, 'background-color', 'var(--ink-primary)')
          await resolvesTo(measure, 'color', 'var(--ink-inverse)')
          const dismiss = card.locator(sid('proposal-dismiss-btn'))
          await expect(dismiss).toHaveText('Dismiss')
          await expect(dismiss).toHaveClass(/action-default/)
          await resolvesTo(dismiss, 'border-top-color', 'var(--line-strong)')
          // no outcome lines and no title attributes on any button
          await expect(card.locator(sid('card-outcome'))).toHaveCount(0)
          for (const b of [measure, dismiss]) {
            expect(await b.getAttribute('title'), 'no invented title').toBeNull()
          }
        },
      )
    },
  ],
  [
    'the measured+helped card: metrics, verdict row, filled Apply (P:2063)',
    async (page: Page, attempt: Attempt) => {
      const card = await openProposal(page, 'prp_helped_01')
      await attempt('the metrics read their keys and values exactly (P:2063)', async () => {
        const fields = card.locator(sid('card-field'))
        await expect(fields).toHaveCount(6)
        await expect(fields.nth(3)).toHaveText('measured · pass_rate0.61  →  0.72')
        await expect(fields.nth(4)).toHaveText('measured · latency_ms210  →  180')
        // helped: no cost suffix on the verdict row
        await expect(fields.nth(5)).toHaveText('verdicthelped')
      })
      await attempt('Apply as new version is the filled primary (P:2074)', async () => {
        const apply = card.locator(sid('proposal-apply-btn'))
        await expect(apply).toHaveText('Apply as new version')
        await expect(apply).toHaveClass(/action-primary/)
        await resolvesTo(apply, 'background-color', 'var(--ink-primary)')
        await resolvesTo(apply, 'color', 'var(--ink-inverse)')
        const dismiss = card.locator(sid('proposal-dismiss-btn'))
        await expect(dismiss).toHaveText('Dismiss')
        await expect(dismiss).toHaveClass(/action-default/)
        await expect(card.locator(sid('card-outcome'))).toHaveCount(0)
      })
    },
  ],
  [
    'the measured+flat card: a null side reads an em dash; Apply is outlined (P:2063)',
    async (page: Page, attempt: Attempt) => {
      const card = await openProposal(page, 'prp_flat_01')
      await attempt('the null after side reads an em dash (P:2063)', async () => {
        const row = card.locator(sid('card-field')).filter({ hasText: 'error_rate' })
        await expect(row).toHaveCount(1)
        await expect(row).toHaveText('measured · error_rate0.05  →  —')
      })
      await attempt('the verdict row carries the cost suffix (P:2063)', async () => {
        const verdict = card.locator(sid('card-field')).filter({ hasText: 'verdict' })
        await expect(verdict).toHaveCount(1)
        await expect(verdict).toHaveText(
          'verdictno observed effect · applying adds cost without a measured gain',
        )
      })
      await attempt('Apply is outlined for a verdict that is not helped (P:2074)', async () => {
        const apply = card.locator(sid('proposal-apply-btn'))
        await expect(apply).toHaveText('Apply as new version')
        await expect(apply).toHaveClass(/action-default/)
        await resolvesTo(apply, 'border-top-color', 'var(--line-strong)')
        await resolvesTo(apply, 'color', 'var(--ink-primary)')
      })
    },
  ],
  [
    'the measuring card: no buttons at all (FR-DEC-043)',
    async (page: Page, attempt: Attempt) => {
      const card = await openProposal(page, 'prp_measuring_01')
      await attempt('measuring renders no buttons and no outcome lines (FR-DEC-043)', async () => {
        await expect(card.locator('[data-testid^="proposal-"]')).toHaveCount(0)
        await expect(card.locator(sid('card-action'))).toHaveCount(0)
        await expect(card.locator(sid('card-outcome'))).toHaveCount(0)
      })
    },
  ],
]

async function detailsFootSweep(page: Page, attempt: Attempt): Promise<void> {
  const card = await openProposal(page, 'prp_helped_01')
  await attempt('the details toggle reveals the mono rows and the foot (P:2089-2106)', async () => {
    const toggle = card.locator(sid('card-details-toggle'))
    await expect(toggle).toContainText('Technical details')
    await expect(card.locator(sid('card-details'))).toHaveCount(0)
    await toggle.click()
    const details = card.locator(sid('card-details'))
    await resolvesTo(details, 'font-family', 'var(--font-mono)')
    await expect(details).toContainText('target · chg_helped_01')
    await expect(details).toContainText('basis · run run_measure_01')
    await expect(details).toContainText('source · retro pass')
    const foot = card.locator(sid('card-foot'))
    await expect(foot).toContainText(
      'One change per measurement: the benchmark runs this change alone against the live version',
    )
    await expect(foot).toContainText(
      'Apply creates a new version that goes through prompt-gate like any PR',
    )
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ...HEADS,
  ...FIELDS,
  ['the technical details and the foot', detailsFootSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`proposal: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'proposal gaps').toEqual([])
    })
  }
}
