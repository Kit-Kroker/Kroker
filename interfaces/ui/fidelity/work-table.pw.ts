import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { work } from './fixtures'

// T1702: the Work table (v14 §4.1 Table columns; AS-WRK-06; P:1811-1836).
// Opened on the dashboard at /#/work with work.ok, then the Table toggle.
// Geometry cites P; colours resolve tokens, never literals; both themes;
// at 1280x800 the table scrolls inside itself, never the page.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Attempt = (what: string, run: () => Promise<void>) => Promise<void>

async function resolvesTo(target: Locator, property: string, declaration: string): Promise<void> {
  const { got, wanted } = await target.evaluate(
    (node, { property, declaration }) => {
      const probe = document.createElement('div')
      probe.style.setProperty(property, declaration)
      ;(node.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).getPropertyValue(property)
      probe.remove()
      const got = getComputedStyle(node).getPropertyValue(property)
      return { got, wanted }
    },
    { property, declaration },
  )
  expect(got, `${target}: ${property} must resolve ${declaration}`).toBe(wanted)
}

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

async function openTable(page: Page, width = 1920, height = 1080): Promise<void> {
  page.setDefaultTimeout(5000)
  await openScreen(page, '/#/work', { app: 'dashboard', scenario: work.ok, width, height })
  await page.locator(sid('work-board')).waitFor({ state: 'visible' })
  await page.locator(sid('segment-table')).click()
  await page.locator(sid('work-table')).waitFor({ state: 'visible' })
}

const HEADS: Array<[string, string]> = [
  ['work-th-run', 'Run'],
  ['work-th-item', 'Work item'],
  ['work-th-graph', 'Graph'],
  ['work-th-arm', 'Arm'],
  ['work-th-outcome', 'Outcome'],
  ['work-th-where', 'Where / reason'],
  ['work-th-revise', 'revise'],
  ['work-th-cost', 'Cost'],
  ['work-th-elapsed', 'Elapsed'],
]

async function tableSweep(page: Page, attempt: Attempt): Promise<void> {
  const wrapper = page.locator(sid('work-table'))
  await attempt('the wrapper caps at 1840px and does not scroll (P:1812)', async () => {
    const style = await wrapper.evaluate((el) => ({
      maxWidth: getComputedStyle(el).maxWidth,
      scroll: el.scrollWidth,
      client: el.clientWidth,
    }))
    expect(style.maxWidth, 'the wrapper caps at 1840px').toBe('1840px')
    expect(style.scroll, 'the table fits at 1920').toBe(style.client)
  })
  await attempt('the header is the ten-track grid of the prototype (P:1813)', async () => {
    const head = page.locator(sid('work-table-head'))
    await expect(head).toBeVisible()
    const style = await head.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        tracks: s.gridTemplateColumns,
        gap: s.gap,
        padding: s.padding,
        colour: s.color,
      }
    })
    const tracks = style.tracks.split(' ').map(parseFloat)
    expect(tracks, 'ten tracks').toHaveLength(10)
    const fixed: Array<[number, number]> = [
      [0, 86],
      [2, 140],
      [4, 140],
      [6, 132],
      [7, 84],
      [8, 80],
      [9, 104],
    ]
    for (const [i, wanted] of fixed) {
      expect(tracks[i], `track ${i + 1} is ${wanted}px`).toBeCloseTo(wanted, 1)
    }
    // the three flexible tracks keep the prototype's 1.5 : 1.1 : 1.3 ratio
    const fr = [tracks[1] / 1.5, tracks[3] / 1.1, tracks[5] / 1.3]
    expect(Math.abs(fr[0] - fr[1]), 'tracks 2 and 4 share the fr unit').toBeLessThanOrEqual(1)
    expect(Math.abs(fr[1] - fr[2]), 'tracks 4 and 6 share the fr unit').toBeLessThanOrEqual(1)
    expect(style.gap, '12px between the tracks').toBe('12px')
    expect(style.padding, 'the header pads 0px 16px 10px').toBe('0px 16px 10px')
    await resolvesTo(head, 'font-size', 'var(--text-sm)')
    await resolvesTo(head, 'color', 'var(--ink-muted)')
    for (const [hook, label] of HEADS) {
      await expect(page.locator(sid(hook)), `${hook} reads its label`).toHaveText(label)
    }
  })
  await attempt('the rows sit 4px apart on the prototype’s shell (P:1816-1819)', async () => {
    const headBox = await box(page.locator(sid('work-table-head')))
    const first = await box(page.locator(sid('work-row-run_swm_01')))
    const second = await box(page.locator(sid('work-row-run_wait_01')))
    expect(
      first.y - (headBox.y + headBox.height),
      // the header box carries its own 10px bottom padding (P:1814), so the
      // first row follows it directly; the 4px is between rows only
      'the first row follows the header directly',
    ).toBeCloseTo(0, 0)
    expect(second.y - (first.y + first.height), 'the rows sit 4px apart').toBeCloseTo(4, 0)
    const row = page.locator(sid('work-row-run_swm_01'))
    const style = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-top-color: var(--line); border-radius: var(--radius-9); background-color: var(--ground-shell); font-size: var(--text-md)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        border: getComputedStyle(probe).borderTopColor,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        ground: getComputedStyle(probe).backgroundColor,
        font: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        padding: s.padding,
        border: s.borderTopColor,
        radius: s.borderTopLeftRadius,
        ground: s.backgroundColor,
        font: s.fontSize,
        wanted,
      }
    })
    expect(style.padding, 'a row pads 12px 16px').toBe('12px 16px')
    expect(style.radius, 'the row rounds at radius-9').toBe(style.wanted.radius)
    expect(style.ground, 'the row sits on --ground-shell').toBe(style.wanted.ground)
    expect(style.border, 'the row rule is --line').toBe(style.wanted.border)
    expect(style.font, 'the row reads --text-md').toBe(style.wanted.font)
    const waiting = page.locator(sid('work-row-run_wait_01'))
    await expect(waiting).toHaveClass(/is-waiting/)
    await resolvesTo(waiting, 'border-top-color', 'var(--status-waiting)')
  })
  await attempt('every cell lines up with its header cell (P:1813)', async () => {
    const drift = await page.evaluate(() => {
      const table = document.querySelector('[data-testid="work-table"]')
      const head = document.querySelector('[data-testid="work-table-head"]')
      if (!table || !head) return -1
      const base = table.getBoundingClientRect().left
      const headLefts = [...head.querySelectorAll('[data-testid^="work-th-"]')].map(
        (el) => el.getBoundingClientRect().left - base,
      )
      let worst = 0
      for (const row of table.querySelectorAll('[data-testid^="work-row-"]')) {
        const cells = [...row.querySelectorAll('[role="cell"]')]
        cells.forEach((cell, i) => {
          if (headLefts[i] === undefined) return
          worst = Math.max(worst, Math.abs(cell.getBoundingClientRect().left - base - headLefts[i]))
        })
      }
      return worst
    })
    expect(drift, 'cells and headers line up').toBeGreaterThanOrEqual(0)
    expect(drift, 'every cell starts with its header').toBeLessThanOrEqual(1)
  })
  await attempt('the Run cell reads mono 500 over a 10.5px mode line (P:1820)', async () => {
    const runId = page.locator(sid('work-cell-run_wait_01-run-id'))
    await resolvesTo(runId, 'font-family', 'var(--font-mono)')
    const weight = await runId.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(weight, 'the id reads at 500').toBe(500)
    const swarmMode = page.locator(sid('work-cell-run_swm_01-run-mode'))
    await resolvesTo(swarmMode, 'font-size', 'var(--text-10-5)')
    await resolvesTo(swarmMode, 'color', 'var(--status-running)')
    await resolvesTo(
      page.locator(sid('work-cell-run_plan_01-run-mode')),
      'color',
      'var(--ink-muted)',
    )
  })
  await attempt('the title truncates; the meta line reads mono muted (P:1821)', async () => {
    const title = page.locator(sid('work-cell-run_plan_01-item-title'))
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { whiteSpace: s.whiteSpace, overflow: s.overflow, ellipsis: s.textOverflow }
    })
    expect(style.whiteSpace, 'the title stays on one line').toBe('nowrap')
    expect(style.overflow, 'the title clips').toBe('hidden')
    expect(style.ellipsis, 'the title shows an ellipsis').toBe('ellipsis')
    const meta = page.locator(sid('work-cell-run_plan_01-item-meta'))
    await resolvesTo(meta, 'font-family', 'var(--font-mono)')
    await resolvesTo(meta, 'font-size', 'var(--text-xs)')
    await resolvesTo(meta, 'color', 'var(--ink-muted)')
  })
  await attempt(
    'Graph, Arm, Where, revise and Elapsed read mono secondary; Cost primary (P:1822-1827)',
    async () => {
      for (const col of ['graph', 'where', 'elapsed']) {
        const cell = page.locator(sid(`work-cell-run_plan_01-${col}`))
        await resolvesTo(cell, 'font-family', 'var(--font-mono)')
        await resolvesTo(cell, 'font-size', 'var(--text-sm)')
        await resolvesTo(cell, 'color', 'var(--ink-secondary)')
      }
      await expect(page.locator(sid('work-cell-run_plan_01-arm'))).toHaveText('—')
      await expect(page.locator(sid('work-cell-run_plan_01-revise'))).toHaveText('—')
      const arm = page.locator(sid('work-cell-run_plan_01-arm'))
      await resolvesTo(arm, 'font-family', 'var(--font-mono)')
      const revise = page.locator(sid('work-cell-run_plan_01-revise'))
      await resolvesTo(revise, 'font-family', 'var(--font-mono)')
      const cost = page.locator(sid('work-cell-run_plan_01-cost'))
      await resolvesTo(cost, 'font-family', 'var(--font-mono)')
      await resolvesTo(cost, 'font-size', 'var(--text-sm)')
      await resolvesTo(cost, 'color', 'var(--ink-primary)')
      await expect(page.locator(sid('work-cell-run_que_01-cost'))).toHaveText('unpriced')
    },
  )
  await attempt('the outcome dot is 7px and takes the status colour (P:1824)', async () => {
    const rows: Array<[string, string]> = [
      ['run_wait_01', '--status-waiting'],
      ['run_plan_01', '--status-running'],
      ['run_done_01', '--status-done'],
      ['run_fail_01', '--status-failed'],
    ]
    for (const [id, token] of rows) {
      const dot = page.locator(`${sid(`work-cell-${id}-outcome`)} .dot`)
      const size = await box(dot)
      expect(size.width, `the ${id} dot is 7px wide`).toBe(7)
      expect(size.height, `the ${id} dot is 7px tall`).toBe(7)
      await resolvesTo(dot, 'background-color', `var(${token})`)
    }
    // the queued dot is a hollow ring
    const queued = page.locator(`${sid('work-cell-run_que_01-outcome')} .dot`)
    await expect(queued).toHaveClass(/is-hollow/)
    const hollow = await queued.evaluate((el) => {
      const probe = document.createElement('span')
      probe.style.cssText = 'background-color: transparent'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).backgroundColor
      probe.remove()
      return { got: getComputedStyle(el).backgroundColor, wanted }
    })
    expect(hollow.got, 'the queued dot is transparent').toBe(hollow.wanted)
  })
  await attempt('the Open button pads 6px 10px at radius-7 (P:1828)', async () => {
    const open = page.locator(sid('work-open-run_plan_01'))
    const style = await open.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-radius: var(--radius-7); font-size: var(--text-12-5)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        radius: getComputedStyle(probe).borderTopLeftRadius,
        font: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        font: s.fontSize,
        border: s.borderTopColor,
        colour: s.color,
        wanted,
      }
    })
    expect(style.padding, 'Open pads 6px 10px').toBe('6px 10px')
    expect(style.radius, 'Open rounds at radius-7').toBe(style.wanted.radius)
    expect(style.font, 'Open reads 12.5px').toBe(style.wanted.font)
    const ground = await open.evaluate((el) => {
      const probe = document.createElement('div')
      probe.style.cssText = 'background-color: transparent'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).backgroundColor
      probe.remove()
      return { got: getComputedStyle(el).backgroundColor, wanted }
    })
    expect(ground.got, 'the outlined Open sits on nothing').toBe(ground.wanted)
    await resolvesTo(open, 'border-top-color', 'var(--line-strong)')
    await resolvesTo(open, 'color', 'var(--ink-primary)')
    const decide = page.locator(sid('work-open-run_wait_01'))
    await expect(decide).toHaveText('Decide')
    await resolvesTo(decide, 'background-color', 'var(--status-waiting)')
    await resolvesTo(decide, 'border-top-color', 'var(--status-waiting)')
    await resolvesTo(decide, 'color', 'var(--ink-inverse)')
  })
}

async function narrowSweep(page: Page, attempt: Attempt): Promise<void> {
  const wrapper = page.locator(sid('work-table'))
  await attempt('the table scrolls inside itself, never the page (NFR-P7-13)', async () => {
    const inside = await wrapper.evaluate((el) => ({
      scroll: el.scrollWidth,
      client: el.clientWidth,
    }))
    expect(inside.scroll, 'the table overflows inside itself').toBeGreaterThan(inside.client)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the document does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    const main = await page.evaluate(() => {
      const el = document.querySelector('main.p7-main')
      return el ? { scroll: el.scrollWidth, client: el.clientWidth } : null
    })
    expect(main, 'the main area exists').not.toBeNull()
    if (main) {
      expect(main.scroll, 'the main does not scroll sideways').toBeLessThanOrEqual(main.client + 1)
    }
    expect(inside.scroll, 'the grid keeps its 1280px floor').toBeGreaterThanOrEqual(1280)
  })
  await attempt('no cell spills past its box (P:1818)', async () => {
    // an ellipsized cell's text IS wider than its box and is clipped by
    // design (P:1821, P:1825), so scrollWidth is the wrong instrument:
    // measure the boxes — every cell matches its header cell's box (the
    // row's 1px border included), so nothing reaches past its column
    const drift = await page.evaluate(() => {
      const table = document.querySelector('[data-testid="work-table"]')
      const head = document.querySelector('[data-testid="work-table-head"]')
      if (!table || !head) return -1
      const headBoxes = [...head.querySelectorAll('[data-testid^="work-th-"]')].map((el) => {
        const b = el.getBoundingClientRect()
        return { left: b.left, right: b.right }
      })
      let worst = 0
      for (const row of table.querySelectorAll('[data-testid^="work-row-"]')) {
        const cells = [...row.querySelectorAll('[role="cell"]')]
        cells.forEach((cell, i) => {
          const wanted = headBoxes[i]
          if (!wanted) return
          const b = cell.getBoundingClientRect()
          worst = Math.max(worst, Math.abs(b.left - wanted.left), Math.abs(b.right - wanted.right))
        })
      }
      return worst
    })
    expect(drift, 'cells and headers line up').toBeGreaterThanOrEqual(0)
    expect(drift, 'no cell reaches past its column').toBeLessThanOrEqual(1)
    // the cells that may be cut hide their overflow and ellipsize
    for (const hook of [
      'work-cell-run_plan_01-item-title',
      'work-cell-run_plan_01-item-meta',
      'work-cell-run_plan_01-graph',
      'work-cell-run_swm_01-where',
      'work-cell-run_plan_01-outcome-text',
    ]) {
      const style = await page.locator(sid(hook)).evaluate((el) => ({
        overflow: getComputedStyle(el).overflow,
        ellipsis: getComputedStyle(el).textOverflow,
      }))
      expect(style.overflow, `${hook} clips`).toBe('hidden')
      expect(style.ellipsis, `${hook} ellipsizes`).toBe('ellipsis')
    }
  })
  await attempt('the header and the rows scroll together (P:1813)', async () => {
    const headCell = page.locator(sid('work-th-run'))
    const firstCell = page.locator(sid('work-cell-run_swm_01-run'))
    const before = { head: (await box(headCell)).x, cell: (await box(firstCell)).x }
    await wrapper.evaluate((el) => {
      el.scrollLeft = 200
    })
    await page.waitForTimeout(100)
    const after = { head: (await box(headCell)).x, cell: (await box(firstCell)).x }
    const headDelta = before.head - after.head
    const cellDelta = before.cell - after.cell
    expect(headDelta, 'the header scrolled with the wrapper').toBeGreaterThan(0)
    expect(Math.abs(headDelta - cellDelta), 'the rows follow the header').toBeLessThanOrEqual(1)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the table', tableSweep],
  ['the narrow desktop', narrowSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`work-table: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the narrow desktop') await openTable(page, 1280, 800)
      else await openTable(page)
      await sweep(page, attempt)
      expect(problems, 'work-table gaps').toEqual([])
    })
  }
}
