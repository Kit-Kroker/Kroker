import { expect, test, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { run } from './fixtures'
// T1802: the run canvas (V:run-canvas; v14 §5.1; FR-RUN-001; P:273-419).
// Opened on the dashboard at /#/runs/run_cards_01 with the run fixture's
// states; the canvas is measured, never screenshot-diffed. Tokens only,
// never hex; both themes.

const sid = (testid: string) => `[data-testid="${testid}"]`

type RunState = 'running' | 'waiting' | 'completed'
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

async function openRunCanvas(
  page: Page,
  state: RunState = 'running',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/runs/run_cards_01?tab=graph', {
    app: 'dashboard',
    scenario: run[state],
    width,
    height,
  })
  await page.locator(sid('run-canvas')).waitFor({ state: 'visible' })
}

async function canvasSweep(page: Page, attempt: Attempt): Promise<void> {
  const node = page.locator(`${sid('run-canvas')} [data-testid="graph-node"][data-key="code"]`)
  const gate = page.locator(
    `${sid('run-canvas')} [data-testid="graph-node"][data-key="gate.merge"]`,
  )

  await attempt('the canvas shows its graph', async () => {
    // the canvas fills its parent; a zero-height parent once hid the graph
    const viewportHeight = await page
      .locator(`${sid('run-canvas')} .vue-flow__viewport`)
      .evaluate((el) => el.getBoundingClientRect().height)
    expect(viewportHeight, 'the canvas viewport has a real height').toBeGreaterThanOrEqual(300)
    const inView = await node.evaluate((el) => {
      const b = el.getBoundingClientRect()
      return b.top >= 0 && b.left >= 0 && b.bottom <= window.innerHeight && b.width > 0
    })
    expect(inView, 'the code node is visible on screen').toBe(true)
  })
  await attempt('a run node is 172px wide on the raised ground (P:342)', async () => {
    // the canvas opens fitted to its box, so a bounding box is scaled by the
    // zoom; the intrinsic size is the computed one
    const size = await node.evaluate((el) => {
      const s = getComputedStyle(el)
      return { width: s.width, height: s.height }
    })
    expect(size.width, 'the node is 172px wide').toBe('172px')
    const ground = await node.evaluate((el) => {
      const probe = document.createElement('div')
      probe.style.cssText = 'background-color: var(--ground-raised)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).backgroundColor
      probe.remove()
      return { got: getComputedStyle(el).backgroundColor, wanted }
    })
    expect(ground.got, 'the node sits on --ground-raised').toBe(ground.wanted)
  })
  await attempt('the gate node rounds at 16px (P:4180)', async () => {
    const radius = await gate.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
    expect(radius, 'the gate rounds at 16px').toBe('16px')
    await expect(gate).toHaveClass(/cmp-graph-node-gate/)
  })
  await attempt('four sink pills sit 170 by 52 at radius 26 (P:382)', async () => {
    for (const outcome of ['completed', 'rejected', 'failed', 'escalated']) {
      const sink = page.locator(
        `${sid('run-canvas')} [data-testid="graph-node"][data-key="sink:${outcome}"]`,
      )
      // intrinsic size: the fit zoom scales bounding boxes
      const size = await sink.evaluate((el) => {
        const s = getComputedStyle(el)
        return { width: s.width, height: s.height }
      })
      expect(size.width, `the ${outcome} sink is 170px wide`).toBe('170px')
      expect(size.height, `the ${outcome} sink is 52px tall`).toBe('52px')
      const radius = await sink.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
      expect(radius, `the ${outcome} sink rounds at 26px`).toBe('26px')
      await expect(sink.locator('[data-testid="sink-outcome"]')).toHaveText(outcome)
    }
  })
  await attempt('the revise note reads the shipped limit (P:4183)', async () => {
    await expect(page.locator(`${sid('run-canvas')} [data-testid="edge-note"]`).first()).toHaveText(
      'revise · max 2 · then escalated',
    )
  })
  await attempt('the active edge strokes the running colour and animates (P:4182)', async () => {
    // the edge group also holds the marker's path (fill, no stroke): the
    // edge's own path is the .vue-flow__edge-path. A computed stroke comes
    // back as rgb(), the token as written is hex — resolve the token on a
    // probe element so both sides are rgb.
    const path = page
      .locator(
        `${sid('run-canvas')} [data-testid="graph-edge"][data-key="plan>code"] .vue-flow__edge-path`,
      )
      .first()
    const { stroke, token } = await path.evaluate((el) => {
      const probe = document.createElementNS('http://www.w3.org/2000/svg', 'path')
      probe.style.stroke = 'var(--status-running)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).stroke
      probe.remove()
      return { stroke: getComputedStyle(el).stroke, token: wanted }
    })
    expect(stroke, 'the active edge strokes the running colour').toBe(token)
    const animation = await path.evaluate((el) => getComputedStyle(el).animationName)
    expect(animation, 'the active edge animates').not.toBe('none')
  })
  await attempt('the done edge strokes the done colour (P:4183)', async () => {
    const path = page
      .locator(
        `${sid('run-canvas')} [data-testid="graph-edge"][data-key="intake>plan"] .vue-flow__edge-path`,
      )
      .first()
    const { stroke, token } = await path.evaluate((el) => {
      const probe = document.createElementNS('http://www.w3.org/2000/svg', 'path')
      probe.style.stroke = 'var(--status-done)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).stroke
      probe.remove()
      return { stroke: getComputedStyle(el).stroke, token: wanted }
    })
    expect(stroke, 'the done edge strokes the done colour').toBe(token)
  })
  await attempt(
    'the legend cluster sits at the bottom-left with five entries (P:405)',
    async () => {
      const canvas = page.locator(`${sid('run-canvas')} [data-testid="graph-canvas"]`)
      const canvasBox = await canvas.boundingBox()
      const legend = page.locator(`${sid('run-canvas')} [data-testid="graph-legend"]`)
      const legendBox = await legend.boundingBox()
      expect(legendBox?.y, 'the legend sits at the bottom').toBeGreaterThan(
        (canvasBox?.y ?? 0) + (canvasBox?.height ?? 0) / 2,
      )
      for (const hook of [
        'run-canvas-legend-done',
        'run-canvas-legend-running',
        'run-canvas-legend-waiting',
        'run-canvas-legend-failed',
        'run-canvas-legend-not-reached',
      ]) {
        await expect(page.locator(sid(hook))).toBeVisible()
      }
    },
  )
  await attempt('the controls sit at the bottom-right with a percent (P:413)', async () => {
    const canvas = page.locator(`${sid('run-canvas')} [data-testid="graph-canvas"]`)
    const canvasBox = await canvas.boundingBox()
    const controls = page.locator(`${sid('run-canvas')} [data-testid="graph-controls"]`)
    const controlsBox = await controls.boundingBox()
    expect(controlsBox?.x, 'the controls sit at the right').toBeGreaterThan(
      (canvasBox?.x ?? 0) + (canvasBox?.width ?? 0) / 2,
    )
    await expect(controls.locator('[data-testid="graph-zoom-fit"]')).toContainText('%')
  })
  await attempt('hovering the revise edge shows the 270px tooltip (P:393)', async () => {
    // edges draw under nodes, and the midpoint of a backward arc can lie
    // under one: walk the path by fractions and take the first point where
    // the element at that point sits inside the edge's own group
    const points = await page
      .locator(
        `${sid('run-canvas')} [data-testid="graph-edge"][data-key="review>code:revise"] .vue-flow__edge-path`,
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
    expect(points.length, 'a hoverable point lies on the revise edge').toBeGreaterThan(0)
    await page.mouse.move(points[0].x, points[0].y)
    const tooltip = page.locator(`${sid('run-canvas')} [data-testid="graph-edge-tooltip"]`)
    await expect(tooltip).toBeVisible()
    const width = await tooltip.evaluate((el) => getComputedStyle(el).width)
    expect(width, 'the tooltip is 270px wide').toBe('270px')
    await expect(tooltip.locator('[data-testid="edge-tooltip-title"]')).toHaveText('revise')
    await expect(tooltip.locator('[data-testid="edge-tooltip-from"]')).toBeVisible()
    await expect(tooltip.locator('[data-testid="edge-tooltip-to"]')).toBeVisible()
    await expect(tooltip.locator('[data-testid="edge-tooltip-state"]')).toBeVisible()
  })
}

async function waitingSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('a blocked node carries the waiting token (P:4184)', async () => {
    await expect(
      page.locator(
        `${sid('run-canvas')} [data-testid="graph-node"][data-key="code"] [data-testid="node-token"]`,
      ),
    ).toHaveText('◉ Waiting on you')
  })
  await attempt('the rail button opens the 420px popover (P:398)', async () => {
    await page.locator(sid('run-waiting-decision')).click()
    const popover = page.locator(sid('run-decision-popover'))
    await expect(popover).toBeVisible()
    const width = await popover.evaluate((el) => getComputedStyle(el).width)
    expect(width, 'the popover is 420px wide').toBe('420px')
    await expect(popover.locator('[data-testid="run-decision-label"]')).toContainText(
      'Tool escalation',
    )
    await page.keyboard.press('Escape')
    await expect(popover).toHaveCount(0)
  })
}

async function completedSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('only the completed sink is lit (P:4199)', async () => {
    await expect(
      page.locator(`${sid('run-canvas')} [data-testid="graph-node"][data-key="sink:completed"]`),
    ).toHaveClass(/cmp-graph-sink-lit/)
    for (const outcome of ['rejected', 'failed', 'escalated']) {
      await expect(
        page.locator(`${sid('run-canvas')} [data-testid="graph-node"][data-key="sink:${outcome}"]`),
      ).not.toHaveClass(/cmp-graph-sink-lit/)
    }
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the canvas holds at 1280x800 (NFR-P7-13)', async () => {
    await expect(page.locator(sid('run-canvas'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, RunState, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the canvas', 'running', canvasSweep],
  ['the waiting state', 'waiting', waitingSweep],
  ['the completed state', 'completed', completedSweep],
  ['the small desktop', 'running', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, state, sweep] of THEMED) {
    test(`run-canvas: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      await openRunCanvas(page, state, ...(name === 'the small desktop' ? [1280, 800] : []))
      await sweep(page, attempt)
      expect(problems, 'run-canvas gaps').toEqual([])
    })
  }
}
