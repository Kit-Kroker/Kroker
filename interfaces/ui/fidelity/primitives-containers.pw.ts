import { expect, test, type Locator, type Page } from '@playwright/test'
import { expectBox, expectType, openScreen } from './harness'

// T1303: containers (v14 §0 surfaces, detail panes, list rows, stats, the
// run rail, modal, page header). The numbers come from the frozen citations
// below — never from the prototype file. Colours are asserted in BOTH
// themes against the resolved token; geometry is asserted here only.
// Failures collect per component instead of short-circuiting.

const at = (component: string, profile: string) => `#showcase-${component}-${profile}`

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
        problems.push(`${what}: ${(e as Error).message.split('\n')[0]}`)
      }
    },
  }
}

async function surfaces(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  const surface = (profile: string) => page.locator(`${at('surface', profile)} .cmp-surface`)
  // P:1053 — flat: radius-10 on ground-shell; panel: radius-14 on
  // ground-shell; overlay: radius-14 on ground-raised with the shadow.
  const elevation = async (profile: string, radius: string, ground: string, shadow: boolean) => {
    const el = surface(profile)
    await attempt(`${profile} radius`, async () => {
      const radiusGot = await el.evaluate((el) => getComputedStyle(el).borderTopLeftRadius)
      expect(radiusGot, `${profile} radius`).toBe(radius)
    })
    await attempt(`${profile} ground`, () => resolvesTo(el, 'background-color', `var(${ground})`))
    await attempt(`${profile} shadow`, async () => {
      const shadowGot = await el.evaluate((el) => getComputedStyle(el).boxShadow)
      expect(
        shadowGot === 'none',
        `${profile} must ${shadow ? 'cast' : 'not cast'} the overlay shadow`,
      ).toBe(!shadow)
    })
    await attempt(`${profile} line`, () => resolvesTo(el, 'border-top-color', 'var(--line)'))
  }
  await elevation('card', '10px', '--ground-shell', false)
  await elevation('panel', '14px', '--ground-shell', false)
  await elevation('overlay', '14px', '--ground-raised', true)
  // P:713 — padding steps: sm 6px (the overlay profile), md 12px 14px.
  await attempt('sm padding', async () => {
    const pad = await surface('overlay').evaluate((el) => {
      const s = getComputedStyle(el)
      return { top: s.paddingTop, left: s.paddingLeft }
    })
    expect(pad.top, 'sm padding top').toBe('6px')
    expect(pad.left, 'sm padding left').toBe('6px')
  })
  const padded = page.locator(`${at('surface', 'card')} .cmp-surface`)
  await attempt('md padding', async () => {
    const pad = await padded.evaluate((el) => {
      const s = getComputedStyle(el)
      return { top: s.paddingTop, left: s.paddingLeft }
    })
    expect(pad.top, 'md padding top').toBe('12px')
    expect(pad.left, 'md padding left').toBe('14px')
  })
  expect(problems, 'surface gaps').toEqual([])
}

async function detailPane(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:2054-2064 — title, eyebrow, facts grid, key/value inks.
  const pane = page.locator(`${at('detail_pane', 'task')} .cmp-detail-pane`)
  await attempt('title metrics', async () => {
    const title = await pane.locator('.title').evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        size: parseFloat(s.fontSize),
        weight: Number(s.fontWeight),
        lh: parseFloat(s.lineHeight),
      }
    })
    expect(title.size, 'title font size').toBe(22)
    expect(title.weight, 'title weight').toBe(600)
    expect(title.lh / title.size, 'title line-height ratio').toBeCloseTo(1.3, 2)
  })
  await attempt('eyebrow metrics', async () => {
    const eyebrow = await pane.locator('.eyebrow-text').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 12px; color: var(--ink-muted)'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const colourWanted = getComputedStyle(probe).color
      probe.remove()
      return {
        family: s.fontFamily,
        size: parseFloat(s.fontSize),
        colour: s.color,
        sizeWanted,
        colourWanted,
      }
    })
    expect(eyebrow.family, 'eyebrow family').toContain('sans')
    expect(eyebrow.size, 'eyebrow font size').toBe(12)
    expect(eyebrow.colour, 'eyebrow colour').toBe(eyebrow.colourWanted)
  })
  await attempt('facts grid metrics', async () => {
    const grid = await pane.locator('[data-testid="detail-fields"]').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 13.5px'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      probe.remove()
      return {
        columns: s.gridTemplateColumns,
        rowGap: s.rowGap,
        columnGap: s.columnGap,
        size: parseFloat(s.fontSize),
        lh: parseFloat(s.lineHeight),
        sizeWanted,
      }
    })
    expect(grid.columns.split(/\s+/)[0], 'facts columns must open with the 130px key track').toBe(
      '130px',
    )
    expect(grid.rowGap, 'facts row gap').toBe('10px')
    expect(grid.columnGap, 'facts column gap').toBe('16px')
    expect(grid.size, 'facts font size').toBe(parseFloat(grid.sizeWanted))
    expect(grid.lh / grid.size, 'facts line-height ratio').toBeCloseTo(1.5, 2)
  })
  await attempt('key and value inks', async () => {
    await resolvesTo(pane.locator('.k').first(), 'color', 'var(--ink-muted)')
    await resolvesTo(pane.locator('.v').first(), 'color', 'var(--ink-primary)')
  })
  expect(problems, 'detail pane gaps').toEqual([])
}

async function listRows(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:716, 2032, 4397 — divided and card treatments.
  const row = (profile: string) =>
    page.locator(`${at('list_row', profile)} [data-testid="list-row"]`)
  const metrics = async (profile: string) =>
    row(profile).evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'border-top-width: 1px; border-top-style: solid; border-top-color: var(--line); background-color: var(--ground-canvas)'
      el.appendChild(probe)
      return {
        top: s.paddingTop,
        left: s.paddingLeft,
        gap: s.gap,
        radius: s.borderTopLeftRadius,
        borderTopWidth: s.borderTopWidth,
        borderTopColour: s.borderTopColor,
        borderWidth: s.borderTopWidth,
        borderColour: s.borderTopColor,
        bg: s.backgroundColor,
        lineWantedWidth: getComputedStyle(probe).borderTopWidth,
        lineWantedColour: getComputedStyle(probe).borderTopColor,
        canvasWanted: getComputedStyle(probe).backgroundColor,
      }
    })
  const divided = await metrics('divided')
  await attempt('divided metrics', async () => {
    expect(divided.top, 'divided padding top').toBe('10px')
    expect(divided.left, 'divided padding left').toBe('18px')
    expect(divided.gap, 'divided gap').toBe('12px')
    expect(divided.radius, 'divided radius').toBe('0px')
    expect(divided.borderTopWidth, 'divided top border width').toBe(divided.lineWantedWidth)
    expect(divided.borderTopColour, 'divided top border colour').toBe(divided.lineWantedColour)
  })
  const card = await metrics('card')
  await attempt('card metrics', async () => {
    expect(card.top, 'card padding top').toBe('12px')
    expect(card.left, 'card padding left').toBe('14px')
    expect(card.radius, 'card radius').toBe('10px')
    expect(card.borderWidth, 'card border width').toBe(card.lineWantedWidth)
    expect(card.borderColour, 'card border colour').toBe(card.lineWantedColour)
    expect(card.bg, 'card ground').toBe(card.canvasWanted)
  })
  await attempt('selected card colours', async () => {
    await resolvesTo(row('card-selected'), 'border-top-color', 'var(--ink-secondary)')
    await resolvesTo(row('card-selected'), 'background-color', 'var(--ground-raised)')
  })
  expect(problems, 'list row gaps').toEqual([])
}

async function stats(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:1880-1882 — md unchanged, lg label 13px over a 30px/600 mono value.
  const stat = async (profile: string) => {
    const root = page.locator(`${at('stat', profile)} .cmp-stat`)
    return {
      root,
      label: root.locator('.label'),
      value: root.locator('[data-testid="stat-value"]'),
    }
  }
  const md = await stat('plain')
  await attempt('md stays unchanged', async () => {
    await expectType(md.label, { size: 11 })
    await resolvesTo(md.label, 'color', 'var(--ink-secondary)')
    await expectType(md.value, { size: 15, weight: 500, family: 'mono' })
  })
  const lg = await stat('large')
  await attempt('lg label', async () => {
    await expectType(lg.label, { size: 13 })
    await resolvesTo(lg.label, 'color', 'var(--ink-secondary)')
  })
  await attempt('lg value', async () => {
    await expectType(lg.value, { size: 30, weight: 600, family: 'mono' })
  })
  expect(problems, 'stat gaps').toEqual([])
}

async function railSweep(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:151-154 — rail chrome: 264px wide, shell ground, no radius, a right
  // edge line, 16px padding, sans.
  const rail = page.locator(`${at('rail', 'run-halted')} .cmp-rail`)
  await attempt('rail width', async () => {
    await expectBox(rail, { width: 264 })
  })
  const chrome = await rail.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText = 'background-color: var(--ground-shell); border-right-color: var(--line)'
    el.appendChild(probe)
    const bgWanted = getComputedStyle(probe).backgroundColor
    const borderWanted = getComputedStyle(probe).borderRightColor
    probe.remove()
    return {
      radius: s.borderTopLeftRadius,
      bg: s.backgroundColor,
      padding: s.padding,
      family: s.fontFamily,
      borderTopWidth: s.borderTopWidth,
      borderLeftWidth: s.borderLeftWidth,
      borderBottomWidth: s.borderBottomWidth,
      borderRightWidth: s.borderRightWidth,
      borderRightColour: s.borderRightColor,
      bgWanted,
      borderWanted,
    }
  })
  await attempt('rail chrome', async () => {
    expect(chrome.radius, 'rail radius must be 0').toBe('0px')
    expect(chrome.bg, 'rail ground').toBe(chrome.bgWanted)
    expect(chrome.borderTopWidth, 'rail top border').toBe('0px')
    expect(chrome.borderLeftWidth, 'rail left border').toBe('0px')
    expect(chrome.borderBottomWidth, 'rail bottom border').toBe('0px')
    expect(chrome.borderRightWidth, 'rail right border').toBe('1px')
    expect(chrome.borderRightColour, 'rail right border colour').toBe(chrome.borderWanted)
    expect(chrome.padding, 'rail padding').toBe('16px')
    expect(chrome.family, 'rail family').toContain('sans')
  })
  expect(problems, 'rail gaps').toEqual([])
}

async function modals(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:2422-2425, 2496-2497 — backdrop, dialog chrome, sizes.
  const registered = await page.locator(at('modal', 'default')).count()
  if (registered === 0) {
    problems.push('modal profiles are not registered yet (registry entry pending)')
    expect(problems, 'modal gaps').toEqual([])
    return
  }
  const backdrop = page.locator(`${at('modal', 'default')} [data-testid="modal-backdrop"]`)
  await attempt('backdrop ground', async () => {
    await resolvesTo(backdrop, 'background-color', 'var(--backdrop)')
  })
  const dialog = page.locator(`${at('modal', 'default')} [role="dialog"]`)
  await attempt('dialog box', async () => {
    await expectBox(dialog, { width: 620 })
  })
  const dialogStyle = await dialog.evaluate((el) => {
    const s = getComputedStyle(el)
    const probe = document.createElement('div')
    probe.style.cssText =
      'background-color: var(--ground-raised); border-top-color: var(--line); box-shadow: var(--shadow-overlay)'
    el.appendChild(probe)
    return {
      radius: s.borderTopLeftRadius,
      bg: s.backgroundColor,
      border: s.borderTopColor,
      shadow: s.boxShadow,
      bgWanted: getComputedStyle(probe).backgroundColor,
      borderWanted: getComputedStyle(probe).borderTopColor,
      shadowWanted: getComputedStyle(probe).boxShadow,
    }
  })
  await attempt('dialog chrome', async () => {
    expect(dialogStyle.radius, 'dialog radius').toBe('14px')
    expect(dialogStyle.bg, 'dialog ground').toBe(dialogStyle.bgWanted)
    expect(dialogStyle.border, 'dialog border').toBe(dialogStyle.borderWanted)
    expect(dialogStyle.shadow === 'none', 'dialog must cast the overlay shadow').toBe(false)
    expect(dialogStyle.shadow, 'dialog shadow').toBe(dialogStyle.shadowWanted)
  })
  await attempt('dialog metrics', async () => {
    const title = await dialog.locator('.title').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: var(--text-xl); font-weight: 600'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const weightWanted = getComputedStyle(probe).fontWeight
      probe.remove()
      return { size: s.fontSize, weight: s.fontWeight, sizeWanted, weightWanted }
    })
    expect(title.size, 'title font size').toBe(title.sizeWanted)
    expect(title.weight, 'title weight').toBe(title.weightWanted)
    const body = await dialog.locator('.body').evaluate((el) => {
      const s = getComputedStyle(el)
      return { top: s.paddingTop, left: s.paddingLeft, bottom: s.paddingBottom, gap: s.gap }
    })
    expect(body.top, 'body padding top').toBe('20px')
    expect(body.left, 'body padding left').toBe('22px')
    expect(body.bottom, 'body padding bottom').toBe('18px')
    expect(body.gap, 'body gap').toBe('16px')
  })
  await attempt('large dialog box', async () => {
    await expectBox(page.locator(`${at('modal', 'large')} [role="dialog"]`), { width: 760 })
  })
  expect(problems, 'modal gaps').toEqual([])
}

async function pageHeaders(page: Page): Promise<void> {
  const { attempt, problems } = collector()
  // P:2025-2026 — h1 24px/600 margin 0, subtitle 13.5px, actions right.
  const registered = await page.locator(at('page_header', 'title-only')).count()
  if (registered === 0) {
    problems.push('page_header profiles are not registered yet (registry entry pending)')
    expect(problems, 'page header gaps').toEqual([])
    return
  }
  const header = page.locator(`${at('page_header', 'with-subtitle')} .cmp-page-header`)
  await attempt('title metrics', async () => {
    const title = await header.locator('h1').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 24px; font-weight: 600'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const weightWanted = getComputedStyle(probe).fontWeight
      probe.remove()
      return { margin: s.margin, size: s.fontSize, weight: s.fontWeight, sizeWanted, weightWanted }
    })
    expect(title.margin, 'title margin').toBe('0px')
    expect(title.size, 'title font size').toBe(title.sizeWanted)
    expect(title.weight, 'title weight').toBe(title.weightWanted)
  })
  await attempt('subtitle metrics', async () => {
    const subtitle = await header.locator('.subtitle').evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'font-size: 13.5px; margin-top: 6px; color: var(--ink-secondary)'
      el.appendChild(probe)
      const sizeWanted = getComputedStyle(probe).fontSize
      const marginWanted = getComputedStyle(probe).marginTop
      const colourWanted = getComputedStyle(probe).color
      probe.remove()
      return {
        size: s.fontSize,
        marginTop: s.marginTop,
        colour: s.color,
        sizeWanted,
        marginWanted,
        colourWanted,
      }
    })
    expect(subtitle.size, 'subtitle font size').toBe(subtitle.sizeWanted)
    expect(subtitle.marginTop, 'subtitle sits 6px under the title').toBe(subtitle.marginWanted)
    expect(subtitle.colour, 'subtitle colour').toBe(subtitle.colourWanted)
  })
  await attempt('actions sit right of the title', async () => {
    const headerProfile = page.locator(`${at('page_header', 'with-actions')} .cmp-page-header`)
    const titleBox = await headerProfile.locator('h1').boundingBox()
    const actionsBox = await headerProfile.locator('.actions').boundingBox()
    expect(titleBox, 'title box').toBeTruthy()
    expect(actionsBox, 'actions box').toBeTruthy()
    expect(actionsBox!.x, 'actions must sit right of the title').toBeGreaterThan(titleBox!.x)
  })
  expect(problems, 'page header gaps').toEqual([])
}

const SWEEPS: Array<[string, (page: Page) => Promise<void>]> = [
  ['surfaces', surfaces],
  ['detail panes', detailPane],
  ['list rows', listRows],
  ['stats', stats],
  ['rails', railSweep],
  ['modals', modals],
  ['page headers', pageHeaders],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of SWEEPS) {
    test(`containers: ${name} hold in the ${theme} theme`, async ({ page }) => {
      await openScreen(page, '/', { app: 'showcase', theme })
      await sweep(page)
    })
  }
}
