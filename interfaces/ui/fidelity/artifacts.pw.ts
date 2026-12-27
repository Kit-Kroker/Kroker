import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { artifacts } from './fixtures'

// T1903: the artifacts screen (V:artifacts; v14 §6.1; FR-RD-001, FR-RD-002,
// FR-X-018; P:1343-1373). The left column — heading, lede, kind chips, the
// rows — and the 560px detail aside are measured here; colours via tokens
// only.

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

async function openArtifacts(
  page: Page,
  theme: 'dark' | 'light',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/artifacts', {
    app: 'dashboard',
    scenario: artifacts.ok,
    width,
    height,
    theme,
  })
  await page.locator('[data-testid^="artifact-row-art_"]').first().waitFor({ state: 'visible' })
}

async function mainSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the left column pads 24px 20px 0 36px under a 24px heading (P:1344-1348)',
    async () => {
      const column = page.locator(`${sid('p7-artifacts-view')} > :first-child`)
      const padding = await column.evaluate((el) => getComputedStyle(el).padding)
      expect(padding, 'the left column pads 24px 20px 0 36px').toBe('24px 20px 0px 36px')
      const head = page.locator(`${sid('p7-artifacts-view')} h1`)
      await expect(head).toHaveText('Artifacts')
      await expectType(head, { size: 24, weight: 600 })
      const lede = page.locator(sid('artifacts-lede'))
      await expect(lede).toContainText('What the runs in')
      await expectToken(lede, 'font-size', '--text-13-5')
    },
  )
  await attempt('the chips sit 4px apart at radius 7; the pressed one lifts (P:1349)', async () => {
    const pressed = page.locator(`${sid('p7-artifacts-view')} [aria-pressed="true"]`).first()
    const idle = page.locator(`${sid('p7-artifacts-view')} [aria-pressed="false"]`).first()
    const chipStyle = await pressed.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(chipStyle.padding, 'a chip pads 5px 10px').toBe('5px 10px')
    expect(chipStyle.radius, 'a chip rounds at radius 7').toBe('7px')
    await expectToken(pressed, 'background-color', '--ground-raised')
    await expectToken(pressed, 'border-top-color', '--line-strong')
    await expectToken(idle, 'border-top-color', '--line')
    const chips = pressed.locator('xpath=..')
    const gap = await chips.evaluate((el) => getComputedStyle(el).gap)
    expect(gap, 'the chips sit 4px apart').toBe('4px')
  })
}

async function listSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the rows sit 4px apart in the 28px grid (P:1351-1356)', async () => {
    const rows = page.locator('[data-testid^="artifact-row-art_"]')
    await expect(rows).toHaveCount(4)
    const row = rows.first()
    const style = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.columnGap, padding: s.padding }
    })
    const widths = style.columns.split(' ').map(parseFloat)
    expect(widths).toHaveLength(4)
    expect(widths[0], 'the glyph track is 28px').toBe(28)
    expect(widths[2], 'the by track is 130px').toBe(130)
    expect(widths[3], 'the when track is 90px').toBe(90)
    expect(style.gap, '12px between the tracks').toBe('12px')
    expect(style.padding, 'a row pads 11px 14px').toBe('11px 14px')
    const list = row.locator('xpath=..')
    const rowGap = await list.evaluate((el) =>
      getComputedStyle(el).rowGap === 'normal'
        ? getComputedStyle(el).gap
        : getComputedStyle(el).rowGap,
    )
    expect(rowGap, 'the rows sit 4px apart').toBe('4px')
  })
  await attempt('the selected row lifts; the glyph box is a 26px tile (P:1355-1358)', async () => {
    const selected = page.locator('[data-testid^="artifact-row-art_"][aria-current="true"]')
    await expect(selected).toHaveCount(1)
    await expectToken(selected, 'background-color', '--ground-raised')
    await expectToken(selected, 'border-top-color', '--line-strong')
    const idle = page.locator('[data-testid^="artifact-row-art_"][aria-current="false"]').first()
    await expectToken(idle, 'border-top-color', '--line')
    const glyph = selected.locator(sid('artifact-row-glyph'))
    const tile = await box(glyph)
    expect(tile.width, 'the glyph tile is 26px wide').toBe(26)
    expect(tile.height, 'the glyph tile is 26px tall').toBe(26)
    await expectToken(glyph, 'border-top-left-radius', '--radius-7')
    await expectToken(glyph, 'background-color', '--ground-raised')
    // the second row's kind is a Spec
    await expect(
      page.locator('[data-testid^="artifact-row-art_"]').nth(1).locator(sid('artifact-row-glyph')),
    ).toHaveText('◇')
  })
}

async function detailSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the aside is a 560px shell panel with a left line (P:1361)', async () => {
    const aside = page.locator(sid('artifacts-detail'))
    const frame = await box(aside)
    expect(frame.width, 'the aside is 560px wide').toBe(560)
    const style = await aside.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, left: s.borderLeftWidth }
    })
    expect(style.padding, 'the aside pads 24px 28px 32px').toBe('24px 28px 32px')
    expect(style.left, 'the aside keeps its left line').toBe('1px')
    await expectToken(aside, 'background-color', '--ground-shell')
    await expectToken(aside, 'border-left-color', '--line')
  })
  await attempt(
    'the detail reads kind · project, the body box and the provenance rows (P:1362-1367)',
    async () => {
      const aside = page.locator(sid('artifacts-detail'))
      await expect(aside.locator(sid('artifact-detail-kind'))).toHaveText('Plan · Billing')
      const title = aside.locator(sid('artifact-detail-title'))
      await expect(title).toHaveText('Implementation plan - billing exports')
      await expectType(title, { size: 20, weight: 600 })
      const body = aside.locator(sid('artifact-detail-body'))
      const bodyStyle = await body.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(bodyStyle.padding, 'the body box pads 14px 16px').toBe('14px 16px')
      await expectToken(body, 'border-top-left-radius', '--radius-10')
      await expectToken(body, 'background-color', '--ground-canvas')
      await expectToken(body, 'border-top-color', '--line')
      const rows = aside.locator(sid('artifact-detail-row'))
      await expect(rows).toHaveCount(5)
      const keyWidth = await rows
        .first()
        .evaluate((el) => el.firstElementChild?.getBoundingClientRect().width ?? 0)
      expect(keyWidth, 'the key column is 110px').toBeGreaterThanOrEqual(109)
      expect(keyWidth, 'the key column is 110px').toBeLessThanOrEqual(111)
      const sizeRow = aside.locator(`${sid('artifact-detail-row')}[data-key="size"]`)
      await expect(sizeRow).toContainText('B')
      await expect(aside.locator(sid('artifact-detail-note'))).toContainText(
        'Stored by claim-check (FR-702)',
      )
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the screen holds at 1280 with no sideways scroll (NFR-P7-13)', async () => {
    await expect(page.locator('[data-testid^="artifact-row-art_"]').first()).toBeVisible()
    const frame = await box(page.locator(sid('artifacts-detail')))
    expect(frame.width, 'the aside stays 560px').toBe(560)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the main column', mainSweep],
  ['the list', listSweep],
  ['the detail', detailSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`artifacts: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openArtifacts(page, theme, 1280, 800)
      else await openArtifacts(page, theme)
      await sweep(page, attempt)
      expect(problems, 'artifacts gaps').toEqual([])
    })
  }
}
