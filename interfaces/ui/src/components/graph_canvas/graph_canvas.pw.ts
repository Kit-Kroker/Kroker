import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-graph_canvas-${profile}`

test.beforeEach(async ({ page }) => {
  await page.goto('/')
})

test('renders one node per supplied node, keyed by key', async ({ page }) => {
  // clause: GRAPH_CANVAS-1
  await expect(page.locator(`${at('edit-pre-code')} [data-testid="graph-node"]`)).toHaveCount(4)
  const dup = page.locator(`${at('edit-duplicate-ids')} [data-testid="graph-node"]`)
  await expect(dup).toHaveCount(2)
  await expect(dup.nth(0)).toHaveAttribute('data-key', 'intake')
  await expect(dup.nth(1)).toHaveAttribute('data-key', 'intake~2')
})

test('a backward edge renders curved with its stable class', async ({ page }) => {
  // clause: GRAPH_CANVAS-2
  const backward = page.locator(`${at('run-looped')} .cmp-graph-edge-backward`)
  await expect(backward).toHaveCount(1)
  const d = await backward.locator('path').first().getAttribute('d')
  expect(d).toMatch(/^M [-\d.]+,[-\d.]+ C /)
  await expect(
    page.locator(`${at('run-looped')} .cmp-graph-edge:not(.cmp-graph-edge-backward)`),
  ).toHaveCount(3)
})

test('an edge with a counter renders used/max as text', async ({ page }) => {
  // clause: GRAPH_CANVAS-3
  await expect(
    page.locator(`${at('run-looped')} .vue-flow__edge-text`, { hasText: '2/3' }),
  ).toHaveCount(1)
})

test('a node status carries its stable class', async ({ page }) => {
  // clause: GRAPH_CANVAS-4
  await expect(page.locator(`${at('run-mid-flight')} .cmp-graph-node-running`)).toHaveCount(1)
  await expect(page.locator(`${at('run-mid-flight')} .cmp-graph-node-done`)).toHaveCount(1)
  await expect(page.locator(`${at('run-gate-pending')} .cmp-graph-node-blocked`)).toHaveCount(1)
  await expect(page.locator(`${at('run-skipped-leg')} .cmp-graph-node-skipped`)).toHaveCount(2)
  await expect(page.locator(`${at('run-interrupted')} .cmp-graph-node-cancelled`)).toHaveCount(1)
  await expect(page.locator(`${at('run-mid-flight')} [data-testid="node-metrics"]`)).toContainText(
    '$1.87',
  )
})

test('run mode offers no connectable handle and no draggable node', async ({ page }) => {
  // clause: GRAPH_CANVAS-5
  await expect(page.locator(`${at('run-mid-flight')} .vue-flow__handle.connectable`)).toHaveCount(0)
  await expect(page.locator(`${at('run-mid-flight')} .vue-flow__node.draggable`)).toHaveCount(0)
  await expect(page.locator(`${at('edit-pre-code')} .vue-flow__node.draggable`)).toHaveCount(4)
})

test('issue counts decorate nodes', async ({ page }) => {
  // clause: GRAPH_CANVAS-1
  await expect(page.locator(`${at('edit-with-issues')} [data-testid="node-issues"]`)).toHaveText([
    '2',
  ])
})

test('canvas colours resolve through tokens', async ({ page }) => {
  // clause: GRAPH_CANVAS-7
  const stroke = await page
    .locator(`${at('edit-pre-code')} .vue-flow__edge-path`)
    .first()
    .evaluate((el) => getComputedStyle(el).stroke)
  const token = await page.evaluate(() =>
    getComputedStyle(document.documentElement).getPropertyValue('--line-strong').trim(),
  )
  expect(token).not.toBe('')
  expect(stroke).not.toBe('')
  const linked = await page.evaluate(() =>
    [...document.styleSheets].some((s) => (s.href ?? '').includes('vue-flow')),
  )
  expect(linked).toBe(false)
})

// --- 018 T022 (data-model §4.1): sinks and edge decorations ---------------
test('a lit sink renders its outcome and sub; an unlit sink the same texts without the lit class', async ({
  page,
}) => {
  // clause: GRAPH_CANVAS-10
  const failed = page.locator(`${at('sink-failed')} [data-testid="graph-node"][data-key="outcome"]`)
  await expect(failed).toBeVisible()
  await expect(failed.locator('[data-testid="sink-outcome"]')).toHaveText('failed')
  await expect(failed.locator('[data-testid="sink-sub"]')).toHaveText('failed:quarantined-tasks')
  await expect(page.locator(`${at('sink-failed')} .cmp-graph-sink-lit`)).toHaveCount(1)
  await expect(page.locator(`${at('sink-escalated')} [data-testid="sink-outcome"]`)).toHaveText(
    'escalated',
  )
  await expect(page.locator(`${at('sink-escalated')} .cmp-graph-sink-lit`)).toHaveCount(0)
})

test('edge payloads show under the toggle, and never without one', async ({ page }) => {
  // clause: GRAPH_CANVAS-11
  await expect(page.locator(`${at('sink-failed')} [data-testid="edge-payload"]`)).toHaveText(
    'plan.json',
  )
  await expect(page.locator(`${at('run-looped')} [data-testid="edge-payload"]`)).toHaveCount(0)
})

test('an edge note renders on the revise loop', async ({ page }) => {
  // clause: GRAPH_CANVAS-12
  await expect(page.locator(`${at('sink-failed')} [data-testid="edge-note"]`)).toHaveText(
    'next revise escalates the run',
  )
})

test('the grid prop toggles the dot-grid class on the canvas', async ({ page }) => {
  // clause: GRAPH_CANVAS-13
  await expect(page.locator(`${at('sink-completed')} .cmp-graph-canvas--grid`)).toHaveCount(1)
  await expect(page.locator(`${at('run-mid-flight')} .cmp-graph-canvas--grid`)).toHaveCount(0)
})

// --- T1802 RED: the run look (v14 §5.1; FR-RUN-001; P:341-419) --------------
// The node is 172px on the raised ground; a gate rounds at 16px; the sink is
// 170x52 at radius 26; run edges stroke their state colours; the tooltip is
// 270px; the legend and the controls sit at the canvas's bottom corners.
// 'run-live' is the profile whose stage edges carry run states, a tooltip,
// and the legend + controls content — it lands with the production.

test('the run node carries the canvas look and the gate node the gate class', async ({ page }) => {
  // clause: GRAPH_CANVAS-14
  // clause: GRAPH_CANVAS-1
  // structure and stable classes here; the pixel geometry lives in
  // fidelity/run-canvas.pw.ts
  const node = page.locator(`${at('run-mid-flight')} [data-testid="graph-node"][data-key="intake"]`)
  await expect(node).toBeVisible()
  await expect(node).toHaveClass(/cmp-graph-node/)
  const gate = page
    .locator(`${at('run-gate-pending')} [data-testid="graph-node"][data-key="architecture"]`)
    .first()
  await expect(gate).toBeVisible()
  await expect(gate).toHaveClass(/cmp-graph-node-gate/)
  // the custom properties the look consumes resolve to non-empty values
  const tokens = await page.evaluate(() =>
    ['--radius-9', '--ground-raised', '--line-strong'].map((name) =>
      getComputedStyle(document.documentElement).getPropertyValue(name).trim(),
    ),
  )
  for (const value of tokens) {
    expect(value, 'the token resolves').not.toBe('')
  }
})

test('a sink pill carries the sink classes with its outcome and sub', async ({ page }) => {
  // clause: GRAPH_CANVAS-14
  // clause: GRAPH_CANVAS-10
  const sink = page.locator(`${at('sink-failed')} [data-testid="graph-node"].cmp-graph-sink`)
  await expect(sink).toBeVisible()
  await expect(sink).toHaveClass(/cmp-graph-sink/)
  await expect(sink.locator('[data-testid="sink-outcome"]')).toHaveText('failed')
  await expect(sink.locator('[data-testid="sink-sub"]')).toHaveText('failed:quarantined-tasks')
})

test('run edges stroke their state colours; the active one animates', async ({ page }) => {
  // clause: GRAPH_CANVAS-15
  // clause: GRAPH_CANVAS-2
  // a computed stroke comes back as a resolved colour while the token is
  // written hex, so resolve the token on a probe path and compare two reads
  // resolve the token on a probe path; and target .vue-flow__edge-path, the
  // edge's own path, not the first path in the group (the marker's is one)
  const strokeOf = async (key: string, declaration: string) =>
    page
      .locator(
        `${at('run-live')} [data-testid="graph-edge"][data-key="${key}"] .vue-flow__edge-path`,
      )
      .first()
      .evaluate((el, decl) => {
        const probe = document.createElementNS('http://www.w3.org/2000/svg', 'path')
        probe.style.stroke = decl
        el.appendChild(probe)
        const wanted = getComputedStyle(probe).stroke
        probe.remove()
        return { got: getComputedStyle(el).stroke, wanted }
      }, declaration)
  const active = await strokeOf('plan>code', 'var(--status-running)')
  expect(active.got, 'the active edge strokes the running colour').toBe(active.wanted)
  const animation = await page
    .locator(
      `${at('run-live')} [data-testid="graph-edge"][data-key="plan>code"] .vue-flow__edge-path`,
    )
    .first()
    .evaluate((el) => getComputedStyle(el).animationName)
  expect(animation, 'the active edge animates').not.toBe('none')
  const done = await strokeOf('intake>plan', 'var(--status-done)')
  expect(done.got, 'the done edge strokes the done colour').toBe(done.wanted)
  const idleOpacity = await page
    .locator(
      `${at('run-live')} [data-testid="graph-edge"][data-key="review>merge"] .vue-flow__edge-path`,
    )
    .first()
    .evaluate((el) => getComputedStyle(el).opacity)
  expect(idleOpacity, 'the idle edge sits back at 0.45').toBe('0.45')
})

test('hovering an edge with a tooltip shows its card and leaves it', async ({ page }) => {
  // clause: GRAPH_CANVAS-16
  // clause: GRAPH_CANVAS-2
  // an SVG group of stroked paths has no area for Playwright's actionability
  // check; walk the edge's own path for a point that is on it and not
  // covered, then move the real pointer there. The showcase stacks every
  // story on one long page, and two later stories leave position:fixed
  // backdrops over it — the story also starts off-screen — so bring the
  // story into view and neutralise those backdrops before any pointer work.
  await page.locator(`${at('run-live')} [data-testid="graph-canvas"]`).scrollIntoViewIfNeeded()
  await page.evaluate(() => {
    // the showcase's overlays are more than the two backdrops — other
    // stories' labels and cards sit over the page too — so silence every
    // other story wholesale (pointer-events is inherited, so a story's
    // fixed backdrop goes with it)
    const edge = document.querySelector(
      '[data-testid="run-live"] [data-testid="graph-edge"][data-key="plan>code"]',
    )
    document.querySelectorAll('.showcase-stage').forEach((stage) => {
      if (!(stage as HTMLElement).contains(edge))
        (stage as HTMLElement).style.pointerEvents = 'none'
    })
  })
  const points = await page
    .locator(
      `${at('run-live')} [data-testid="graph-edge"][data-key="plan>code"] .vue-flow__edge-path`,
    )
    .first()
    .evaluate((el) => {
      const path = el as SVGPathElement
      const ctm = path.getScreenCTM()
      if (!ctm) return []
      const group = path.closest('[data-testid="graph-edge"]')
      const found: Array<{ x: number; y: number }> = []
      for (let f = 0.1; f <= 0.95; f += 0.05) {
        const at = path.getPointAtLength(path.getTotalLength() * f)
        const screen = new DOMPoint(at.x, at.y).matrixTransform(ctm)
        const hit = document.elementFromPoint(screen.x, screen.y)
        if (group && hit && group.contains(hit)) found.push({ x: screen.x, y: screen.y })
      }
      return found
    })
  expect(points.length, 'a hoverable point lies on the edge').toBeGreaterThan(0)
  await page.mouse.move(points[0].x, points[0].y)
  const tooltip = page.locator(`${at('run-live')} [data-testid="graph-edge-tooltip"]`)
  await expect(tooltip).toBeVisible()
  await expect(tooltip.locator('[data-testid="edge-tooltip-title"]')).toHaveText('stage')
  await page.mouse.move(10, 10)
  await expect(tooltip).toHaveCount(0)
})

test('the legend and the controls sit at the canvas bottom corners', async ({ page }) => {
  // clause: GRAPH_CANVAS-17
  // clause: GRAPH_CANVAS-1
  const canvas = page.locator(`${at('run-live')} [data-testid="graph-canvas"]`)
  const canvasBox = await canvas.boundingBox()
  const legend = page.locator(`${at('run-live')} [data-testid="graph-legend"]`)
  const legendBox = await legend.boundingBox()
  expect(legendBox?.y, 'the legend sits at the bottom').toBeGreaterThan(
    (canvasBox?.y ?? 0) + (canvasBox?.height ?? 0) / 2,
  )
  const controls = page.locator(`${at('run-live')} [data-testid="graph-controls"]`)
  const controlsBox = await controls.boundingBox()
  expect(controlsBox?.y, 'the controls sit at the bottom').toBeGreaterThan(
    (canvasBox?.y ?? 0) + (canvasBox?.height ?? 0) / 2,
  )
  await expect(controls.locator('[data-testid="graph-zoom-fit"]')).toContainText('%')
})
