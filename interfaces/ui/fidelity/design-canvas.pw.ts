import { expect, test, type Page } from '@playwright/test'
import { box, expectBox, expectToken, openScreen } from './harness'
import { design, DESIGN_SHA } from './fixtures'

// T1805: the design screen (V:design-canvas; v14 §5.3; FR-FAC-020;
// P:231-272, 282-330, 596-627). Opened on the dashboard at
// /#/graphs/<DESIGN_SHA> with the design fixture's states. The three
// columns, the toolbar, the palette, the canvas mapping and the edge editor
// are measured here; colours via tokens only.

const sid = (testid: string) => `[data-testid="${testid}"]`
const SHA_HEX = DESIGN_SHA.slice('sha256:'.length, 'sha256:'.length + 12)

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

async function openDesign(
  page: Page,
  state: 'ok' | 'errors' = 'ok',
  options: { fromFactory?: boolean; width?: number; height?: number } = {},
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  const query = options.fromFactory ? '?from=factory' : ''
  await openScreen(page, `/#/graphs/${DESIGN_SHA}${query}`, {
    app: 'dashboard',
    scenario: design[state],
    width: options.width ?? 1920,
    height: options.height ?? 1080,
  })
  await page.locator(sid('design-canvas')).waitFor({ state: 'visible' })
}

/** Walks the edge's path for a point the browser really hits, then clicks it. */
async function clickEdge(page: Page, key: string): Promise<void> {
  const points = await page
    .locator(
      `${sid('design-canvas')} [data-testid="graph-edge"][data-key="${key}"] .vue-flow__edge-path`,
    )
    .first()
    .evaluate((el) => {
      const path = el as SVGPathElement
      const ctm = path.getScreenCTM()
      if (!ctm) return []
      const group = path.closest('[data-testid="graph-edge"]')
      const found: Array<{ x: number; y: number }> = []
      for (let f = 0.15; f <= 0.9; f += 0.05) {
        const at = path.getPointAtLength(path.getTotalLength() * f)
        const screen = new DOMPoint(at.x, at.y).matrixTransform(ctm)
        const hit = document.elementFromPoint(screen.x, screen.y)
        if (group && hit && group.contains(hit)) found.push({ x: screen.x, y: screen.y })
      }
      return found
    })
  expect(points.length, `a clickable point lies on the ${key} edge`).toBeGreaterThan(0)
  await page.mouse.click(points[0].x, points[0].y)
}

async function frameSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the three columns hold: palette 264, canvas between, aside 372 (S5.3)',
    async () => {
      const palette = await box(page.locator(sid('design-palette')))
      const aside = await box(page.locator(sid('design-aside')))
      const canvas = await box(page.locator(sid('design-canvas')))
      expect(palette.width, 'the palette column is 264px').toBe(264)
      expect(aside.width, 'the aside column is 372px').toBe(372)
      expect(Math.round(canvas.x), 'the canvas starts at the palette’s right edge').toBe(
        Math.round(palette.x + palette.width),
      )
      expect(Math.round(canvas.x + canvas.width), 'the canvas ends at the aside').toBe(
        Math.round(aside.x),
      )
    },
  )
  await attempt('the toolbar is a 56px band over a bottom line (P:282)', async () => {
    const toolbar = page.locator(sid('design-toolbar'))
    expect((await box(toolbar)).height, 'the toolbar band is 56px tall').toBe(56)
    await expect(toolbar).toHaveCSS('border-bottom-width', '1px')
    await expect(toolbar).toHaveCSS('border-bottom-style', 'solid')
  })
  await attempt('from the factory it names the trail back (P:283)', async () => {
    await expect(page.locator(sid('design-back'))).toHaveText('← Simple view')
    await expect(page.locator(sid('design-crumb'))).toHaveText('Factory · Pipeline · Detailed')
  })
  await attempt(
    'the sha chip names the content; the draft line reads saved (P:284-285)',
    async () => {
      const sha = page.locator(sid('design-sha'))
      await expect(sha).toHaveText(`content_sha ${SHA_HEX}`)
      await expectToken(sha, 'font-family', '--font-mono')
      const draft = page.locator(sid('design-draft'))
      await expect(draft).toHaveAttribute('data-dirty', 'false')
      await expect(draft).toHaveText('saved')
      await expectToken(draft, 'color', '--ink-secondary')
    },
  )
  await attempt('undo and redo sit at 34x32 with their labels (P:288-291)', async () => {
    const undo = page.locator(sid('design-undo'))
    const redo = page.locator(sid('design-redo'))
    await expectBox(undo, { width: 34, height: 32 })
    await expectBox(redo, { width: 34, height: 32 })
    await expect(undo).toHaveAttribute('aria-label', 'Undo')
    await expect(redo).toHaveAttribute('aria-label', 'Redo')
    await expect(undo).toHaveText('↶')
    await expect(redo).toHaveText('↷')
    // a fresh document: nothing to undo
    await expect(undo).toBeDisabled()
  })
  await attempt('valid, save and run close the toolbar (P:292-296)', async () => {
    await expect(page.locator(sid('design-valid'))).toHaveText('✓ Valid')
    await expect(page.locator(sid('design-save'))).toHaveText('Save version')
    await expect(page.locator(sid('design-run'))).toHaveText('Run')
    await expect(page.locator(sid('design-run-prompt'))).toHaveCount(0)
  })
}

async function paletteSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the palette opens with its head, the search and the stage groups (P:231-241)',
    async () => {
      const palette = page.locator(sid('design-palette'))
      await expect(palette.getByText('Add a node')).toBeVisible()
      await expect(palette.getByText('drag or click')).toBeVisible()
      const search = palette.getByTestId('palette-search')
      await expect(search).toHaveAttribute('aria-label', 'Filter node types')
      await expect(search).toHaveAttribute('placeholder', 'Filter by name, role or stage')
      const titles = palette.locator('[data-testid="palette-title"]')
      await expect(titles).toHaveCount(4)
      await expect(titles.nth(0)).toHaveText('understand')
      await expect(titles.nth(3)).toHaveText('ship')
      for (let i = 0; i < 4; i++) {
        const transform = await titles.nth(i).evaluate((el) => getComputedStyle(el).textTransform)
        expect(transform, 'a group title sets uppercase').toBe('uppercase')
        await expectToken(titles.nth(i), 'color', '--ink-muted')
      }
      const items = palette.locator('[data-testid="palette-item"]')
      await expect(items).toHaveCount(8)
      await expect(items.nth(0)).toHaveAttribute('data-key', 'intake')
      await expect(items.nth(0)).toContainText('coordinator')
      await expect(items.nth(7)).toHaveAttribute('data-key', 'deploy')
    },
  )
  await attempt(
    'the planned section is collapsed until its toggle opens it (P:262-272)',
    async () => {
      const toggle = page.locator(sid('palette-planned-toggle'))
      await expect(toggle).toContainText('Planned · not shipped')
      await expect(toggle).toHaveAttribute('aria-expanded', 'false')
      await expect(page.locator('[data-key="verify"]')).toHaveCount(0)
      await toggle.click()
      await expect(toggle).toHaveAttribute('aria-expanded', 'true')
      const planned = page.locator(sid('palette-planned-open'))
      await expect(planned.locator('[data-testid="palette-item"]')).toHaveCount(8)
      await expect(planned.locator('[data-key="review.static"]')).toBeVisible()
    },
  )
  await attempt('a matching query opens the planned section without the toggle', async () => {
    await page.getByTestId('palette-search').fill('retro')
    await expect(page.locator(sid('palette-planned-toggle'))).toHaveAttribute(
      'aria-expanded',
      'true',
    )
    await expect(page.locator('[data-key="retro"]')).toBeVisible()
  })
  await attempt('clicking a planned step is refused with its notice (FR-FAC-020)', async () => {
    await page.getByTestId('palette-search').fill('')
    // earlier attempts may have left the section open: only open a closed one
    const toggle = page.locator(sid('palette-planned-toggle'))
    if ((await toggle.getAttribute('aria-expanded')) !== 'true') await toggle.click()
    await page.locator('[data-key="verify"]').click()
    const notice = page.locator(sid('design-notice'))
    await expect(notice).toBeVisible()
    await expect(notice).toContainText('not shipped')
  })
}

async function canvasSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the canvas draws the document: four nodes, two gates, controls (P:298-330)',
    async () => {
      const canvas = page.locator(sid('design-canvas'))
      await expect(canvas.locator('[data-testid="graph-controls"]')).toBeVisible()
      for (const key of ['n1', 'n2', 'n3', 'n4']) {
        await expect(canvas.locator(`[data-testid="graph-node"][data-key="${key}"]`)).toBeVisible()
      }
      await expect(canvas.locator('[data-key="n2"]')).toHaveClass(/cmp-graph-node-gate/)
      await expect(canvas.locator('[data-key="n3"]')).toHaveClass(/cmp-graph-node-gate/)
      await expect(canvas.locator('[data-key="n1"]')).not.toHaveClass(/cmp-graph-node-gate/)
      const back = canvas.locator('[data-testid="graph-edge"][data-key="n3>n2"]')
      await expect(back).toHaveClass(/cmp-graph-edge-backward/)
      // the label layer is the canvas's own, outside the edge's group
      await expect(canvas.locator('[data-testid="edge-note"]')).toHaveText('max 3')
    },
  )
  await attempt(
    'clicking the back edge opens the editor and steers its max (FR-FAC-020, P:606-627)',
    async () => {
      await clickEdge(page, 'n3>n2')
      const editor = page.locator(sid('design-edge-editor'))
      await expect(editor).toBeVisible()
      await expect(editor).toContainText('Edge')
      await expect(editor).toContainText('n3 → n2')
      await expect(editor).toContainText(
        'this edge closes a cycle; the router counts each traversal',
      )
      await expect(page.locator(sid('edge-max-value'))).toHaveText('3')
      await page.locator(sid('edge-max-inc')).click()
      await expect(page.locator(sid('edge-max-value'))).toHaveText('4')
      for (let i = 0; i < 4; i++) await page.locator(sid('edge-max-dec')).click()
      await expect(page.locator(sid('edge-max-value'))).toHaveText('—')
      await expect(page.locator(sid('edge-delete'))).toHaveText('Delete edge')
    },
  )
  await attempt(
    'a forward edge without a value cannot move; the pane restores the panel',
    async () => {
      await clickEdge(page, 'n1>n2')
      const editor = page.locator(sid('design-edge-editor'))
      await expect(editor).toContainText('only a back edge may carry it')
      await expect(page.locator(sid('edge-max-value'))).toHaveText('—')
      await expect(page.locator(sid('edge-max-inc'))).toBeDisabled()
      await expect(page.locator(sid('edge-max-dec'))).toBeDisabled()
      await page.locator('.vue-flow__pane').click({ position: { x: 20, y: 20 } })
      await expect(page.locator(sid('validation-panel'))).toBeVisible()
      await expect(page.locator(sid('design-edge-editor'))).toHaveCount(0)
    },
  )
}

async function editSweep(page: Page, attempt: Attempt): Promise<void> {
  const canvas = page.locator(sid('design-canvas'))
  const edges = canvas.locator('[data-testid="graph-edge"]')
  const zoom = canvas.locator(sid('graph-zoom-fit'))
  await attempt('an added node leaves the edges and the view where they were', async () => {
    await expect(edges).toHaveCount(4)
    await canvas.locator(sid('graph-zoom-in')).click()
    const shown = await zoom.innerText()
    const before = await box(canvas.locator('[data-testid="graph-node"][data-key="n1"]'))
    await page.locator('[data-testid="palette-item"][data-key="intake"]').click()
    await expect(canvas.locator('[data-testid="graph-node"][data-key="intake_5"]')).toBeVisible()
    await expect(edges).toHaveCount(4)
    await expect(zoom).toHaveText(shown)
    const after = await box(canvas.locator('[data-testid="graph-node"][data-key="n1"]'))
    expect(Math.round(after.x), 'n1 did not move across').toBe(Math.round(before.x))
    expect(Math.round(after.y), 'n1 did not move down').toBe(Math.round(before.y))
  })
  await attempt('undo takes the node away and keeps the edges', async () => {
    await page.locator(sid('design-undo')).click()
    await expect(canvas.locator('[data-testid="graph-node"][data-key="intake_5"]')).toHaveCount(0)
    await expect(edges).toHaveCount(4)
  })
  await attempt('a dropped node lands where it was dropped', async () => {
    const pane = canvas.locator('.vue-flow__pane')
    const area = await box(pane)
    const spot = { x: area.width * 0.5, y: area.height * 0.8 }
    await page
      .locator('[data-testid="palette-item"][data-key="intake"]')
      .dragTo(pane, { targetPosition: spot })
    const node = canvas.locator('[data-testid="graph-node"][data-key="intake_5"]')
    await expect(node).toBeVisible()
    await expect(edges).toHaveCount(4)
    const placed = await box(node)
    expect(Math.abs(placed.x + placed.width / 2 - (area.x + spot.x))).toBeLessThanOrEqual(3)
    expect(placed.y).toBeLessThanOrEqual(area.y + spot.y)
    expect(placed.y + placed.height).toBeGreaterThanOrEqual(area.y + spot.y)
  })
}

async function errorsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'two failing checks show in the button and the panel (P:292, P:646-663)',
    async () => {
      await expect(page.locator(sid('design-valid'))).toHaveText('✕ 2 errors')
      // nothing is selected on load: the validation panel shows first
      const panel = page.locator(sid('validation-panel'))
      await expect(panel).toBeVisible()
      await expect(panel.locator('[data-testid="validation-check"]')).toHaveCount(8)
      await expect(
        panel.locator('[data-testid="validation-check"][data-passed="false"]'),
      ).toHaveCount(2)
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the design view holds at 1280x800 with its columns (NFR-P7-13)', async () => {
    const palette = await box(page.locator(sid('design-palette')))
    const aside = await box(page.locator(sid('design-aside')))
    expect(palette.width, 'the palette stays 264px').toBe(264)
    expect(aside.width, 'the aside stays 372px').toBe(372)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
  await attempt('the toolbar wraps: the sha and the draft line stay in the column', async () => {
    const bar = await box(page.locator(sid('design-toolbar')))
    for (const hook of ['design-sha', 'design-draft', 'design-run']) {
      const item = await box(page.locator(sid(hook)))
      expect(item.x + item.width, `${hook} ends inside the bar`).toBeLessThanOrEqual(
        bar.x + bar.width + 1,
      )
    }
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the frame', frameSweep],
  ['the palette', paletteSweep],
  ['the canvas', canvasSweep],
  ['editing', editSweep],
  ['the failing checks', errorsSweep],
  ['the small desktop', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`design-canvas: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the frame') await openDesign(page, 'ok', { fromFactory: true })
      else if (name === 'the failing checks') await openDesign(page, 'errors')
      else if (name === 'the small desktop')
        await openDesign(page, 'ok', { width: 1280, height: 800 })
      else await openDesign(page)
      await sweep(page, attempt)
      expect(problems, 'design-canvas gaps').toEqual([])
    })
  }
}
