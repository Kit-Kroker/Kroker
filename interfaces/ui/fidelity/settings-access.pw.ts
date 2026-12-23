import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, openScreen } from './harness'
import { settingsAccess } from './fixtures'

// T1907: the agent access and quotas pages (V:settings-access; v14 §13.1;
// FR-CON-005, FR-BRN-014, FR-GW-020/021; FR-X-018; P:919-965). The tool
// matrix, the Brain spaces matrix under it, and the quotas table. The theme
// rides openScreen. Colours via tokens only.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Section = 'tool-access' | 'quotas'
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

async function openAccess(
  page: Page,
  section: Section,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, `/#/settings/${section}`, {
    app: 'dashboard',
    scenario: settingsAccess.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('settings-view')).waitFor({ state: 'visible' })
}

/** The grid a locator's element lays its children out in, read back in px. */
function gridOf(locator: ReturnType<Page['locator']>) {
  return locator.evaluate((el) => ({
    columns: getComputedStyle(el).gridTemplateColumns,
    gap: getComputedStyle(el).columnGap,
  }))
}

async function accessSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the tool matrix caps at 1000px on a 150px lead with equal tracks (P:921-925)',
    async () => {
      const row = page.locator('[data-testid^="access-row-"]').first()
      const grid = row.locator('xpath=..')
      const width = await grid.evaluate((el) => getComputedStyle(el).maxWidth)
      expect(width, 'the matrix caps at 1000px').toBe('1000px')
      const style = await gridOf(row)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks[0], 'the lead track is 150px').toBe(150)
      for (const track of tracks.slice(1)) {
        expect(track, 'the tool tracks are equal').toBeCloseTo(tracks[1], 0)
      }
      expect(style.gap, '6px between the cells').toBe('6px')
      const cell = page.locator('[data-testid="access-builder-github"]')
      const cellBox = await box(cell)
      expect(cellBox.height, 'a cell stands 32px tall').toBe(32)
      await expectToken(cell, 'border-top-left-radius', '--radius-7')
      await expectToken(cell, 'font-size', '--text-sm')
      // the write cell reads the waiting pair; a none cell reads muted on the line
      const write = page.locator('[data-testid="access-builder-github"]')
      await expectToken(write, 'color', '--status-waiting')
      await expectToken(write, 'background-color', '--status-waiting-tint')
      const none = page.locator('[data-testid="access-builder-stripe"]')
      await expectToken(none, 'color', '--ink-muted')
      await expectToken(none, 'border-top-color', '--line')
    },
  )
  await attempt('the head reads muted at text-sm (P:922)', async () => {
    const head = page.locator(sid('access-head'))
    await expectToken(head, 'font-size', '--text-sm')
    await expectToken(head, 'color', '--ink-muted')
  })
  await attempt('the brain matrix sits 26px under the tool note (P:937-951)', async () => {
    const brain = page.locator(sid('settings-brain-spaces'))
    const marginTop = await brain.evaluate((el) => parseFloat(getComputedStyle(el).marginTop))
    expect(marginTop, 'the brain block sits 26px below the tool note').toBe(26)
    const row = page.locator('[data-testid^="brain-row-"]').first()
    const style = await gridOf(row)
    const tracks = style.columns.split(' ').map(parseFloat)
    expect(tracks[0], 'the brain lead is 150px').toBe(150)
    for (const track of tracks.slice(1)) {
      expect(track, 'the space tracks are equal').toBeCloseTo(tracks[1], 0)
    }
    const locked = page.locator('[data-testid="space-spc_lab_rules-builder"]')
    await expect(locked).toHaveText('read 🔒')
    expect((await box(locked)).height, 'a brain cell stands 32px tall').toBe(32)
  })
}

async function quotasSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the quota rows run 180px 1fr 140px 160px on the shell ground (P:953-961)',
    async () => {
      const row = page.locator('[data-testid^="quota-row-"]').first()
      const style = await gridOf(row)
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'four tracks').toHaveLength(4)
      expect(tracks[0], 'the scope track is 180px').toBe(180)
      expect(tracks[2], 'the value track is 140px').toBe(140)
      expect(tracks[3], 'the used track is 160px').toBe(160)
      const rowStyle = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(rowStyle.padding, 'a row pads 10px 14px').toBe('10px 14px')
      await expectToken(row, 'border-top-left-radius', '--radius-10')
      await expectToken(row, 'border-top-color', '--line')
      await expectToken(row, 'background-color', '--ground-shell')
      const used = page.locator('[data-testid="quota-used-agent_session.tokens_per_day"]')
      await expect(used).toContainText('of')
      await expectToken(used, 'font-family', '--font-mono')
      await expectToken(used, 'color', '--ink-muted')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('at 1280 nothing scrolls sideways and no cell text clips (NFR-P7-13)', async () => {
    await expect(page.locator('[data-testid^="access-row-"]').first()).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    const cells = page.locator(
      '[data-testid^="access-"][data-level], [data-testid^="space-"], [data-testid^="quota-value-"]',
    )
    const count = await cells.count()
    for (let i = 0; i < count; i++) {
      const clip = await cells
        .nth(i)
        .evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }))
      expect(clip.scroll, `cell ${i} keeps its text inside`).toBeLessThanOrEqual(clip.client)
    }
  })
}

const THEMED: Array<[string, Section, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the tool matrix', 'tool-access', accessSweep],
  ['the quotas table', 'quotas', quotasSweep],
  ['the small desktop', 'tool-access', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, section, sweep] of THEMED) {
    test(`settings-access: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openAccess(page, section, theme, 1280, 800)
      else await openAccess(page, section, theme)
      await sweep(page, attempt)
      expect(problems, 'settings-access gaps').toEqual([])
    })
  }
}
