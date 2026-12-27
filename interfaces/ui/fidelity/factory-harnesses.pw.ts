import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { factoryHarnesses } from './fixtures'

// T2104: the harnesses tab (V:factory-harnesses; v14 §9; FR-HRN-001..003;
// P:1322-1342). The component's own padding, the seven-track table, the
// check cells, the refused status, the rules box and the install button,
// measured on the served fixtures. The theme rides openScreen.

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

async function openHarnesses(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/factory?tab=harnesses', {
    app: 'dashboard',
    scenario: factoryHarnesses.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('factory-harnesses-tab')).waitFor({ state: 'visible' })
  await page.locator(sid('harness-row-hrn_claude')).waitFor({ state: 'visible' })
}

async function tableSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the component pads itself 20px 36px 48px (P:1323)', async () => {
    const tab = page.locator(sid('factory-harnesses-tab'))
    await expect(tab).toBeVisible()
    await expect(tab).toHaveCSS('padding', '20px 36px 48px')
  })
  await attempt(
    'the table rounds 10px over the --line border; the header row sits on --ground-shell',
    async () => {
      const table = page.locator(sid('harnesses-table'))
      await expect(table).toBeVisible()
      await expectToken(table, 'border-top-color', '--line')
      await expectToken(table, 'border-top-left-radius', '--radius-10')
      const head = page.locator('[data-testid="harnesses-table"] thead tr').first()
      await expectToken(head, 'background-color', '--ground-shell')
      await expectToken(head, 'color', '--ink-muted')
      const headSize = await head.evaluate((el) => getComputedStyle(el).fontSize)
      expect(headSize, 'the header reads the small size').toBe('11px')
    },
  )
  await attempt(
    'a row runs seven tracks: four 110px checks, 170px status, 90px used-by, over a --line top border',
    async () => {
      const row = page.locator(sid('harness-row-hrn_claude'))
      await expect(row).toBeVisible()
      const style = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, border: s.borderTopColor }
      })
      await expectToken(row, 'border-top-color', '--line')
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'name, four checks, status, used-by').toHaveLength(7)
      expect(tracks[1], 'limits is 110px').toBe(110)
      expect(tracks[2], 'asks is 110px').toBe(110)
      expect(tracks[3], 'visible is 110px').toBe(110)
      expect(tracks[4], 'cost is 110px').toBe(110)
      expect(tracks[5], 'status is 170px').toBe(170)
      expect(tracks[6], 'used-by is 90px').toBe(90)
    },
  )
  await attempt('the check marks read done-red and failed; the refused status fails', async () => {
    const yes = page.locator(`${sid('harness-row-hrn_claude')} [data-testid="harness-cell-limits"]`)
    await expect(yes).toHaveText('✓')
    await expectToken(yes, 'color', '--status-done')
    const no = page.locator(
      `${sid('harness-row-hrn_opencode')} [data-testid="harness-cell-limits"]`,
    )
    await expect(no).toHaveText('✕')
    await expectToken(no, 'color', '--status-failed')
    const refused = page.locator(`${sid('harness-row-hrn_cursor')} [data-testid="harness-status"]`)
    await expect(refused).toBeVisible()
    await expectToken(refused, 'color', '--status-failed')
  })
}

async function rulesSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the rules box sits on --ground-shell with the --line border and 10px radius',
    async () => {
      const rules = page.locator(sid('harnesses-rules'))
      await expect(rules).toBeVisible()
      await expectToken(rules, 'background-color', '--ground-shell')
      await expectToken(rules, 'border-top-color', '--line')
      await expectToken(rules, 'border-top-left-radius', '--radius-10')
    },
  )
  await attempt('Add harness reads ink on the inverse with an 8px radius', async () => {
    const button = page.locator(sid('add-harness'))
    await expect(button).toBeVisible()
    await expectToken(button, 'background-color', '--ink-primary')
    await expectToken(button, 'color', '--ink-inverse')
    await expect(button).toHaveCSS('border-top-left-radius', '8px')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the tab holds at 1280 without sideways scroll', async () => {
    await expect(page.locator(sid('harness-row-hrn_claude'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the harness table', tableSweep],
  ['the rules box and button', rulesSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`factory-harnesses: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openHarnesses(page, theme, 1280, 800)
      else await openHarnesses(page, theme)
      await sweep(page, attempt)
      expect(problems, 'factory-harnesses gaps').toEqual([])
    })
  }
}
