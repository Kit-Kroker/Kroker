import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { factoryFrame } from './fixtures'

// T2101: the Factory frame and its change strips (V:factory-frame; v14 §7,
// §7.1, §7.2; FR-FAC-001..008, FR-FAC-010; P:1099-1112, P:1228-1261). The
// title, the tab row with its counts and underline, the scope switch, and
// the two strips, measured on the served fixtures. The theme rides
// openScreen; colours via tokens.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Scenario = typeof factoryFrame.draft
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

async function openFactory(
  page: Page,
  theme: 'dark' | 'light',
  scenario: Scenario,
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/factory', {
    app: 'dashboard',
    scenario,
    theme,
    width,
    height,
  })
  await page.locator(sid('factory-view')).waitFor({ state: 'visible' })
}

async function frameSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the title reads 24px at weight 600 (P:1103)', async () => {
    const title = page.locator('h1', { hasText: 'Factory' }).first()
    await expect(title).toBeVisible()
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: s.fontSize, weight: s.fontWeight }
    })
    expect(style.size, 'the title is 24px').toBe('24px')
    expect(style.weight, 'the title weighs 600').toBe('600')
  })
  await attempt(
    'the tab row gaps 22px over the --line border; the selected tab underlines 2px in ink (P:1108)',
    async () => {
      const row = page.locator('[role="tablist"]').first()
      await expect(row).toBeVisible()
      const gap = await row.evaluate((el) => getComputedStyle(el).columnGap)
      expect(gap, '22px between the tabs').toBe('22px')
      await expectToken(row, 'border-bottom-color', '--line')
      const selected = page.locator(sid('factory-tab-pipeline'))
      const underline = await selected.evaluate((el) => getComputedStyle(el).borderBottomWidth)
      expect(underline, 'the selected tab underlines 2px').toBe('2px')
      await expectToken(selected, 'border-bottom-color', '--ink-primary')
    },
  )
  await attempt(
    'the scope switch sits on --ground-raised with the --line border, --radius-9 and 3px padding (P:1106)',
    async () => {
      const sw = page.locator(sid('scope-project')).locator('xpath=..')
      await expect(sw).toBeVisible()
      await expectToken(sw, 'background-color', '--ground-raised')
      await expectToken(sw, 'border-top-color', '--line')
      await expectToken(sw, 'border-top-left-radius', '--radius-9')
      const padding = await sw.evaluate((el) => getComputedStyle(el).padding)
      expect(padding, 'the switch pads 3px').toBe('3px')
    },
  )
}

async function pipelineSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the pipeline body pads 18px 28px 40px 36px (P:1231)', async () => {
    const body = page.locator(sid('pipeline-main'))
    await expect(body).toBeVisible()
    await expect(body).toHaveCSS('padding', '18px 28px 40px 36px')
  })
  await attempt(
    'the draft strip sits on --status-waiting-tint with the waiting border, --radius-9 and 9px 14px padding (P:1241)',
    async () => {
      const strip = page.locator(sid('pipeline-change-strip'))
      await expect(strip).toBeVisible()
      await expectToken(strip, 'background-color', '--status-waiting-tint')
      await expectToken(strip, 'border-top-color', '--status-waiting')
      await expectToken(strip, 'border-top-left-radius', '--radius-9')
      await expect(strip).toHaveCSS('padding', '9px 14px')
    },
  )
}

async function liveSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the no-draft strip sits on --ground-shell with the --line border (P:1248)',
    async () => {
      const strip = page.locator(sid('pipeline-live-strip'))
      await expect(strip).toBeVisible()
      await expectToken(strip, 'background-color', '--ground-shell')
      await expectToken(strip, 'border-top-color', '--line')
    },
  )
}

async function tabsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the connected-agents tab keeps the padded body; the harnesses tab is flush (P:1231, P:1322)',
    async () => {
      await page.locator(sid('factory-tab-connected-agents')).click()
      const padded = page.locator(sid('connected-agents-view'))
      await expect(padded).toBeVisible()
      await expect(padded.locator('xpath=..')).toHaveCSS('padding', '18px 36px 32px')
      await page.locator(sid('factory-tab-harnesses')).click()
      const table = page.locator(sid('harnesses-table'))
      await expect(table).toBeVisible()
      await expect(page.locator(sid('factory-harnesses-tab')).locator('xpath=..')).toHaveCSS(
        'padding',
        '0px',
      )
    },
  )
  await attempt('the agents columns run to the tab body edges (P:1155)', async () => {
    await page.locator(sid('factory-tab-agents')).click()
    const tab = page.locator(sid('factory-agents-tab'))
    await expect(tab).toBeVisible()
    await expect(tab.locator('xpath=..')).toHaveCSS('padding', '0px')
  })
}

async function modalSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the new-pipeline backdrop is --backdrop and Escape closes it', async () => {
    await page.locator(sid('new-pipeline-btn')).click()
    await expectToken(page.locator(sid('modal-backdrop')), 'background-color', '--backdrop')
    await page.keyboard.press('Escape')
    await expect(page.locator(sid('new-pipeline-modal'))).toHaveCount(0)
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the frame holds at 1280 without sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator(sid('factory-pipeline-tab'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, Scenario, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the frame', factoryFrame.draft, frameSweep],
  ['the pipeline tab', factoryFrame.draft, pipelineSweep],
  ['the live strip', factoryFrame.live, liveSweep],
  ['the other tab bodies', factoryFrame.draft, tabsSweep],
  ['the new-pipeline modal', factoryFrame.draft, modalSweep],
  ['the small desktop', factoryFrame.draft, smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, scenario, sweep] of THEMED) {
    test(`factory-frame: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openFactory(page, theme, scenario, 1280, 800)
      else await openFactory(page, theme, scenario)
      await sweep(page, attempt)
      expect(problems, 'factory-frame gaps').toEqual([])
    })
  }
}
