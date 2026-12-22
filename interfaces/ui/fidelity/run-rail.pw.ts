import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { run } from './fixtures'

// T1801: the run frame and its rail (v14 §5.1; FR-RUN-001). Opened on the
// dashboard at /#/runs/run_cards_01 with the run fixture's three states.
// Geometry cites P (the page bar P:98-147, the rail P:150-172 and P:220-222,
// the canvas top bar P:273-279, the 40px/56px bars of P:97 and P:274).
// Tokens only, never hex; both themes.

const sid = (testid: string) => `[data-testid="${testid}"]`

type RunState = 'running' | 'waiting' | 'completed'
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

async function openRunFrame(
  page: Page,
  state: RunState = 'running',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  await openScreen(page, '/#/runs/run_cards_01', {
    app: 'dashboard',
    scenario: run[state],
    width,
    height,
  })
  await page.locator(sid('run-header')).waitFor({ state: 'visible' })
  await page.locator(sid('run-rail')).waitFor({ state: 'visible' })
}

async function frameSweep(page: Page, attempt: Attempt): Promise<void> {
  const bar = page.locator(sid('run-header'))
  const rail = page.locator(sid('run-rail'))

  await attempt('the page bar is the 52px shell of P:97', async () => {
    const barBox = await box(bar)
    expect(barBox.height, 'the bar is 52px tall').toBe(52)
    await resolvesTo(bar, 'background-color', 'var(--ground-shell)')
    await resolvesTo(bar, 'border-bottom-color', 'var(--line)')
    const widths = await bar.evaluate((el) => ({
      border: getComputedStyle(el).borderBottomWidth,
      padding: getComputedStyle(el).padding,
    }))
    expect(widths.border, 'a 1px rule under the bar').toBe('1px')
    expect(widths.padding, 'the bar pads 0 20px').toBe('0px 20px')
    const work = page.locator(sid('run-back'))
    await expect(work).toHaveText('Work')
    await resolvesTo(work, 'color', 'var(--ink-secondary)')
    await resolvesTo(work, 'font-size', '14px')
    const id = page.locator(sid('run-id'))
    await resolvesTo(id, 'font-family', 'var(--font-mono)')
    await resolvesTo(id, 'font-size', '14px')
    const idWeight = await id.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(idWeight, 'the id reads at 600').toBe(600)
    await resolvesTo(page.locator(sid('run-title')), 'font-size', '14px')
    const state = page.locator(sid('run-state'))
    await resolvesTo(state, 'font-size', 'var(--text-md)')
    await resolvesTo(state, 'color', 'var(--status-running)')
  })
  await attempt('the tabs and the mode switch keep the DS segmented look (P:117-127)', async () => {
    const tabs = page
      .locator(sid('segment-graph'))
      .locator('xpath=ancestor::div[contains(@class,"cmp-segmented-control")]')
    await resolvesTo(tabs, 'border-radius', 'var(--radius-9)')
    await resolvesTo(tabs, 'background-color', 'var(--ground-raised)')
    const observe = page.locator(sid('segment-observe'))
    await expect(observe).toBeVisible()
    await expect(observe).toHaveAttribute('aria-checked', 'true')
  })
  await attempt('the Chat button and its key hint hold (P:131)', async () => {
    const chat = page.locator(sid('run-chat'))
    const chatBox = await box(chat)
    expect(chatBox.height, 'the Chat button is 32px tall').toBe(32)
    const style = await chat.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius, weight: Number(s.fontWeight) }
    })
    expect(style.padding, 'the button pads 0 12px').toBe('0px 12px')
    expect(style.radius, 'the button rounds at 7px').toBe('7px')
    await resolvesTo(chat, 'border-top-color', 'var(--line-strong)')
    await resolvesTo(chat, 'font-size', 'var(--text-md)')
    expect(style.weight, 'the button reads at 500').toBe(500)
    const key = page.locator(sid('run-chat-key'))
    await resolvesTo(key, 'font-family', 'var(--font-mono)')
    await resolvesTo(key, 'font-size', 'var(--text-xs)')
    await resolvesTo(key, 'color', 'var(--ink-muted)')
  })
  await attempt('the main top bar is the 56px canvas bar of P:274', async () => {
    const name = page.locator(sid('run-graph-name'))
    const barStyle = await name.evaluate((el) => {
      const barEl = (el.parentElement ?? el) as HTMLElement
      const s = getComputedStyle(barEl)
      const probe = document.createElement('div')
      probe.style.cssText =
        'background-color: var(--ground-canvas); border-bottom-color: var(--line)'
      ;(barEl.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        ground: getComputedStyle(probe).backgroundColor,
        border: getComputedStyle(probe).borderBottomColor,
      }
      probe.remove()
      return {
        height: barEl.getBoundingClientRect().height,
        ground: s.backgroundColor,
        border: s.borderBottomColor,
        padding: s.padding,
        wanted,
      }
    })
    expect(barStyle.height, 'the top bar is 56px tall').toBe(56)
    expect(barStyle.ground, 'the bar sits on --ground-canvas').toBe(barStyle.wanted.ground)
    expect(barStyle.border, 'the bar rule is --line').toBe(barStyle.wanted.border)
    expect(barStyle.padding, 'the bar pads 0 18px').toBe('0px 18px')
    await resolvesTo(name, 'font-family', 'var(--font-mono)')
    await resolvesTo(name, 'font-size', 'var(--text-xl)')
    const nameWeight = await name.evaluate((el) => Number(getComputedStyle(el).fontWeight))
    expect(nameWeight, 'the graph name reads at 600').toBe(600)
    await expect(name).toHaveText('standard')
    const pinned = page.locator(sid('run-pinned'))
    await expect(pinned).toContainText('pinned · 3f7a1c9')
    const pinnedStyle = await pinned.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(pinnedStyle.padding, 'the chip pads 3px 8px').toBe('3px 8px')
    expect(pinnedStyle.radius, 'the chip rounds at 6px').toBe('6px')
    await resolvesTo(pinned, 'border-top-color', 'var(--line)')
    await resolvesTo(pinned, 'font-family', 'var(--font-mono)')
    await resolvesTo(pinned, 'font-size', 'var(--text-11-5)')
    await resolvesTo(pinned, 'color', 'var(--ink-muted)')
    const note = page.locator(sid('run-readonly'))
    await expect(note).toHaveText('read-only in Observe')
    await resolvesTo(note, 'font-size', '12.5px')
    await resolvesTo(note, 'color', 'var(--ink-muted)')
  })
  await attempt('the rail is the 264px column of P:151', async () => {
    const railBox = await box(rail)
    expect(railBox.width, 'the rail is 264px wide').toBe(264)
    await resolvesTo(rail, 'background-color', 'var(--ground-shell)')
    const widths = await rail.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-right-color: var(--line)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).borderRightColor
      probe.remove()
      return { right: s.borderRightWidth, colour: s.borderRightColor, wanted }
    })
    expect(widths.right, 'a 1px rule on the rail').toBe('1px')
    expect(widths.colour, 'the rail rule is --line').toBe(widths.wanted)
  })
  await attempt('the rail top block pads 16px 16px 14px, rows 12px apart (P:153)', async () => {
    const top = rail.locator('> div').first()
    const style = await top.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-bottom-color: var(--line)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).borderBottomColor
      probe.remove()
      return { padding: s.padding, gap: s.gap, border: s.borderBottomColor, wanted }
    })
    expect(style.padding, 'the top block pads 16px 16px 14px').toBe('16px 16px 14px')
    expect(style.gap, '12px between the rows').toBe('12px')
    expect(style.border, 'a rule under the block').toBe(style.wanted)
  })
  await attempt('the state pill and the progress text hold (P:156-158)', async () => {
    const pill = page.locator(sid('run-rail-state'))
    const style = await pill.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius, weight: Number(s.fontWeight) }
    })
    expect(style.padding, 'the pill pads 3px 9px').toBe('3px 9px')
    expect(style.radius, 'the pill rounds at 12px').toBe('12px')
    await resolvesTo(pill, 'background-color', 'var(--status-running-tint)')
    await resolvesTo(pill, 'color', 'var(--status-running)')
    await resolvesTo(pill, 'font-size', 'var(--text-sm)')
    expect(style.weight, 'the pill reads at 600').toBe(600)
    await expect(pill).toHaveText('Running')
    const dot = pill.locator('.dot')
    const dotBox = await box(dot)
    expect(dotBox.width, 'the dot is 7px wide').toBe(7)
    expect(dotBox.height, 'the dot is 7px tall').toBe(7)
    const progress = page.locator(sid('run-rail-progress'))
    await expect(progress).toHaveText('2 of 7 nodes')
    await resolvesTo(progress, 'font-family', 'var(--font-mono)')
    await resolvesTo(progress, 'font-size', 'var(--text-sm)')
    await resolvesTo(progress, 'color', 'var(--ink-muted)')
  })
  await attempt('the progress bar is 4px and its fill is 2 of 7 (P:159)', async () => {
    const barEl = page.locator(sid('run-rail-bar'))
    const barBox = await box(barEl)
    expect(barBox.height, 'the bar is 4px tall').toBe(4)
    expect(barBox.width, 'the bar has its width').toBeGreaterThan(0)
    await resolvesTo(barEl, 'border-radius', '2px')
    await resolvesTo(barEl, 'background-color', 'var(--ground-raised)')
    const fill = barEl.locator('> div').first()
    await resolvesTo(fill, 'background-color', 'var(--status-done)')
    const fillBox = await box(fill)
    const wanted = (barBox.width * 2) / 7
    expect(Math.abs(fillBox.width - wanted), 'the fill spans 2 of 7').toBeLessThanOrEqual(1)
  })
  await attempt('the tiles sit in two equal columns (P:161-163)', async () => {
    const grid = page.locator(sid('run-rail-tiles'))
    const tiles = grid.locator('> div')
    await expect(tiles).toHaveCount(2)
    const spendTile = tiles.nth(0)
    const elapsedTile = tiles.nth(1)
    const spendBox = await box(spendTile)
    const elapsedBox = await box(elapsedTile)
    expect(Math.abs(spendBox.width - elapsedBox.width), 'equal columns').toBeLessThanOrEqual(1)
    expect(elapsedBox.x - (spendBox.x + spendBox.width), '8px between the tiles').toBeCloseTo(8, 0)
    for (const tile of [spendTile, elapsedTile]) {
      const style = await tile.evaluate((el) => getComputedStyle(el).padding)
      expect(style, 'a tile pads 9px 11px').toBe('9px 11px')
      await resolvesTo(tile, 'border-radius', '9px')
      await resolvesTo(tile, 'background-color', 'var(--ground-canvas)')
      await resolvesTo(tile, 'border-top-color', 'var(--line)')
      const labelEl = tile.locator('> div').first()
      await resolvesTo(labelEl, 'font-size', 'var(--text-xs)')
      await resolvesTo(labelEl, 'color', 'var(--ink-muted)')
      const value = tile.locator('> div').nth(1)
      await resolvesTo(value, 'font-family', 'var(--font-mono)')
      await resolvesTo(value, 'font-size', 'var(--text-xl)')
      const valueWeight = await value.evaluate((el) => Number(getComputedStyle(el).fontWeight))
      expect(valueWeight, 'the value reads at 600').toBe(600)
    }
    // the value hooks keep the texts
    await expect(page.locator(sid('run-rail-spend'))).toContainText('$4.12')
    await expect(page.locator(sid('run-rail-elapsed'))).toContainText('2h 30m')
  })
  await attempt('the chips read key 52px, gap 8px (P:165-170)', async () => {
    const list = page.locator(sid('run-rail-chips'))
    const chips = list.locator('> div')
    await expect(chips).toHaveCount(2)
    for (const [n, key] of [
      [0, 'graph'],
      [1, 'budget'],
    ] as const) {
      const chip = chips.nth(n)
      const style = await chip.evaluate((el) => {
        const s = getComputedStyle(el)
        return { columns: s.gridTemplateColumns, gap: s.gap }
      })
      const firstTrack = parseFloat(style.columns.split(' ')[0] ?? '0')
      expect(firstTrack, 'the key column is 52px').toBeCloseTo(52, 0)
      expect(style.gap, '8px between key and value').toBe('8px')
      await resolvesTo(chip, 'font-size', 'var(--text-sm)')
      const keyEl = chip.locator('> span').first()
      await expect(keyEl).toHaveText(key)
      await resolvesTo(keyEl, 'color', 'var(--ink-muted)')
      const valueEl = chip.locator('> span').nth(1)
      await resolvesTo(valueEl, 'font-family', 'var(--font-mono)')
      await resolvesTo(valueEl, 'color', 'var(--ink-secondary)')
    }
    // the value hooks keep the texts
    await expect(page.locator(sid('run-rail-graph'))).toHaveText('standard · chain')
    await expect(page.locator(sid('run-rail-budget'))).toHaveText('$20')
  })
  await attempt('the legend lists the six outcomes in their tones (P:172)', async () => {
    const legend: Array<[string, string]> = [
      ['run-legend-completed', 'var(--status-done)'],
      ['run-legend-running', 'var(--status-running)'],
      ['run-legend-queued', 'var(--ink-muted)'],
      ['run-legend-escalated', 'var(--status-waiting)'],
      ['run-legend-failed', 'var(--status-failed)'],
      ['run-legend-rejected', 'var(--status-failed)'],
    ]
    const items = page.locator('[data-testid^="run-legend-"]')
    await expect(items).toHaveCount(6)
    for (const [hook, token] of legend) {
      const item = page.locator(sid(hook))
      await resolvesTo(item, 'color', token)
    }
  })
  await attempt('no waiting button while the run runs (P:220)', async () => {
    await expect(page.locator(sid('run-waiting-decision'))).toHaveCount(0)
  })
}

async function waitingSweep(page: Page, attempt: Attempt): Promise<void> {
  const pill = page.locator(sid('run-rail-state'))
  await attempt('the waiting pill reads Waiting on you in the waiting tint (P:156)', async () => {
    await expect(pill).toHaveText('Waiting on you')
    await resolvesTo(pill, 'background-color', 'var(--status-waiting-tint)')
    await resolvesTo(pill, 'color', 'var(--status-waiting)')
  })
  await attempt('the header state reads the waiting colour', async () => {
    await resolvesTo(page.locator(sid('run-state')), 'color', 'var(--status-waiting)')
  })
  await attempt('the tiles and the chip read the open wire', async () => {
    await expect(page.locator(sid('run-rail-spend'))).toContainText('unpriced')
    await expect(page.locator(sid('run-rail-budget'))).toContainText('no limit')
  })
  await attempt('the waiting button reads the sentence and holds (P:220-222)', async () => {
    const waiting = page.locator(sid('run-waiting-decision'))
    await expect(waiting).toHaveText('◉ Waiting on you · Tool escalation · code · T-04')
    const style = await waiting.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius, weight: Number(s.fontWeight) }
    })
    expect(style.padding, 'the button pads 10px 12px').toBe('10px 12px')
    expect(style.radius, 'the button rounds at 9px').toBe('9px')
    await resolvesTo(waiting, 'border-top-color', 'var(--status-waiting)')
    await resolvesTo(waiting, 'background-color', 'var(--status-waiting-tint)')
    await resolvesTo(waiting, 'color', 'var(--status-waiting)')
    await resolvesTo(waiting, 'font-size', 'var(--text-md)')
    expect(style.weight, 'the button reads at 500').toBe(500)
  })
  await attempt(
    'the rail button opens the popover over the canvas; the inline card stays',
    async () => {
      // since T1802 the button opens the pending-decision popover instead of
      // scrolling to the inline card, so the page holds two cards
      const canvasTop = await page.locator(sid('run-canvas')).evaluate((el) => {
        el.scrollIntoView({ block: 'nearest' })
        return el.getBoundingClientRect().top
      })
      await page.locator(sid('run-waiting-decision')).click()
      const popoverCard = page.locator(sid('run-decision-popover')).getByTestId('p7-decision-card')
      await expect(popoverCard).toBeVisible()
      await expect(popoverCard).toContainText('Tool escalation on code')
      // the inline section keeps its own card: count it by its container,
      // never by the bare card locator
      const inlineCards = page.locator(sid('run-inline-decisions')).getByTestId('p7-decision-card')
      await expect(inlineCards).toHaveCount(1)
      // nothing scrolls: the canvas sits where it did before the press
      const after = await page
        .locator(sid('run-canvas'))
        .evaluate((el) => el.getBoundingClientRect().top)
      expect(Math.abs(after - canvasTop), 'the page does not jump').toBeLessThanOrEqual(1)
    },
  )
}

async function completedSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the completed pill and the full bar (P:156-159)', async () => {
    const pill = page.locator(sid('run-rail-state'))
    await expect(pill).toHaveText('Completed')
    await resolvesTo(pill, 'background-color', 'var(--status-done-tint)')
    await resolvesTo(pill, 'color', 'var(--status-done)')
    const progress = page.locator(sid('run-rail-progress'))
    await expect(progress).toHaveText('7 of 7 nodes')
    const barEl = page.locator(sid('run-rail-bar'))
    const barBox = await box(barEl)
    const fill = barEl.locator('> div').first()
    const fillBox = await box(fill)
    expect(Math.abs(fillBox.width - barBox.width), 'the bar is full').toBeLessThanOrEqual(1)
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the frame holds at 1280x800 (NFR-P7-13)', async () => {
    const barBox = await box(page.locator(sid('run-header')))
    expect(barBox.height, 'the bar is still 52px tall').toBe(52)
    const railBox = await box(page.locator(sid('run-rail')))
    expect(railBox.width, 'the rail is still 264px wide').toBe(264)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, RunState, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the frame', 'running', frameSweep],
  ['the waiting state', 'waiting', waitingSweep],
  ['the completed state', 'completed', completedSweep],
  ['the small desktop', 'running', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, state, sweep] of THEMED) {
    test(`run-rail: ${name} holds in the ${theme} theme`, async ({ page }) => {
      // eleven attempts at a 5 s bound each need more than the 30 s default
      if (name !== 'the small desktop') test.setTimeout(90_000)
      const { attempt, problems } = collector()
      await openRunFrame(page, state, ...(name === 'the small desktop' ? [1280, 800] : []))
      await sweep(page, attempt)
      expect(problems, 'run-rail gaps').toEqual([])
    })
  }
}
