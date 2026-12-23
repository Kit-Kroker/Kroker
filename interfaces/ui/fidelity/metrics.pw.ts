import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { metricsOk } from './fixtures'

// T1905: the metrics screen (V:metrics; v14 §12; FR-RD-010..014, AS-RD-02,
// AS-RD-03; FR-X-018; P:1837-1976). The header with its period switch, the
// quality pair, chain vs swarm and the lab summary, the KPI grid, the
// weekly plot and run time, and return-on-spend over by-source. The theme
// rides openScreen. Colours via tokens only.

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

async function openMetrics(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/metrics', {
    app: 'dashboard',
    scenario: metricsOk.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('metrics-kpi-grid')).waitFor({ state: 'visible' })
}

async function mainSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the view pads 28px 36px 40px under a 24px heading (P:1838-1842)', async () => {
    const view = page.locator(sid('metrics-view'))
    const padding = await view.evaluate((el) => getComputedStyle(el).padding)
    expect(padding, 'the view pads 28px 36px 40px').toBe('28px 36px 40px')
    const head = view.locator('h1')
    await expect(head).toHaveText('Metrics')
    await expectType(head, { size: 24, weight: 600 })
    const lede = page.locator(sid('metrics-lede'))
    await expect(lede).toContainText('How the factory does on real work')
    await expectToken(lede, 'font-size', '--text-13-5')
  })
  await attempt('the period switch is a raised pill with pressed ink (P:1843-1845)', async () => {
    const active = page.locator(
      `${sid('metrics-view')} [data-testid^="period-"][aria-pressed="true"]`,
    )
    const wrapper = active.locator('xpath=..')
    const wrapStyle = await wrapper.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        padding: s.padding,
        gap: s.columnGap,
        radius: s.borderTopLeftRadius,
        ground: s.backgroundColor,
      }
    })
    expect(wrapStyle.padding, 'the switch pads 3px').toBe('3px')
    expect(wrapStyle.gap, '2px between the buttons').toBe('2px')
    await expectToken(wrapper, 'border-top-left-radius', '--radius-9')
    await expectToken(wrapper, 'background-color', '--ground-raised')
    await expectToken(wrapper, 'border-top-color', '--line')
    const buttonStyle = await active.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(buttonStyle.padding, 'a period button pads 6px 14px').toBe('6px 14px')
    await expectToken(active, 'border-top-left-radius', '--radius-6')
    await expectToken(active, 'background-color', '--ink-primary')
    await expectToken(active, 'color', '--ink-inverse')
  })
  await attempt('the section headings read 16px 600 (P:1850)', async () => {
    const heading = page.getByText('Quality', { exact: true }).first()
    await expectType(heading, { size: 16, weight: 600 })
  })
}

async function qualitySweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the quality links and the chain+lab pair sit in their grids (P:1852-1870)',
    async () => {
      const qualityLink = page.locator(sid('quality-compare'))
      await expect(qualityLink).toContainText('Compare arms × graphs →')
      await expect(page.locator(sid('quality-interfaces'))).toContainText('Harness interfaces →')
      const chain = page.locator(sid('chain-vs-swarm-card'))
      const qualityGrid = qualityLink.locator('xpath=..')
      const qualityStyle = await qualityGrid.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, gap: s.columnGap, width: s.maxWidth }
      })
      const qWidths = qualityStyle.columns.split(' ').map(parseFloat)
      expect(qWidths, 'two equal tracks').toHaveLength(2)
      expect(qWidths[0]).toBeCloseTo(qWidths[1], 0)
      expect(qualityStyle.gap, '12px in the quality grid').toBe('12px')
      expect(qualityStyle.width, 'the quality grid caps at 1100px').toBe('1100px')

      const pair = chain.locator('xpath=..')
      const pairStyle = await pair.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, gap: s.columnGap }
      })
      const pWidths = pairStyle.columns.split(' ').map(parseFloat)
      expect(pWidths).toHaveLength(2)
      expect(pWidths[0] / pWidths[1], 'chain leads at 1.6 parts').toBeCloseTo(1.6, 1)
      expect(pairStyle.gap, '12px in the pair').toBe('12px')
      const chainStyle = await chain.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(chainStyle.padding, 'a pair card pads 16px 18px').toBe('16px 18px')
      await expectToken(chain, 'border-top-color', '--line')
      await expectToken(chain, 'background-color', '--ground-shell')

      const head = chain.locator('div').first()
      const headGrid = await head.evaluate((el) => getComputedStyle(el).gridTemplateColumns)
      const tracks = headGrid.split(' ').map(parseFloat)
      expect(tracks, 'six tracks: arm then the five figures').toHaveLength(6)
      expect(tracks.slice(1)).toEqual([50, 64, 80, 74, 64])
      expect(await head.evaluate((el) => getComputedStyle(el).columnGap)).toBe('10px')
    },
  )
}

async function kpiSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'four KPI tiles in equal tracks; the value reads 30px mono over a 120x34 spark',
    async () => {
      const grid = page.locator(sid('metrics-kpi-grid'))
      const style = await grid.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, gap: s.columnGap }
      })
      const widths = style.columns.split(' ').map(parseFloat)
      expect(widths, 'four equal tracks').toHaveLength(4)
      for (const width of widths) expect(width, 'equal tracks').toBeCloseTo(widths[0], 0)
      await expectToken(grid, 'column-gap', '--space-3')
      const tile = page.locator(`${sid('metrics-kpi-grid')} [data-testid^="kpi-"]`).first()
      const value = tile.locator(sid('kpi-value'))
      await expectToken(value, 'font-size', '--text-30')
      await expectType(value, { weight: 600, family: 'mono' })
      const spark = tile.locator(sid('kpi-spark'))
      const sparkBox = await box(spark)
      expect(sparkBox.width, 'the spark draws 120px wide').toBe(120)
      expect(sparkBox.height, 'the spark draws 34px tall').toBe(34)
    },
  )
}

async function chartsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the weekly plot and run time share a 2-track row; the plot stands 190px (P:1890-1930)',
    async () => {
      const closed = page.locator(sid('closed-runs-card'))
      const row = closed.locator('xpath=..')
      const rowStyle = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, gap: s.columnGap }
      })
      const widths = rowStyle.columns.split(' ').map(parseFloat)
      expect(widths, 'two equal tracks').toHaveLength(2)
      expect(widths[0]).toBeCloseTo(widths[1], 0)
      await expectToken(row, 'column-gap', '--space-3')
      const plot = page
        .locator(`${sid('closed-runs-card')} [data-testid^="week-"]`)
        .first()
        .locator('xpath=..')
      const plotBox = await box(plot)
      expect(plotBox.height, 'the weekly plot stands 190px tall').toBe(190)
      await expectToken(plot, 'border-bottom-color', '--line-strong')
      const bar = page.locator(`${sid('run-time-card')} [data-testid^="time-"]`).first()
      const barBox = await box(bar)
      expect(barBox.height, 'a time row stands 22px tall').toBe(22)
    },
  )
  await attempt('the outcome segments ride the status tokens (P:1899-1906)', async () => {
    const seg = page.locator('[data-testid^="seg-"][data-testid$="-completed"]').first()
    await expectToken(seg, 'background-color', '--status-done')
    const escalated = page.locator('[data-testid^="seg-"][data-testid$="-escalated"]').first()
    if ((await escalated.count()) > 0) {
      await expectToken(escalated, 'background-color', '--status-waiting')
    }
    const failed = page.locator('[data-testid^="seg-"][data-testid$="-failed"]').first()
    if ((await failed.count()) > 0) {
      await expectToken(failed, 'background-color', '--status-failed')
    }
    const rejected = page.locator('[data-testid^="seg-"][data-testid$="-rejected"]').first()
    if ((await rejected.count()) > 0) {
      await expectToken(rejected, 'background-color', '--ink-secondary')
    }
  })
}

async function bottomSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('return on spend and by source share a 2-track row (P:1931-1976)', async () => {
    const ros = page.locator(sid('return-on-spend-card'))
    const row = ros.locator('xpath=..')
    const rowStyle = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.columnGap }
    })
    const widths = rowStyle.columns.split(' ').map(parseFloat)
    expect(widths, 'two equal tracks').toHaveLength(2)
    expect(widths[0]).toBeCloseTo(widths[1], 0)
    await expectToken(row, 'column-gap', '--space-3')
    await expect(ros).toContainText('a model, not a measurement')
    const bySource = page.locator(sid('by-source-card'))
    const head = bySource.locator('div').first()
    const tracks = (await head.evaluate((el) => getComputedStyle(el).gridTemplateColumns))
      .split(' ')
      .map(parseFloat)
    expect(tracks, 'five tracks: source then the figures').toHaveLength(5)
    expect(tracks[0], 'the source track is 110px').toBe(110)
    expect(tracks[1], 'the items track is 60px').toBe(60)
    expect(tracks[4], 'the per-PR track is 84px').toBe(84)
    expect(await head.evaluate((el) => getComputedStyle(el).columnGap)).toBe('12px')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the merged bar keeps a readable width beside its figures', async () => {
    const track = page.locator('[data-testid^="source-"] [aria-hidden="true"]').first()
    expect((await box(track)).width, 'the merged bar track').toBeGreaterThanOrEqual(40)
  })
  await attempt('no stage label is truncated', async () => {
    const cut = await page
      .locator(`${sid('run-time-card')} [data-testid^="time-"] > span:first-child`)
      .evaluateAll((els) => els.filter((el) => el.scrollWidth > el.clientWidth).length)
    expect(cut, 'truncated labels').toBe(0)
  })
  await attempt('the screen holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator(sid('metrics-kpi-grid'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the main column', mainSweep],
  ['the quality pair', qualitySweep],
  ['the KPI grid', kpiSweep],
  ['the charts', chartsSweep],
  ['the bottom row', bottomSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`metrics: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openMetrics(page, theme, 1280, 800)
      else await openMetrics(page, theme)
      await sweep(page, attempt)
      expect(problems, 'metrics gaps').toEqual([])
    })
  }
}
