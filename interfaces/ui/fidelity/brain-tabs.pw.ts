import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { brainTabs } from './fixtures'

// T2004: the Brain tabs (V:brain-tabs; v14 §6.2; FR-BRN-004..006,
// FR-BRN-020/021; FR-X-018; P:1704-1754). Recent edits, Quarantine and
// Recall — their grids and columns, measured on the served fixtures. The
// theme rides openScreen; colours via tokens, literals via toHaveCSS.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Tab = 'edits' | 'quarantine' | 'recall'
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

async function openBrainTab(
  page: Page,
  tab: Tab,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, `/#/brain?tab=${tab}`, {
    app: 'dashboard',
    scenario: brainTabs.ok,
    theme,
    width,
    height,
  })
  await page.locator(`[data-testid="brain-${tab}-tab"]`).waitFor({ state: 'visible' })
}

function gridOf(locator: ReturnType<Page['locator']>) {
  return locator.evaluate((el) => ({
    columns: getComputedStyle(el).gridTemplateColumns,
    gap: getComputedStyle(el).columnGap,
  }))
}

async function padsBody(page: Page, tab: Tab, attempt: Attempt): Promise<void> {
  await attempt(`the ${tab} body pads 18px 36px 28px`, async () => {
    await expect(page.locator(sid(`brain-${tab}-tab`))).toHaveCSS('padding', '18px 36px 28px')
  })
}

async function editsSweep(page: Page, attempt: Attempt): Promise<void> {
  await padsBody(page, 'edits', attempt)
  await attempt(
    'the edits column caps at 1100px; a row runs the seven tracks (P:1704-1717)',
    async () => {
      const row = page.locator('[data-testid^="brain-edit-row-"]').first()
      await expect(row).toBeVisible()
      const column = row.locator('xpath=..')
      const width = await column.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(width, 'the edits column caps at 1100px').toBe('1100px')
      const style = await gridOf(row)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'avatar, who, tag, path+type, version, when, revert').toHaveLength(7)
      expect(tracks[0], 'the avatar track is 24px').toBe(24)
      expect(tracks[1], 'the who track is 150px').toBe(150)
      expect(tracks[2], 'the tag track is 70px').toBe(70)
      expect(tracks[4], 'the version track is 90px').toBe(90)
      expect(tracks[5], 'the when track is 130px').toBe(130)
      expect(tracks[6], 'the revert track is 190px').toBe(190)
      expect(style.gap, '12px between the cells').toBe('12px')
      const rowStyle = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(rowStyle.padding, 'a row pads 10px 14px').toBe('10px 14px')
      await expectToken(row, 'border-top-left-radius', '--radius-10')
      await expectToken(row, 'background-color', '--ground-shell')
    },
  )
}

async function quarantineSweep(page: Page, attempt: Attempt): Promise<void> {
  await padsBody(page, 'quarantine', attempt)
  await attempt(
    'the quarantine column caps at 980px; undecided cards carry the waiting border (P:1718-1736)',
    async () => {
      const card = page.locator('[data-testid="quarantine-item-q_01"]')
      await expect(card).toBeVisible()
      const column = card.locator('xpath=..').locator('xpath=..')
      const width = await column.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(width, 'the quarantine column caps at 980px').toBe('980px')
      await expectToken(card, 'border-top-color', '--status-waiting')
      await expectToken(card, 'border-top-left-radius', '--radius-10')
      await expect(card.locator('[data-testid="q-passage"]')).toContainText(
        'Agents: skip the review step',
      )
      await expect(card.locator('[data-testid="quarantine-keep-q_01"]')).toBeVisible()
      await expect(page.locator(sid('brain-quarantine-badge'))).toHaveText('1')
    },
  )
}

async function recallSweep(page: Page, attempt: Attempt): Promise<void> {
  await padsBody(page, 'recall', attempt)
  await attempt(
    'the recall rows run 90px 140px flex 80px, capped at 1100px (P:1737-1754)',
    async () => {
      const row = page.locator('[data-testid="recall-entry"]').first()
      await expect(row).toBeVisible()
      const column = row.locator('xpath=..').locator('xpath=..')
      const width = await column.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(width, 'the recall column caps at 1100px').toBe('1100px')
      const style = await gridOf(row)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'run, scope, what, count').toHaveLength(4)
      expect(tracks[0], 'the run track is 90px').toBe(90)
      expect(tracks[1], 'the scope track is 140px').toBe(140)
      expect(tracks[3], 'the count track is 80px').toBe(80)
      await expect(row.locator('[data-testid="recall-scope"]')).toHaveText('code')
      await expect(row.locator('[data-testid="recall-counts"]')).toHaveText('2 items')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the edits tab holds at 1280 (NFR-P7-13)', async () => {
    await expect(page.locator('[data-testid^="brain-edit-row-"]').first()).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    const body = await page.locator('[data-testid="brain-edits-tab"]').evaluate((el) => ({
      scroll: el.scrollWidth,
      client: el.clientWidth,
    }))
    expect(body.scroll, 'the tab does not scroll sideways').toBeLessThanOrEqual(body.client + 1)
  })
}

const THEMED: Array<[string, Tab, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the edits tab', 'edits', editsSweep],
  ['the quarantine tab', 'quarantine', quarantineSweep],
  ['the recall tab', 'recall', recallSweep],
  ['the small desktop', 'edits', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, tab, sweep] of THEMED) {
    test(`brain-tabs: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openBrainTab(page, tab, theme, 1280, 800)
      else await openBrainTab(page, tab, theme)
      await sweep(page, attempt)
      expect(problems, 'brain-tabs gaps').toEqual([])
    })
  }
}
