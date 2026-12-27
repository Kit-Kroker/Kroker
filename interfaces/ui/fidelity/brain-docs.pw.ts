import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { brainDocs } from './fixtures'

// T2003: the Brain Documents tab (V:brain-docs; v14 §6.2; FR-BRN-002..005,
// FR-BRN-012; FR-X-018; P:1625-1703). The frame, the three columns, the
// flagged body lines and the version diffs. The theme rides openScreen.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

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

async function openBrain(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/brain', {
    app: 'dashboard',
    scenario: brainDocs.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('brain-documents-tab')).waitFor({ state: 'visible' })
}

async function frameSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the heading reads 24px 600; the zone chip dashes its left edge (P:1625-1635)',
    async () => {
      const head = page.locator(`${sid('brain-view')} h1`)
      await expect(head).toHaveText('Brain')
      await expectType(head, { size: 24, weight: 600 })
      const chip = page.locator(sid('brain-zone-chip'))
      await expect(chip).toHaveText('Agent zone · agents may write')
      await expect(chip).toHaveCSS('border-left-style', 'dashed')
      const notice = page.locator(sid('brain-zone-notice'))
      await expect(notice).toContainText('No scores, statuses or verdicts live here')
    },
  )
  await attempt(
    'the tabs read aria-selected; the documents tab owns a 2px bottom line (P:1636-1643)',
    async () => {
      const documents = page.locator(sid('brain-tab-documents'))
      await expect(documents).toHaveAttribute('aria-selected', 'true')
      await expect(page.locator(sid('brain-tab-edits'))).toHaveAttribute('aria-selected', 'false')
      const bottom = await documents.evaluate((el) => getComputedStyle(el).borderBottomWidth)
      expect(bottom, 'the selected tab carries a 2px bottom border').toBe('2px')
      // the author filter rides the same row
      await expect(page.locator(sid('brain-author-everyone'))).toHaveAttribute(
        'aria-pressed',
        'true',
      )
      const quarantine = page.locator(sid('brain-quarantine-badge'))
      await expect(quarantine).toHaveText('1')
      await expectToken(quarantine, 'background-color', '--status-waiting')
    },
  )
}

async function columnsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the spaces column is exactly 270px with a right line (P:1641-1650)', async () => {
    const spaces = page.locator('[data-testid="brain-spaces"]').first()
    const frame = await box(spaces)
    expect(frame.width, 'the spaces column is exactly 270px').toBe(270)
    await expectToken(spaces, 'border-right-color', '--line')
    const selected = page.locator('[data-testid="brain-space-spc_specs"]')
    await expect(selected).toHaveAttribute('aria-pressed', 'true')
    await expect(selected).toContainText('Specs')
    await expect(selected.locator('[data-testid="space-docs"]')).toHaveText('2 docs')
    await expect(selected.locator('[data-testid="space-storage"]')).toContainText('cap 200 MB')
    await expect(page.locator('[data-testid="brain-space-spc_lab_rules"]')).toContainText('🔒')
  })
  await attempt(
    'the space panel is exactly 280px with its rule and the role rows (P:1651-1660)',
    async () => {
      const panel = page.locator(sid('brain-space-panel'))
      const frame = await box(panel)
      expect(frame.width, 'the space panel is exactly 280px').toBe(280)
      await expectToken(panel, 'border-right-color', '--line')
      await expect(panel).toContainText('Specs')
      await expect(panel).toContainText('Edits apply at once; any edit can be reverted on its own.')
      const roles = panel.locator('[data-testid^="space-role-"]')
      await expect(roles).toHaveCount(5)
      await expect(roles.first()).toContainText('researcher')
      // the document buttons read the file name and the full path
      const plan = page.locator('[data-testid="brain-doc-doc_plan"]')
      await expect(plan).toContainText('plan.md')
      await expect(plan).toContainText('specs/export/plan.md')
    },
  )
  await attempt(
    'the document pane reads the title, the path · v and the flagged lines (P:1661-1703)',
    async () => {
      await expect(page.locator(sid('brain-doc-title'))).toHaveText('plan.md')
      await expect(page.locator(sid('brain-doc-path'))).toHaveText('specs/export/plan.md · v2')
      const lines = page.locator('[data-testid="doc-line"]')
      await expect(lines).toHaveCount(3)
      const flagged = lines.filter({ hasText: 'Write the CSV writer first.' }).first()
      await expect(flagged).toHaveAttribute('data-flagged', 'true')
      await expectToken(flagged, 'color', '--status-waiting')
      await expect(lines.first()).toHaveAttribute('data-flagged', 'false')
    },
  )
}

async function historySweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the version history renders diffs on tinted grounds at radius 10 (P:1655-1703)',
    async () => {
      const history = page.locator(sid('brain-history'))
      await expect(history).toBeVisible()
      await expect(history).toContainText('Version history')
      const added = page.locator('[data-testid="diff-add"]')
      await expect(added.last()).toHaveText('+ # Export plan')
      await expectToken(added.first(), 'background-color', '--status-done-tint')
      const removed = page.locator('[data-testid="diff-remove"]')
      await expectToken(removed, 'background-color', '--status-failed-tint')
      const card = page.locator('[data-testid^="brain-version-"]').first()
      await expectToken(card, 'border-top-left-radius', '--radius-10')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the documents tab holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator(sid('brain-doc-title'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the frame', frameSweep],
  ['the three columns', columnsSweep],
  ['the version history', historySweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`brain-docs: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openBrain(page, theme, 1280, 800)
      else await openBrain(page, theme)
      await sweep(page, attempt)
      expect(problems, 'brain-docs gaps').toEqual([])
    })
  }
}
