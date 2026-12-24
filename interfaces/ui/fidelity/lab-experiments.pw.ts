import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { labExperiments } from './fixtures'

// T2106: the lab frame and registry (V:lab-experiments; v14 §17, §17.1;
// FR-LAB-001, 002, 010; P:1496-1562). The title, the finalist banner, the
// filter chips, the eleven-track rows, the detail aside and its metric
// cells, measured on the served fixtures. The theme rides openScreen.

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

async function openLab(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/lab', {
    app: 'dashboard',
    scenario: labExperiments.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('lab-view')).waitFor({ state: 'visible' })
  await page.locator(sid('lab-exp-row-exp_x121')).waitFor({ state: 'visible' })
}

async function frameSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the title reads 24px at weight 600 (P:1498)', async () => {
    const title = page.locator('h1', { hasText: 'Lab' }).first()
    await expect(title).toBeVisible()
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: s.fontSize, weight: s.fontWeight }
    })
    expect(style.size, 'the title is 24px').toBe('24px')
    expect(style.weight, 'the title weighs 600').toBe('600')
  })
  await attempt(
    'the finalist banner waits on --status-waiting-tint with the waiting border and 10px radius (P:1504)',
    async () => {
      const banner = page.locator(sid('lab-finalist-banner'))
      await expect(banner).toBeVisible()
      await expectToken(banner, 'background-color', '--status-waiting-tint')
      await expectToken(banner, 'border-top-color', '--status-waiting')
      await expectToken(banner, 'border-top-left-radius', '--radius-10')
    },
  )
  await attempt('the filter chips round 14px over the --line border (P:1512)', async () => {
    const chip = page.locator(sid('lab-filter-all'))
    await expect(chip).toBeVisible()
    await expectToken(chip, 'border-top-color', '--line')
    await expect(chip).toHaveCSS('border-top-left-radius', '14px')
  })
}

async function rowsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'a row rounds 9px over the --line border and runs the eleven tracks (P:1518)',
    async () => {
      const row = page.locator(sid('lab-exp-row-exp_x121'))
      await expect(row).toBeVisible()
      await expectToken(row, 'border-top-color', '--line')
      await expect(row).toHaveCSS('border-top-left-radius', '9px')
      const tracks = await row.evaluate((el) =>
        getComputedStyle(el)
          .gridTemplateColumns.split(' ')
          .map((t) => parseFloat(t)),
      )
      expect(
        tracks,
        'short, change, island, parent, status, valid, hidden, gap, cost, time, flags',
      ).toHaveLength(11)
      expect(tracks[0], 'the short track is 62px').toBe(62)
      expect(tracks[2], 'the island track is 78px').toBe(78)
      expect(tracks[3], 'the parent track is 62px').toBe(62)
      expect(tracks[4], 'the status track is 82px').toBe(82)
      expect(tracks[5], 'the valid track is 54px').toBe(54)
      expect(tracks[6], 'the hidden track is 54px').toBe(54)
      expect(tracks[7], 'the gap track is 50px').toBe(50)
      expect(tracks[8], 'the cost track is 64px').toBe(64)
      expect(tracks[9], 'the time track is 50px').toBe(50)
      expect(tracks[10], 'the flags track is 34px').toBe(34)
    },
  )
  await attempt('a high gap reads the failed colour', async () => {
    const gap = page.locator(sid('lab-gap-exp_x121'))
    await expect(gap).toBeVisible()
    await expectToken(gap, 'color', '--status-failed')
  })
}

async function detailSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the aside is 430px with the --line left border; the metric cells sit on --ground-shell at 7px',
    async () => {
      const aside = page.locator(sid('lab-exp-detail'))
      await expect(aside).toBeVisible()
      const width = await aside.evaluate((el) => getComputedStyle(el).width)
      expect(width, 'the aside stays 430px').toBe('430px')
      await expectToken(aside, 'border-left-color', '--line')
      const cell = page.locator(sid('lab-metric-validation'))
      await expect(cell).toBeVisible()
      await expectToken(cell, 'background-color', '--ground-shell')
      await expectToken(cell, 'border-top-left-radius', '--radius-7')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the frame holds at 1280; the page does not scroll sideways', async () => {
    await expect(page.locator(sid('lab-exp-row-exp_x121'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the lab frame', frameSweep],
  ['the registry rows', rowsSweep],
  ['the experiment detail', detailSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`lab-experiments: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openLab(page, theme, 1280, 800)
      else await openLab(page, theme)
      await sweep(page, attempt)
      expect(problems, 'lab-experiments gaps').toEqual([])
    })
  }
}
