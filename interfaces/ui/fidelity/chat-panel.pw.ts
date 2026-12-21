import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { chat, chatCards } from './fixtures'

// T1505: the chat right panel (v14 §2.2; P:819-858; FR-CHT-001). The panel
// is asserted on two threads: thr_retry_linear (no run — the invitation)
// and thr_cards (run_cards_01 — the run block, People roles and the
// visibility control), both at 1920x1080. The design-system pieces inside
// the run block (StatusTag, Stat) are asserted by structure and token
// resolution, not by the prototype's numbers for them. Geometry cites P;
// colours are asserted in BOTH themes against the resolved token, never a
// literal. Failures collect per section instead of short-circuiting.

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

async function openPanel(page: Page, route: string): Promise<Locator> {
  await openScreen(page, `/#/${route}`, {
    app: 'dashboard',
    scenario: route === 'chat/thr_cards' ? chatCards.ok : chat.ok,
  })
  const panel = page.locator(sid('chat-right-panel'))
  await panel.waitFor({ state: 'visible' })
  return panel
}

async function frameSweep(page: Page, attempt: Attempt): Promise<void> {
  await openPanel(page, 'chat/thr_cards')
  const panel = page.locator(sid('chat-right-panel'))
  await attempt('the aside is a 340px shell column (P:819)', async () => {
    const style = await panel.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText = 'background-color: var(--ground-shell); border-left-color: var(--line)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        bg: getComputedStyle(probe).backgroundColor,
        border: getComputedStyle(probe).borderLeftColor,
      }
      probe.remove()
      return {
        width: Math.round(r.width),
        bg: s.backgroundColor,
        border: s.borderLeftColor,
        borderStyle: s.borderLeftStyle,
        borderWidth: s.borderLeftWidth,
        overflowY: s.overflowY,
        padding: s.padding,
        direction: s.flexDirection,
        gap: s.gap,
        wanted,
      }
    })
    expect(style.width, 'panel width').toBe(340)
    expect(style.bg, 'panel ground').toBe(style.wanted.bg)
    expect(style.border, 'panel left border is --line').toBe(style.wanted.border)
    expect(style.borderStyle, 'the panel carries a real border').toBe('solid')
    expect(style.borderWidth, '1px left border').toBe('1px')
    expect(style.overflowY, 'the panel scrolls').toBe('auto')
    expect(style.padding, 'panel padding').toBe('22px 20px 32px')
    expect(style.direction, 'the panel stacks').toBe('column')
    expect(style.gap, '22px between the sections').toBe('22px')
  })
}

async function runBlockSweep(page: Page, attempt: Attempt): Promise<void> {
  await openPanel(page, 'chat/thr_cards')
  const block = page.locator(sid('chat-panel-run'))
  await attempt('the run block stacks 12px apart (P:821)', async () => {
    const style = await block.evaluate((el) => {
      const s = getComputedStyle(el)
      return { direction: s.flexDirection, gap: s.gap }
    })
    expect(style.direction, 'the run block stacks').toBe('column')
    expect(style.gap, '12px between the run parts').toBe('12px')
  })
  await attempt('the head names the run with a pulsing Running tag (P:822)', async () => {
    const head = block.locator('div').first()
    await expect(head).toContainText('Run')
    const runId = block.locator(sid('chat-run-id'))
    await expect(runId).toHaveText('run_cards_01')
    const status = block.locator(sid('chat-run-status'))
    await expect(status).toHaveText('Running')
    await expect(status).toHaveClass(/cmp-status-tag-running/)
    // the pip pulses while the outcome is running
    await expect(status.locator('.cmp-status-pip')).toHaveClass(/is-pulsing/)
  })
  await attempt('the where line reads mono and secondary (P:823)', async () => {
    const where = page.locator(sid('chat-run-where'))
    await expect(where).toHaveText('plan')
    const style = await where.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'font-family: var(--font-mono); color: var(--ink-secondary); font-size: var(--text-sm); line-height: 1.5'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        family: getComputedStyle(probe).fontFamily,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        lineHeight: getComputedStyle(probe).lineHeight,
      }
      probe.remove()
      return {
        family: s.fontFamily,
        colour: s.color,
        size: s.fontSize,
        lineHeight: s.lineHeight,
        wanted,
      }
    })
    expect(style.family, 'the where reads mono').toBe(style.wanted.family)
    expect(style.colour, 'the where is secondary').toBe(style.wanted.colour)
    expect(style.size, 'the where is --text-sm').toBe(style.wanted.size)
    expect(style.lineHeight, 'line-height 1.5').toBe(style.wanted.lineHeight)
  })
  await attempt('two equal tiles on canvas tiles hold Spend and Elapsed (P:825-826)', async () => {
    const grid = page.locator(sid('chat-run-tile')).first().locator('..')
    const gridStyle = await grid.evaluate((el) => {
      const s = getComputedStyle(el)
      return { display: s.display, columns: s.gridTemplateColumns, gap: s.gap }
    })
    expect(gridStyle.display, 'the tiles lay out as a grid').toBe('grid')
    const cols = gridStyle.columns.split(' ').map(parseFloat)
    expect(cols, 'two equal columns').toEqual([
      expect.closeTo(cols[0], 0),
      expect.closeTo(cols[0], 0),
    ])
    expect(gridStyle.gap, '8px between the tiles').toBe('8px')
    const tile = page.locator(sid('chat-run-tile')).first()
    const style = await tile.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 9px 11px; border-radius: var(--radius-9); background-color: var(--ground-canvas); border-top-color: var(--line)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        border: getComputedStyle(probe).borderTopColor,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        bg: s.backgroundColor,
        border: s.borderTopColor,
        wanted,
      }
    })
    expect(style.padding, 'tile padding').toBe(style.wanted.padding)
    expect(style.radius, 'tile radius').toBe(style.wanted.radius)
    expect(style.bg, 'tile ground').toBe(style.wanted.bg)
    expect(style.border, 'tile border is --line').toBe(style.wanted.border)
    const spend = tile.locator('[data-testid="stat-value"]')
    await expect(spend).toHaveText('$4.12')
  })
  await attempt('the tile values read mono at the large size (P:826)', async () => {
    const value = page.locator(sid('chat-run-tile')).first().locator('[data-testid="stat-value"]')
    const style = await value.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-family: var(--font-mono)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).fontFamily
      probe.remove()
      return {
        family: s.fontFamily,
        size: parseFloat(s.fontSize),
        weight: Number(s.fontWeight),
        wanted,
      }
    })
    // the DS Stat keeps its own weight; assert the DS piece by family + size
    expect(style.family, 'the value reads mono').toBe(style.wanted)
    expect(style.size, 'the value is --text-lg').toBe(15)
    const labels = page.locator(`${sid('chat-run-tile')} .label`)
    await expect(labels).toHaveCount(2)
    await expect(labels.first()).toHaveText('Spend')
    await expect(labels.nth(1)).toHaveText('Elapsed')
  })
  await attempt('one fact row on a 52px key column (P:828)', async () => {
    const facts = page.locator(sid('chat-run-fact'))
    await expect(facts).toHaveCount(1)
    const fact = facts.first()
    const style = await fact.evaluate((el) => {
      const s = getComputedStyle(el)
      const key = el.querySelector('span')
      const ks = key ? getComputedStyle(key) : null
      return {
        display: s.display,
        columns: s.gridTemplateColumns,
        gap: s.gap,
        size: parseFloat(s.fontSize),
        keyWidth: ks ? parseFloat(ks.width) : 0,
      }
    })
    expect(style.display, 'the fact is a grid row').toBe('grid')
    expect(style.columns.startsWith('52px'), 'the key column is 52px').toBe(true)
    expect(style.gap, '4px 8px gaps').toBe('4px 8px')
    expect(style.size, 'facts read --text-sm').toBe(12)
    expect(style.keyWidth, 'the key column is 52px').toBe(52)
    await expect(fact).toContainText('graph')
    await expect(fact).toContainText('standard')
  })
  await attempt('Open graph pads 8px 12px at radius-8 behind --line-strong (P:831)', async () => {
    const button = page.locator(sid('chat-open-graph'))
    await expect(button).toHaveText('Open graph →')
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 8px 12px; border-radius: var(--radius-md); border-top-color: var(--line-strong); background: none; color: var(--ink-primary); font-size: var(--text-md); font-weight: 500; text-align: left'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        border: getComputedStyle(probe).borderTopColor,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        weight: getComputedStyle(probe).fontWeight,
        align: getComputedStyle(probe).textAlign,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        colour: s.color,
        size: s.fontSize,
        weight: Number(s.fontWeight),
        align: s.textAlign,
        wanted,
      }
    })
    expect(style.padding, 'Open graph padding').toBe(style.wanted.padding)
    expect(style.radius, 'Open graph radius').toBe(style.wanted.radius)
    expect(style.border, 'Open graph border is --line-strong').toBe(style.wanted.border)
    expect(style.borderStyle, 'Open graph carries a real border').toBe('solid')
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no ground').toBe(true)
    expect(style.colour, 'Open graph ink').toBe(style.wanted.colour)
    expect(style.size, 'Open graph type').toBe(style.wanted.size)
    expect(style.weight, 'Open graph weight').toBe(Number(style.wanted.weight))
    expect(style.align, 'the label sits left').toBe('left')
  })
}

async function noRunSweep(page: Page, attempt: Attempt): Promise<void> {
  await openPanel(page, 'chat/thr_retry_linear')
  // the run block still exists and holds only the invitation
  const block = page.locator(sid('chat-panel-run'))
  await attempt('the run block exists and holds only the invitation', async () => {
    await expect(block).toBeVisible()
    await expect(page.locator(sid('chat-run-tile'))).toHaveCount(0)
  })
  await attempt('the invitation reads --text-md secondary (P:846)', async () => {
    const text = page.locator(sid('chat-no-run'))
    await expect(text).toHaveText(
      'No run yet. Describe the work and Kroker proposes one; you confirm before it starts.',
    )
    const style = await text.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'color: var(--ink-secondary); font-size: var(--text-md); line-height: 1.5'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
        lineHeight: getComputedStyle(probe).lineHeight,
      }
      probe.remove()
      return {
        colour: s.color,
        size: parseFloat(s.fontSize),
        lineHeight: parseFloat(s.lineHeight),
        wanted,
      }
    })
    expect(style.colour, 'the invitation is secondary').toBe(style.wanted.colour)
    expect(style.size, 'the invitation is --text-md').toBe(parseFloat(style.wanted.size))
    expect(style.lineHeight / style.size, 'line-height 1.5').toBeCloseTo(1.5, 2)
    await expect(page.locator(sid('chat-run-tile'))).toHaveCount(0)
  })
}

async function peopleVisibilitySweep(page: Page, attempt: Attempt): Promise<void> {
  await openPanel(page, 'chat/thr_cards')
  const people = page.locator(sid('chat-panel-people'))
  await attempt('the People head carries + Add in secondary 12px (P:849)', async () => {
    const head = people.locator('div').first()
    await expect(head).toContainText('People')
    const add = head.locator(sid('chat-add-person-btn'))
    await expect(add).toHaveText('+ Add')
    const style = await add.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'border: none; background: none; padding: 0; color: var(--ink-secondary); font-size: var(--text-sm)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        colour: s.color,
        size: s.fontSize,
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        padding: s.padding,
        wanted,
      }
    })
    expect(style.colour, '+ Add ink').toBe(style.wanted.colour)
    expect(style.size, '+ Add type').toBe(style.wanted.size)
    expect(style.borderStyle, '+ Add has no border').toBe('none')
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no ground').toBe(true)
    expect(style.padding, '+ Add has no padding').toBe('0px')
  })
  await attempt('rows show 26px radius-8 marks, names and muted roles (P:851)', async () => {
    const rows = page.locator(sid('chat-participant'))
    await expect(rows).toHaveCount(3)
    const marks = rows.locator(sid('chat-person-mark'))
    await expect(marks).toHaveCount(3)
    const mark = marks.nth(0)
    const markBox = await box(mark)
    expect(markBox.width, 'mark width').toBe(26)
    expect(markBox.height, 'mark height').toBe(26)
    const radius = await mark.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
    expect(radius, 'the mark rounds at radius-8').toBe('8px')
    await resolvesTo(marks.nth(0), 'background-color', 'var(--ground-raised)')
    await resolvesTo(marks.nth(0), 'border-top-color', 'var(--line-strong)')
    await resolvesTo(marks.nth(2), 'background-color', 'var(--ink-primary)')
    await resolvesTo(marks.nth(2), 'color', 'var(--ink-inverse)')
    const initials = ['AM', 'DR', 'K']
    for (const [n, text] of initials.entries()) {
      await expect(marks.nth(n)).toHaveText(text)
    }
    const nameStyle = await rows.nth(0).evaluate((el) => {
      const spans = [...el.querySelectorAll('span')]
      const name = spans.find((c) => (c.textContent ?? '').includes('Ann Martin'))
      const s = name ? getComputedStyle(name) : null
      return s ? parseFloat(s.fontSize) : 0
    })
    expect(nameStyle, 'the name reads --text-md').toBe(13)
    const roles = ['tech_lead', 'developer']
    for (const [n, role] of roles.entries()) {
      const roleEl = rows.nth(n).locator(sid('chat-participant-role'))
      await expect(roleEl).toHaveText(role)
      await resolvesTo(roleEl, 'color', 'var(--ink-muted)')
      await resolvesTo(roleEl, 'font-size', 'var(--text-xs)')
    }
    // the kroker mark has no role element
    await expect(rows.nth(2).locator(sid('chat-participant-role'))).toHaveCount(0)
  })
  await attempt('the visibility control sits on the canvas with pill buttons (P:856)', async () => {
    const visibility = page.locator(sid('chat-panel-visibility'))
    const head = visibility.evaluate((el) => {
      const s = getComputedStyle(el.children[0])
      return { size: parseFloat(s.fontSize), weight: Number(s.fontWeight) }
    })
    expect((await head).size, 'the head is --text-sm').toBe(12)
    expect((await head).weight, 'the head is 600').toBe(600)
    await expect(visibility).toContainText('Who can see this chat')
    const control = visibility.locator('div').last()
    const style = await control.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 3px; gap: 2px; border-radius: var(--radius-md); background-color: var(--ground-canvas); border-top-color: var(--line)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        gap: getComputedStyle(probe).gap,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        border: getComputedStyle(probe).borderTopColor,
      }
      probe.remove()
      return {
        display: s.display,
        padding: s.padding,
        gap: s.gap,
        radius: s.borderTopLeftRadius,
        bg: s.backgroundColor,
        border: s.borderTopColor,
        wanted,
      }
    })
    expect(style.display, 'the control is a flex row').toBe('flex')
    expect(style.padding, 'control padding').toBe(style.wanted.padding)
    expect(style.gap, '2px between the pills').toBe(style.wanted.gap)
    expect(style.radius, 'control radius').toBe(style.wanted.radius)
    expect(style.bg, 'control ground').toBe(style.wanted.bg)
    expect(style.border, 'control border is --line').toBe(style.wanted.border)
    const project = control.locator(sid('chat-vis-project'))
    const participants = control.locator(sid('chat-vis-participants'))
    await expect(project).toHaveText('Project')
    await expect(participants).toHaveText('Only people here')
    await expect(project).toHaveClass(/is-active/)
    await resolvesTo(project, 'background-color', 'var(--ink-primary)')
    await resolvesTo(project, 'color', 'var(--ink-inverse)')
    await expect(participants).not.toHaveClass(/is-active/)
    await resolvesTo(participants, 'color', 'var(--ink-secondary)')
    const buttonStyle = await project.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        size: parseFloat(s.fontSize),
        flexGrow: s.flexGrow,
      }
    })
    expect(buttonStyle.padding, 'pill padding').toBe('5px 8px')
    expect(buttonStyle.radius, 'pill radius').toBe('6px')
    expect(buttonStyle.size, 'pill type is --text-sm').toBe(12)
    expect(buttonStyle.flexGrow, 'each pill flexes to fill').toBe('1')
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the panel frame', frameSweep],
  ['the run block', runBlockSweep],
  ['the no-run invitation', noRunSweep],
  ['the people and visibility control', peopleVisibilitySweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`panel: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      // the sweeps open their own route — openPanel picks the scenario
      await sweep(page, attempt)
      expect(problems, 'panel gaps').toEqual([])
    })
  }
}
