import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import { factoryPipeline } from './fixtures'

// T2102: the pipeline columns and step panel (V:factory-pipeline; v14
// §7.3-7.5; FR-FAC-011..015, FR-CON-012; P:1262-1321, P:4815-4900). The
// columns' ground and radius, the cards' padding and marks, the gate badge,
// and the 400px panel, measured on the served fixtures. The theme rides
// openScreen; colours via tokens.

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

async function openPipeline(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/factory', {
    app: 'dashboard',
    scenario: factoryPipeline.ok,
    theme,
    width,
    height,
  })
  await page.locator(sid('factory-pipeline-tab')).waitFor({ state: 'visible' })
  await page.locator(sid('step-code')).waitFor({ state: 'visible' })
}

async function columnsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'a phase column sits on --ground-shell with the --line border, 12px radius and 12px padding (P:1267)',
    async () => {
      const column = page.locator(sid('phase-build'))
      await expect(column).toBeVisible()
      await expectToken(column, 'background-color', '--ground-shell')
      await expectToken(column, 'border-top-color', '--line')
      const style = await column.evaluate((el) => {
        const s = getComputedStyle(el)
        return { radius: s.borderTopLeftRadius, padding: s.padding }
      })
      expect(style.radius, 'the column rounds 12px').toBe('12px')
      expect(style.padding, 'the column pads 12px').toBe('12px')
      const gap = await column
        .locator(sid('step-code'))
        .evaluate((el) => (el.parentElement ? getComputedStyle(el.parentElement).rowGap : ''))
      expect(gap, '8px between the cards').toBe('8px')
    },
  )
}

async function cardSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'a step card pads 10px 12px on --radius-9; the selected card reads ink on raised (P:1270)',
    async () => {
      const card = page.locator(sid('step-code'))
      await expect(card).toBeVisible()
      await expect(card).toHaveCSS('padding', '10px 12px')
      await expectToken(card, 'border-top-left-radius', '--radius-9')
      await expectToken(card, 'border-top-color', '--ink-primary')
      await expectToken(card, 'background-color', '--ground-raised')
      const name = page.locator(sid('step-name-code'))
      const style = await name.evaluate((el) => {
        const s = getComputedStyle(el)
        return { size: s.fontSize, weight: s.fontWeight }
      })
      expect(style.size, 'the step name is 14px').toBe('14px')
      expect(style.weight, 'the step name weighs 600').toBe('600')
    },
  )
  await attempt('the shadow card draws dashed; the gate badge waits (P:1270, P:1276)', async () => {
    const shadow = page.locator(sid('step-lint_shim'))
    await expect(shadow).toBeVisible()
    const dash = await shadow.evaluate((el) => getComputedStyle(el).borderTopStyle)
    expect(dash, 'the shadow card is dashed').toBe('dashed')
    const badge = page.locator(sid('step-gate-plan'))
    await expect(badge).toBeVisible()
    await expectToken(badge, 'background-color', '--status-waiting-tint')
    await expectToken(badge, 'color', '--status-waiting')
  })
}

async function panelSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the panel is 400px wide on --ground-shell with the --line left border and 22px 22px 32px padding (P:1292)',
    async () => {
      const panel = page.locator(sid('step-inspector'))
      await expect(panel).toBeVisible()
      const width = await panel.evaluate((el) => getComputedStyle(el).width)
      expect(width, 'the panel stays 400px').toBe('400px')
      await expectToken(panel, 'border-left-color', '--line')
      await expectToken(panel, 'background-color', '--ground-shell')
      await expect(panel).toHaveCSS('padding', '22px 22px 32px')
      const name = page.locator(sid('step-panel-name'))
      const style = await name.evaluate((el) => {
        const s = getComputedStyle(el)
        return { size: s.fontSize, weight: s.fontWeight }
      })
      expect(style.size, 'the panel name is 20px').toBe('20px')
      expect(style.weight, 'the panel name weighs 600').toBe('600')
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the panel stays 400px at 1280 and the page does not scroll sideways', async () => {
    await expect(page.locator(sid('step-inspector'))).toBeVisible()
    const width = await page
      .locator(sid('step-inspector'))
      .evaluate((el) => getComputedStyle(el).width)
    expect(width, 'the panel stays 400px').toBe('400px')
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the phase columns', columnsSweep],
  ['the step cards', cardSweep],
  ['the step panel', panelSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`factory-pipeline: ${name} hold in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openPipeline(page, theme, 1280, 800)
      else await openPipeline(page, theme)
      await sweep(page, attempt)
      expect(problems, 'factory-pipeline gaps').toEqual([])
    })
  }
}
