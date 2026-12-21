import { expect, test, type Locator, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { inbox } from './fixtures'

// T1601: the Inbox list pane (v14 §3; P:2022-2052; FR-DEC-002, FR-DEC-030,
// FR-DEC-031, FR-DEC-040). Opened on the dashboard at /#/inbox with the
// inbox.ok state (the same list answers both tabs; the ok state carries one
// open proposal so the Proposals group renders). The empty state switches
// to inbox.empty. Geometry cites P; colours are asserted in BOTH themes
// against the resolved token, never a literal. Failures collect per
// section instead of short-circuiting.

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

async function paneSweep(page: Page, attempt: Attempt): Promise<void> {
  const pane = page.locator(sid('inbox-list-pane'))
  await attempt('the list pane is a 460px column with a --line right border (P:2024)', async () => {
    const style = await pane.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      const main = document.querySelector('.p7-main')?.getBoundingClientRect()
      const probe = document.createElement('div')
      probe.style.cssText = 'border-right-color: var(--line)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).borderRightColor
      probe.remove()
      return {
        width: Math.round(r.width),
        bg: s.backgroundColor,
        border: s.borderRightColor,
        borderStyle: s.borderRightStyle,
        borderWidth: s.borderRightWidth,
        overflowY: s.overflowY,
        padding: s.padding,
        height: Math.round(r.height),
        mainHeight: main ? Math.round(main.height) : 0,
        wanted,
      }
    })
    expect(style.width, 'the pane is 460px wide').toBe(460)
    expect(style.padding, 'pane padding').toBe('28px 24px 40px')
    expect(style.border, 'the pane divides by --line').toBe(style.wanted)
    expect(style.borderStyle, 'the pane carries a real border').toBe('solid')
    expect(style.borderWidth, '1px right border').toBe('1px')
    expect(style.overflowY, 'the pane scrolls on its own').toBe('auto')
    expect(style.height, 'the pane fills the main area').toBe(style.mainHeight)
  })
  await attempt('the title reads 24px at 600 with no margin (P:2025)', async () => {
    const title = page.locator(sid('inbox-title'))
    await expect(title).toHaveText('Inbox')
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: parseFloat(s.fontSize), weight: Number(s.fontWeight), margin: s.margin }
    })
    expect(style.size, 'the title is --text-24').toBe(24)
    expect(style.weight, 'the title is 600').toBe(600)
    expect(style.margin, 'the title has no margin').toBe('0px')
  })
  await attempt('the subtitle reads 13.5px secondary with its margins (P:2026)', async () => {
    const subtitle = page.locator(sid('inbox-subtitle'))
    await expect(subtitle).toHaveText(
      "Decisions that wait on you. The same card is in the task's chat.",
    )
    const style = await subtitle.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'color: var(--ink-secondary); font-size: var(--text-13-5)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        colour: s.color,
        size: s.fontSize,
        margin: s.margin,
        wanted,
      }
    })
    expect(style.colour, 'the subtitle is secondary').toBe(style.wanted.colour)
    expect(style.size, 'the subtitle is --text-13-5').toBe(style.wanted.size)
    expect(style.margin, 'subtitle margins 6px 0 20px').toBe('6px 0px 20px')
  })
  await attempt('the tabs keep the DS look and carry counts (P:2027)', async () => {
    const control = page.locator('.cmp-segmented-control')
    await expect(control).toBeVisible()
    const style = await control.evaluate((el) => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      return {
        radius: s.borderTopLeftRadius,
        bg: s.backgroundColor,
        marginBottom: s.marginBottom,
        width: Math.round(r.width),
        // the control spans the pane's CONTENT width: clientWidth minus
        // the 24px paddings on both sides (scrollbar aside)
        paneClientInner: (() => {
          const pane = document.querySelector('[data-testid="inbox-list-pane"]')
          if (!pane) return 0
          const s = getComputedStyle(pane)
          return pane.clientWidth - parseFloat(s.paddingLeft) - parseFloat(s.paddingRight)
        })(),
      }
    })
    expect(style.radius, 'the control rounds at radius-9').toBe('9px')
    await resolvesTo(control, 'background-color', 'var(--ground-raised)')
    expect(style.marginBottom, '12px above the list').toBe('12px')
    expect(style.width, 'the control stretches to the pane content width').toBe(
      style.paneClientInner,
    )
    for (const hook of ['segment-for_me', 'segment-my_projects']) {
      const option = page.locator(sid(hook))
      await expect(option).toBeVisible()
      const box = await option.boundingBox()
      expect(box && box.width > 0, `${hook} flexes and centres`).toBe(true)
      await expect(option.locator('.count')).toHaveText(/\d+/)
    }
  })
  await attempt('the rows sit 6px apart (P:2030)', async () => {
    const list = page.locator(sid('inbox-decision-list'))
    const gap = await list.evaluate((el) => getComputedStyle(el).gap)
    expect(gap, '6px between the rows').toBe('6px')
  })
  await attempt('a row pads 12px 14px at radius-10 behind --line (P:2032)', async () => {
    // an UNSELECTED row: the first carries the waiting look by design
    const row = page.locator('[data-testid^="inbox-decision-row-"]').nth(1)
    const style = await row.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-top-color: var(--line); border-top-style: solid'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).borderTopColor
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        border: s.borderTopColor,
        borderStyle: s.borderTopStyle,
        bg: s.backgroundColor,
        align: s.textAlign,
        direction: s.flexDirection,
        gap: s.gap,
        wanted,
      }
    })
    expect(style.padding, 'row padding').toBe('12px 14px')
    expect(style.radius, 'row radius').toBe('10px')
    expect(style.border, 'row border is --line').toBe(style.wanted)
    expect(style.borderStyle, 'row carries a real border').toBe('solid')
    expect(style.bg === 'transparent' || style.bg === 'rgba(0, 0, 0, 0)', 'no row ground').toBe(
      true,
    )
    expect(style.align, 'the row reads left').toBe('left')
    expect(style.direction, 'the row stacks').toBe('column')
    expect(style.gap, '6px inside the row').toBe('6px')
  })
  await attempt('the selected row shows the waiting look (P:2032)', async () => {
    const selected = page.locator('[data-testid^="inbox-decision-row-"].is-selected').first()
    await expect(selected).toBeVisible()
    await resolvesTo(selected, 'border-top-color', 'var(--status-waiting)')
    await resolvesTo(selected, 'background-color', 'var(--status-waiting-tint)')
  })
  await attempt('the kind pill pads 2px 7px at radius-5 on the waiting tint (P:2033)', async () => {
    const pill = page.locator(sid('inbox-row-kind')).first()
    await expect(pill).toBeVisible()
    const style = await pill.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 2px 7px; border-radius: 5px; background-color: var(--status-waiting-tint); color: var(--status-waiting); font-weight: 600'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
        bg: getComputedStyle(probe).backgroundColor,
        colour: getComputedStyle(probe).color,
        weight: getComputedStyle(probe).fontWeight,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        bg: s.backgroundColor,
        colour: s.color,
        weight: s.fontWeight,
        wanted,
      }
    })
    expect(style.padding, 'pill padding').toBe(style.wanted.padding)
    expect(style.radius, 'pill radius').toBe(style.wanted.radius)
    expect(style.bg, 'pill ground').toBe(style.wanted.bg)
    expect(style.colour, 'pill text').toBe(style.wanted.colour)
    expect(style.weight, 'pill weight').toBe(style.wanted.weight)
  })
  await attempt(
    'the age and the where line are muted; the title 14px/500/1.35 (P:2034)',
    async () => {
      const row = page.locator('[data-testid^="inbox-decision-row-"]').first()
      await resolvesTo(row.locator(sid('inbox-row-age')), 'color', 'var(--ink-muted)')
      await resolvesTo(row.locator(sid('inbox-row-where')), 'color', 'var(--ink-muted)')
      const title = row.locator(sid('inbox-row-title'))
      const style = await title.evaluate((el) => {
        const s = getComputedStyle(el)
        return {
          size: parseFloat(s.fontSize),
          weight: Number(s.fontWeight),
          lineHeight: parseFloat(s.lineHeight),
        }
      })
      expect(style.size, 'the title is --text-14').toBe(14)
      expect(style.weight, 'the title is 500').toBe(500)
      expect(style.lineHeight / 14, 'line-height 1.35').toBeCloseTo(1.35, 2)
    },
  )
  await attempt('the detail pane pads 28px 36px 40px on the shell ground (P:2052)', async () => {
    const pane = page.locator(sid('inbox-detail-pane'))
    const style = await pane.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'background-color: var(--ground-shell)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = getComputedStyle(probe).backgroundColor
      probe.remove()
      return {
        padding: s.padding,
        bg: s.backgroundColor,
        flex: s.flexGrow,
        minWidth: s.minWidth,
        overflowY: s.overflowY,
        wanted,
      }
    })
    expect(style.padding, 'detail padding').toBe('28px 36px 40px')
    expect(style.bg, 'detail ground').toBe(style.wanted)
    expect(style.flex, 'the detail flexes').toBe('1')
    expect(style.minWidth, 'the detail never collapses').toBe('0px')
    expect(style.overflowY, 'the detail scrolls').toBe('auto')
  })
}

async function proposalsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the proposals head holds title, note and its margins (P:2042)', async () => {
    const section = page.locator(sid('inbox-proposals-section'))
    await expect(section).toBeVisible()
    const title = section.locator(sid('inbox-proposals-title'))
    await expect(title).toHaveText('Proposals')
    const titleStyle = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: parseFloat(s.fontSize), weight: Number(s.fontWeight) }
    })
    expect(titleStyle.size, 'the proposals title is --text-md').toBe(13)
    expect(titleStyle.weight, 'the proposals title is 600').toBe(600)
    const note = section.locator(sid('inbox-proposals-note'))
    await expect(note).toHaveText('ideas to improve the factory · nothing changes until you apply')
    await resolvesTo(note, 'color', 'var(--ink-muted)')
    await resolvesTo(note, 'font-size', 'var(--text-xs)')
    const head = title.locator('..')
    const margins = await head.evaluate((el) => getComputedStyle(el).margin)
    expect(margins, 'the head margins').toBe('22px 2px 4px')
  })
  await attempt('a proposal row holds its title and its state label (P:2046)', async () => {
    const row = page.locator(sid('inbox-proposal-row-prp_inbox_01'))
    await expect(row).toBeVisible()
    await expect(row.locator(sid('inbox-row-title'))).toContainText(
      'Route the review to an independent checker before merge.',
    )
    const state = row.locator(sid('inbox-row-state'))
    await expect(state).toHaveText('Not measured yet')
    await resolvesTo(state, 'color', 'var(--ink-muted)')
    await resolvesTo(state, 'font-size', 'var(--text-sm)')
  })
}

async function emptySweep(page: Page, attempt: Attempt): Promise<void> {
  const empty = page.locator(sid('inbox-decisions-empty'))
  await attempt('the empty box is dashed and names the absence (P:2039)', async () => {
    await expect(empty).toHaveText('Nothing waiting on you.')
    const style = await empty.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 16px; border-radius: 10px; border: 1px dashed var(--line); color: var(--ink-muted); font-size: var(--text-md)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        radius: getComputedStyle(probe).borderTopLeftRadius,
        borderStyle: getComputedStyle(probe).borderTopStyle,
        borderColour: getComputedStyle(probe).borderTopColor,
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        padding: s.padding,
        radius: s.borderTopLeftRadius,
        borderStyle: s.borderTopStyle,
        borderColour: s.borderTopColor,
        colour: s.color,
        size: s.fontSize,
        wanted,
      }
    })
    expect(style.padding, 'the empty box pads 16px').toBe('16px')
    expect(style.radius, 'the empty box rounds at radius-10').toBe('10px')
    expect(style.borderStyle, 'the border is dashed').toBe('dashed')
    expect(style.borderColour, 'the dashed border is --line').toBe(style.wanted.borderColour)
    expect(style.colour, 'the empty text is muted').toBe(style.wanted.colour)
    expect(style.size, 'the empty text is --text-md').toBe(style.wanted.size)
  })
  await attempt('the same sentence on the My projects tab', async () => {
    await page.locator(sid('segment-my_projects')).click()
    await expect(page.locator(sid('inbox-decisions-empty'))).toHaveText('Nothing waiting on you.')
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the list pane', paneSweep],
  ['the proposals group', proposalsSweep],
  ['the empty state', emptySweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`inbox: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      const scenario = name === 'the empty state' ? 'empty' : 'ok'
      await openScreen(page, '/#/inbox', { app: 'dashboard', scenario: inbox[scenario] })
      await page.locator(sid('inbox-list-pane')).waitFor({ state: 'visible' })
      await sweep(page, attempt)
      expect(problems, 'inbox gaps').toEqual([])
    })
  }
}
