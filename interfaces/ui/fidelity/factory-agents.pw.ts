import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { factoryAgents } from './fixtures'

// T2103: the agents tab (V:factory-agents; v14 §8.1-8.4; FR-X-018;
// AS-FAC-09/10/12; P:1154-1227, P:2361-2420, P:5219-5375). The three
// columns, the field rows' grid, the selected option, the draft bar, the
// will-run aside and the new-agent dialog, measured on the served fixtures.
// The theme rides openScreen; colours via tokens.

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

async function openAgents(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/factory?tab=agents', {
    app: 'dashboard',
    scenario: factoryAgents.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('factory-agents-tab')).waitFor({ state: 'visible' })
  await page.locator(sid('agent-fields')).waitFor({ state: 'visible' })
}

async function listSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the list is 260px with the --line right border and 16px 14px 24px padding (P:1156)',
    async () => {
      const list = page.locator(sid('agents-list'))
      await expect(list).toBeVisible()
      const style = await list.evaluate((el) => {
        const s = getComputedStyle(el)
        return { width: s.width, border: s.borderRightColor, padding: s.padding }
      })
      expect(style.width, 'the list stays 260px').toBe('260px')
      await expectToken(list, 'border-right-color', '--line')
      expect(style.padding, 'the list pads 16px 14px 24px').toBe('16px 14px 24px')
    },
  )
  await attempt(
    'the selected row sits raised on --radius-7; the dot is 7px and failed-red (P:1163)',
    async () => {
      const row = page.locator(sid('agent-item-def_reviewer'))
      await expect(row).toBeVisible()
      await expectToken(row, 'background-color', '--ground-raised')
      await expectToken(row, 'border-top-left-radius', '--radius-7')
      const dot = page.locator(sid('agent-dot-def_reviewer'))
      const size = await dot.evaluate((el) => {
        const s = getComputedStyle(el)
        return { w: s.width, h: s.height }
      })
      expect(size.w, 'the dot is 7px').toBe('7px')
      expect(size.h, 'the dot is 7px tall').toBe('7px')
      await expectToken(dot, 'background-color', '--status-failed')
    },
  )
  await attempt('the agent name reads 22px at weight 600 in the mono face (P:1172)', async () => {
    const name = page.locator(sid('agent-name'))
    await expect(name).toBeVisible()
    const style = await name.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: s.fontSize, weight: s.fontWeight, family: s.fontFamily }
    })
    expect(style.size, 'the agent name is 22px').toBe('22px')
    expect(style.weight, 'the agent name weighs 600').toBe('600')
    expect(style.family.toLowerCase(), 'the agent name is mono').toContain('mono')
  })
}

async function rowsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'a field row runs 200px / rest / 120px with 16px gaps and a --line bottom border (P:1200)',
    async () => {
      const row = page.locator(sid('agent-row-budget'))
      await expect(row).toBeVisible()
      const style = await row.evaluate((el) => {
        const s = getComputedStyle(el)
        return {
          columns: s.gridTemplateColumns,
          gap: s.columnGap,
          padding: s.padding,
          border: s.borderBottomColor,
        }
      })
      const tracks = style.columns.split(' ').map(parseFloat)
      expect(tracks, 'label, control, source').toHaveLength(3)
      expect(tracks[0], 'the label track is 200px').toBe(200)
      expect(tracks[2], 'the source track is 120px').toBe(120)
      expect(style.gap, '16px between the columns').toBe('16px')
      expect(style.padding, 'the row pads 14px 0').toBe('14px 0px')
      await expectToken(row, 'border-bottom-color', '--line')
    },
  )
  await attempt(
    'the selected option reads ink on the inverse; the section tab underlines 2px (P:1204, P:1196)',
    async () => {
      const option = page.locator(sid('agent-opt-budget-2'))
      await expect(option).toBeVisible()
      await expectToken(option, 'background-color', '--ink-primary')
      await expectToken(option, 'color', '--ink-inverse')
      await expectToken(option, 'border-top-left-radius', '--radius-sm')
      const tab = page.locator(sid('agent-sec-essentials'))
      const underline = await tab.evaluate((el) => getComputedStyle(el).borderBottomWidth)
      expect(underline, 'the selected tab underlines 2px').toBe('2px')
      await expectToken(tab, 'border-bottom-color', '--ink-primary')
    },
  )
}

async function stripsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the draft bar waits on --status-waiting-tint with the waiting border (P:1186)',
    async () => {
      const bar = page.locator(sid('agent-draft-bar'))
      await expect(bar).toBeVisible()
      await expectToken(bar, 'background-color', '--status-waiting-tint')
      await expectToken(bar, 'border-top-color', '--status-waiting')
    },
  )
  await attempt(
    'the will-run aside is 380px on --ground-shell with the --line left border (P:1292)',
    async () => {
      const aside = page.locator(sid('agent-will-run'))
      await expect(aside).toBeVisible()
      const width = await aside.evaluate((el) => getComputedStyle(el).width)
      expect(width, 'the aside stays 380px').toBe('380px')
      await expectToken(aside, 'border-left-color', '--line')
      await expectToken(aside, 'background-color', '--ground-shell')
      await expect(aside).toHaveCSS('padding', '18px 20px 28px')
    },
  )
  await attempt(
    'the yaml pre sits on --ground-canvas with the --line border and 9px radius (P:5219)',
    async () => {
      const pre = page.locator(sid('agent-yaml'))
      await expect(pre).toBeVisible()
      await expectToken(pre, 'background-color', '--ground-canvas')
      await expectToken(pre, 'border-top-color', '--line')
      const style = await pre.evaluate((el) => {
        const s = getComputedStyle(el)
        return { radius: s.borderTopLeftRadius, padding: s.padding }
      })
      expect(style.radius, 'the pre rounds 9px').toBe('9px')
      expect(style.padding, 'the pre pads 12px').toBe('12px')
    },
  )
}

async function modalSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the new agent dialog is 860px wide (P:2365)', async () => {
    await page.locator(sid('new-agent-btn')).click()
    const dialog = page.locator(sid('new-agent-modal'))
    await expect(dialog).toBeVisible()
    const width = await dialog.evaluate((el) => getComputedStyle(el).width)
    expect(width, 'the dialog is 860px').toBe('860px')
    await page.keyboard.press('Escape')
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the three columns stay side by side at 1280 without sideways scroll', async () => {
    const columns = page.locator(
      `${sid('agents-list')}, ${sid('agent-detail')}, ${sid('agent-will-run')}`,
    )
    const count = await columns.count()
    expect(count, 'all three columns render').toBeGreaterThanOrEqual(3)
    for (let i = 0; i < count; i += 1) {
      await expect(columns.nth(i)).toBeVisible()
    }
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the agents list', listSweep],
  ['the field rows', rowsSweep],
  ['the draft bar and will-run aside', stripsSweep],
  ['the new agent dialog', modalSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`factory-agents: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openAgents(page, theme, 1280, 800)
      else await openAgents(page, theme)
      await sweep(page, attempt)
      expect(problems, 'factory-agents gaps').toEqual([])
    })
  }
}
