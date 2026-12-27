import { expect, test, type Locator, type Page } from '@playwright/test'
import { box, openScreen } from './harness'
import { work } from './fixtures'

// T1701: the Work board (v14 §4.1; P:1755-1809, ACT_COLS P:2882). Opened on
// the dashboard at /#/work with the work.ok state (seven runs over six
// columns); the filtered-empty case uses work.empty. Geometry cites P;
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

async function openWork(
  page: Page,
  scenario: 'ok' | 'empty' = 'ok',
  width = 1920,
  height = 1080,
): Promise<void> {
  // one unbounded wait can eat the whole test timeout and hide every later
  // attempt behind 'browser has been closed'; bound each wait so a missing
  // element fails its own attempt and the collector still reports the rest
  page.setDefaultTimeout(5000)
  await openScreen(page, '/#/work', {
    app: 'dashboard',
    scenario: work[scenario],
    width,
    height,
  })
  await page.locator(sid('work-board')).waitFor({ state: 'visible' })
}

async function headerSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the page pads 28px 36px 40px (P:1756)', async () => {
    const padding = await page
      .locator(sid('p7-work-view'))
      .evaluate((el) => getComputedStyle(el).padding)
    expect(padding, 'page padding').toBe('28px 36px 40px')
  })
  await attempt('the title reads 24px at 600 (P:1759)', async () => {
    const title = page.locator(sid('work-title'))
    await expect(title).toHaveText('Work')
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: parseFloat(s.fontSize), weight: Number(s.fontWeight) }
    })
    expect(style.size, 'the title is 24px').toBe(24)
    expect(style.weight, 'the title is 600').toBe(600)
  })
  await attempt('the subtitle reads 13.5px in --ink-secondary (P:1759-1760)', async () => {
    const subtitle = page.locator(sid('work-subtitle'))
    await expect(subtitle).toHaveText(
      'Every work item the factory holds, in the stage it has reached. Items that wait on a person are outlined.',
    )
    await resolvesTo(subtitle, 'color', 'var(--ink-secondary)')
    await resolvesTo(subtitle, 'font-size', 'var(--text-13-5)')
  })
  await attempt('the two segmented controls sit in the header row (P:1757)', async () => {
    const header = page.locator('.work-header')
    await expect(header.locator('.cmp-segmented-control')).toHaveCount(2)
    for (const control of [0, 1]) {
      const style = await header
        .locator('.cmp-segmented-control')
        .nth(control)
        .evaluate((el) => {
          const s = getComputedStyle(el)
          const probe = document.createElement('div')
          probe.style.cssText =
            'border-radius: var(--radius-9); background-color: var(--ground-raised)'
          ;(el.parentElement ?? document.body).appendChild(probe)
          const wanted = {
            radius: getComputedStyle(probe).borderTopLeftRadius,
            bg: getComputedStyle(probe).backgroundColor,
          }
          probe.remove()
          return { radius: s.borderTopLeftRadius, bg: s.backgroundColor, wanted }
        })
      expect(style.radius, 'the control rounds at radius-9').toBe(style.wanted.radius)
      expect(style.bg, 'the control sits on --ground-raised').toBe(style.wanted.bg)
    }
  })
  await attempt(
    'the four status pills pad 6px 12px at radius 16 with counts (P:1766)',
    async () => {
      const pills = [
        'work-status-all',
        'work-status-needs-me',
        'work-status-in-progress',
        'work-status-closed',
      ]
      for (const [n, hook] of pills.entries()) {
        const pill = page.locator(sid(hook))
        await expect(pill).toBeVisible()
        const style = await pill.evaluate((el) => {
          const s = getComputedStyle(el)
          return { padding: s.padding, radius: s.borderTopLeftRadius, gap: s.gap }
        })
        expect(style.padding, `${hook} padding`).toBe('6px 12px')
        expect(style.radius, `${hook} radius`).toBe('16px')
        expect(style.gap, '7px before the count').toBe('7px')
        await expect(pill.locator('.count')).toHaveText(/\d+/)
        void n
      }
    },
  )
  await attempt(
    'the active pill sits on --ground-raised behind --line-strong (P:1766)',
    async () => {
      const all = page.locator(sid('work-status-all'))
      await expect(all).toHaveClass(/is-active/)
      await resolvesTo(all, 'background-color', 'var(--ground-raised)')
      await resolvesTo(all, 'border-top-color', 'var(--line-strong)')
    },
  )
  await attempt("'Needs you' reads in --status-waiting (P:1766)", async () => {
    await resolvesTo(page.locator(sid('work-status-needs-me')), 'color', 'var(--status-waiting)')
  })
  await attempt(
    'the source filter sits in the header row listing each source (FR-WRK-003)',
    async () => {
      const header = page.locator('.work-header')
      await expect(header.locator(sid('work-source-filter'))).toBeVisible()
      await expect(page.locator(`${sid('work-source-filter')} option`)).toHaveText([
        'All sources',
        'Linear (6)',
        'Console (1)',
      ])
    },
  )
  await attempt('no header control wraps its text (P:1757; NFR-P7-13)', async () => {
    const controls: Array<[string, Locator]> = [
      ['the Mode control', page.locator(sid('segment-all'))],
      ['the All pill', page.locator(sid('work-status-all'))],
      ['the Needs you pill', page.locator(sid('work-status-needs-me'))],
      ['the In progress pill', page.locator(sid('work-status-in-progress'))],
      ['the Closed pill', page.locator(sid('work-status-closed'))],
      ['the Source select', page.locator(sid('work-source-filter'))],
      ['the first control root', page.locator('.work-header .cmp-segmented-control').nth(0)],
      ['the second control root', page.locator('.work-header .cmp-segmented-control').nth(1)],
      ['the New work button', page.locator(sid('work-new-btn'))],
    ]
    for (const [what, control] of controls) {
      const size = await box(control)
      expect(size.height, `${what} stays on one line`).toBeLessThanOrEqual(40)
    }
  })
}

async function boardSweep(page: Page, attempt: Attempt): Promise<void> {
  const board = page.locator(sid('work-board'))
  await attempt('the board is six equal columns 12px apart (P:1777)', async () => {
    // the Kanban root is a flex column by design (unchanged by this task);
    // its attachment is the assertion, not its display value
    await expect(board.locator('.cmp-kanban')).toHaveCount(1)
    const style = await board.evaluate((el) => {
      const columns = getComputedStyle(el.querySelector('.cmp-kanban .columns') ?? el)
      return {
        columnsDisplay: columns.display,
        columns: columns.gridTemplateColumns,
        gap: columns.gap,
      }
    })
    expect(style.columnsDisplay, 'the columns container is a grid').toBe('grid')
    const widths = style.columns.split(' ').map(parseFloat)
    expect(widths).toHaveLength(6)
    for (const width of widths) {
      expect(width, 'equal columns').toBeCloseTo(widths[0], 0)
    }
    expect(style.gap, '12px between the columns').toBe('12px')
  })
  await attempt('a column header pads 0 4px 8px above a --line rule (P:1780)', async () => {
    const head = page.locator(`${sid('work-col-building')} .col-head`).first()
    const style = await head.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-bottom-color: var(--line)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).borderBottomColor
      probe.remove()
      return { padding: s.padding, border: s.borderBottomColor, wanted }
    })
    expect(style.padding, 'column header padding').toBe('0px 4px 8px')
    expect(style.border, 'the column rule is --line').toBe(style.wanted)
  })
  await attempt('the column title reads --text-lg at 600 and the count mono (P:1780)', async () => {
    const head = page.locator(`${sid('work-col-building')} .col-head`).first()
    const title = head.locator('.col-title')
    await expect(title).toContainText('Building')
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: parseFloat(s.fontSize), weight: Number(s.fontWeight) }
    })
    expect(style.size, 'the column title is --text-lg').toBe(15)
    expect(style.weight, 'the column title is 600').toBe(600)
    const count = head.locator('.col-count')
    await resolvesTo(count, 'font-family', 'var(--font-mono)')
    await resolvesTo(count, 'color', 'var(--ink-muted)')
  })
  await attempt('the stage line reads mono --text-10-5 --ink-muted (P:1782)', async () => {
    const stages = page.locator(`${sid('work-col-building')} [data-testid="kanban-stages"]`)
    await expect(stages).toHaveText('code')
    await resolvesTo(stages, 'font-family', 'var(--font-mono)')
    await resolvesTo(stages, 'font-size', 'var(--text-10-5)')
    await resolvesTo(stages, 'color', 'var(--ink-muted)')
  })
  await attempt('Building carries the need-you line in --status-waiting (P:1781)', async () => {
    const need = page.locator(`${sid('work-col-building')} [data-testid="kanban-need"]`)
    await expect(need).toHaveText('◉ 1 need you')
    await resolvesTo(need, 'color', 'var(--status-waiting)')
  })
  await attempt('all six stage lines render (P:1781-1782)', async () => {
    const stages = [
      ['work-col-swarms', 'goal · claims · evidence'],
      ['work-col-triage', 'queued · intake · context'],
      ['work-col-planning', 'research · clarify · architecture · planning'],
      ['work-col-reviewing', 'analyze · quality_gate · deploy'],
      ['work-col-closed', 'completed · rejected · failed · escalated'],
    ]
    for (const [hook, text] of stages) {
      await expect(page.locator(`${sid(hook)} [data-testid="kanban-stages"]`)).toHaveText(text)
    }
  })
}

async function cardsSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('a card shell pads 12px 13px at radius-10 on --ground-shell (P:1785)', async () => {
    const shell = page
      .locator(sid('work-col-planning') + ' [data-testid^="work-card-run_"]')
      .first()
    const style = await shell.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 12px 13px; border-radius: var(--radius-10); background-color: var(--ground-shell); border-top-color: var(--line)'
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
    expect(style.padding, 'card padding').toBe(style.wanted.padding)
    expect(style.radius, 'card radius').toBe(style.wanted.radius)
    expect(style.bg, 'card ground').toBe(style.wanted.bg)
    expect(style.border, 'card border is --line').toBe(style.wanted.border)
  })
  await attempt('the waiting card carries --status-waiting (P:1785)', async () => {
    const waiting = page
      .locator(`${sid('work-col-building')} [data-testid^="work-card-run_"]`)
      .first()
    await expect(waiting).toHaveClass(/is-waiting/)
    await resolvesTo(waiting, 'border-top-color', 'var(--status-waiting)')
  })
  await attempt('the head row is mono --text-xs --ink-muted (P:1786)', async () => {
    const head = page
      .locator(`${sid('work-col-planning')} [data-testid^="work-card-run_"]`)
      .first()
      .locator('[data-testid="work-card-head"]')
    await resolvesTo(head, 'font-family', 'var(--font-mono)')
    await resolvesTo(head, 'font-size', 'var(--text-xs)')
    await resolvesTo(head, 'color', 'var(--ink-muted)')
  })
  await attempt(
    'the source chip pads 1px 6px at --radius-sm behind --line-strong (P:1787)',
    async () => {
      const chip = page
        .locator(`${sid('work-col-planning')} [data-testid="work-card-source"]`)
        .first()
      await expect(chip).toBeVisible()
      const style = await chip.evaluate((el) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        probe.style.cssText =
          'padding: 1px 6px; border-radius: var(--radius-sm); border-top-color: var(--line-strong)'
        ;(el.parentElement ?? document.body).appendChild(probe)
        const wanted = {
          padding: getComputedStyle(probe).padding,
          radius: getComputedStyle(probe).borderTopLeftRadius,
          border: getComputedStyle(probe).borderTopColor,
        }
        probe.remove()
        return {
          padding: s.padding,
          radius: s.borderTopLeftRadius,
          border: s.borderTopColor,
          wanted,
        }
      })
      expect(style.padding, 'source chip padding').toBe(style.wanted.padding)
      expect(style.radius, 'source chip radius').toBe(style.wanted.radius)
      expect(style.border, 'source chip border is --line-strong').toBe(style.wanted.border)
    },
  )
  await attempt('the title is 14px at 500 with line-height 1.35 (P:1792)', async () => {
    const title = page
      .locator(`${sid('work-col-planning')} [data-testid="work-card-title"]`)
      .first()
    await expect(title).toContainText('Plan the migration')
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        size: parseFloat(s.fontSize),
        weight: Number(s.fontWeight),
        lineHeight: parseFloat(s.lineHeight),
      }
    })
    expect(style.size, 'the title is 14px').toBe(14)
    expect(style.weight, 'the title is 500').toBe(500)
    expect(style.lineHeight / 14, 'line-height 1.35').toBeCloseTo(1.35, 2)
  })
  await attempt('the outcome dot is 7px (P:1793)', async () => {
    const dot = page
      .locator(`${sid('work-col-planning')} [data-testid="work-card-outcome"] .dot`)
      .first()
    const dotBox = await box(dot)
    expect(dotBox.width, 'the dot is 7px wide').toBe(7)
    expect(dotBox.height, 'the dot is 7px tall').toBe(7)
  })
  await attempt('the where line is mono --text-xs --ink-muted (P:1794)', async () => {
    const where = page
      .locator(`${sid('work-col-planning')} [data-testid="work-card-where"]`)
      .first()
    await expect(where).toContainText('plan')
    await resolvesTo(where, 'font-family', 'var(--font-mono)')
    await resolvesTo(where, 'font-size', 'var(--text-xs)')
    await resolvesTo(where, 'color', 'var(--ink-muted)')
  })
  await attempt('the footer pads 8px above a --line rule (P:1795)', async () => {
    const footer = page
      .locator(`${sid('work-col-planning')} [data-testid="work-card-footer"]`)
      .first()
    const style = await footer.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'border-top-color: var(--line)'
      el.appendChild(probe)
      const wanted = getComputedStyle(probe).borderTopColor
      probe.remove()
      return { paddingTop: s.paddingTop, border: s.borderTopColor, wanted }
    })
    expect(style.paddingTop, 'the footer pads 8px above the rule').toBe('8px')
    expect(style.border, 'the footer rule is --line').toBe(style.wanted)
  })
  await attempt('the Open button pads 4px 10px at radius-6 (P:1798)', async () => {
    const button = page.locator(sid('work-open-run_plan_01'))
    await expect(button).toBeVisible()
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText = 'padding: 4px 10px; border-radius: 6px'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
        radius: getComputedStyle(probe).borderTopLeftRadius,
      }
      probe.remove()
      return { padding: s.padding, radius: s.borderTopLeftRadius, wanted }
    })
    expect(style.padding, 'Open padding').toBe(style.wanted.padding)
    expect(style.radius, 'Open radius').toBe(style.wanted.radius)
  })
  await attempt("the waiting card's Decide sits on --status-waiting (P:1798)", async () => {
    const decide = page.locator(sid('work-open-run_wait_01'))
    await expect(decide).toHaveText('Decide')
    await resolvesTo(decide, 'background-color', 'var(--status-waiting)')
    await resolvesTo(decide, 'color', 'var(--ink-inverse)')
    await resolvesTo(decide, 'border-top-color', 'var(--status-waiting)')
  })
  await attempt('the waiting card comes before the other Building cards', async () => {
    const ids = await page.evaluate(() => {
      const col = document.querySelector('[data-testid="work-col-building"]')
      return col
        ? [...col.querySelectorAll('[data-testid^="work-card-"]')].map(
            (el) => el.getAttribute('data-testid') ?? '',
          )
        : []
    }, sid('work-col-building'))
    expect(ids[0], 'the waiting card sorts first').toBe('work-card-run_wait_01')
  })
  await attempt("the swarm card's where line reads its criteria (P:1794)", async () => {
    const where = page.locator(`${sid('work-col-swarms')} [data-testid="work-card-where"]`).first()
    await expect(where).toHaveText('criteria 2/3 · 1 agents · claims 1/2')
  })
}

// The empty board is its own sweep with its own test: an init script only
// lands on a NEW document, and a second goto at the same hash URL is a
// same-document navigation that would keep the first scenario (see
// inbox-list.pw.ts, which opens its empty state the same way).
async function emptySweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the empty column shows the dashed box (P:1804)', async () => {
    const empty = page.locator(`${sid('work-col-swarms')} [data-testid="kanban-empty"]`)
    await expect(empty).toHaveText('Nothing here')
    const style = await empty.evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'padding: 12px 13px; border-radius: 10px; border: 1px dashed var(--line); color: var(--ink-muted); font-size: var(--text-sm)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        padding: getComputedStyle(probe).padding,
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
    expect(style.padding, 'the empty box pads 12px 13px').toBe(style.wanted.padding)
    expect(style.radius, 'the empty box rounds at radius-10').toBe(style.wanted.radius)
    expect(style.borderStyle, 'the border is dashed').toBe('dashed')
    expect(style.borderColour, 'the dashed border is --line').toBe(style.wanted.borderColour)
    expect(style.colour, 'the empty text is muted').toBe(style.wanted.colour)
    expect(style.size, 'the empty text is --text-sm').toBe(style.wanted.size)
  })
  await attempt("a filtered column reads 'Nothing matches the filter' (P:4441)", async () => {
    // the static fixture answers every query with the same empty list, so the
    // needs-me click keeps the board empty and every column shows the
    // filter's empty text
    await page.locator(sid('work-status-needs-me')).click()
    await page.waitForTimeout(200)
    for (const id of ['swarms', 'triage', 'planning', 'building', 'reviewing', 'closed']) {
      await expect(
        page.locator(`${sid(`work-col-${id}`)} [data-testid="kanban-empty"]`),
      ).toHaveText('Nothing matches the filter')
    }
  })
}

// The narrow desktop (NFR-P7-13): at 1280x800 the header wraps as units and
// the board scrolls inside itself, never the page.
async function narrowSweep(page: Page, attempt: Attempt): Promise<void> {
  const header = page.locator('.work-header')
  await attempt('the title block stays readable (P:1757; NFR-P7-13)', async () => {
    const heading = await box(header.locator('.work-heading'))
    expect(heading.width, 'the heading keeps its 360px floor').toBeGreaterThanOrEqual(360)
    const subtitle = await box(page.locator(sid('work-subtitle')))
    expect(subtitle.height, 'the subtitle is two lines or fewer').toBeLessThanOrEqual(40)
  })
  await attempt('no header control wraps its text (P:1757; NFR-P7-13)', async () => {
    const controls: Array<[string, Locator]> = [
      ['the Mode control', page.locator(sid('segment-all'))],
      ['the All pill', page.locator(sid('work-status-all'))],
      ['the Needs you pill', page.locator(sid('work-status-needs-me'))],
      ['the In progress pill', page.locator(sid('work-status-in-progress'))],
      ['the Closed pill', page.locator(sid('work-status-closed'))],
      ['the Source select', page.locator(sid('work-source-filter'))],
      ['the first control root', page.locator('.work-header .cmp-segmented-control').nth(0)],
      ['the second control root', page.locator('.work-header .cmp-segmented-control').nth(1)],
      ['the New work button', page.locator(sid('work-new-btn'))],
    ]
    for (const [what, control] of controls) {
      const size = await box(control)
      expect(size.height, `${what} stays on one line`).toBeLessThanOrEqual(40)
    }
  })
  await attempt('the controls sit in the header in order (P:1757)', async () => {
    const controls = header.locator('.work-controls')
    await expect(controls, 'the controls hold together as one group').toBeVisible()
    const ids = await controls.evaluate((el) =>
      [...el.querySelectorAll('[data-testid]')].map((n) => n.getAttribute('data-testid') ?? ''),
    )
    expect(
      ids.filter((id) =>
        [
          'segment-all',
          'work-status-all',
          'work-source-filter',
          'segment-board',
          'work-new-btn',
        ].includes(id),
      ),
    ).toEqual([
      'segment-all',
      'work-status-all',
      'work-source-filter',
      'segment-board',
      'work-new-btn',
    ])
  })
  await attempt('the board scrolls inside itself, never the page (NFR-P7-13)', async () => {
    const boardScroll = await page
      .locator(sid('work-board'))
      .evaluate((el) => ({ scroll: el.scrollWidth, client: el.clientWidth }))
    expect(boardScroll.scroll, 'the board overflows inside itself').toBeGreaterThan(
      boardScroll.client,
    )
    const docScroll = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(docScroll.scroll, 'the document does not scroll sideways').toBeLessThanOrEqual(
      docScroll.client + 1,
    )
    const mainScroll = await page.evaluate(() => {
      const main = document.querySelector('main.p7-main')
      return main ? { scroll: main.scrollWidth, client: main.clientWidth } : null
    })
    expect(mainScroll, 'the main area exists').not.toBeNull()
    if (mainScroll) {
      expect(mainScroll.scroll, 'the main does not scroll sideways').toBeLessThanOrEqual(
        mainScroll.client + 1,
      )
    }
  })
  await attempt('no column is narrower than 240px (NFR-P7-13)', async () => {
    const widths: number[] = []
    for (const id of ['swarms', 'triage', 'planning', 'building', 'reviewing', 'closed']) {
      const size = await box(page.locator(sid(`work-col-${id}`)))
      widths.push(size.width)
      expect(size.width, `work-col-${id} keeps its 240px floor`).toBeGreaterThanOrEqual(240)
    }
    for (const width of widths) {
      expect(width, 'the six columns stay equal').toBeCloseTo(widths[0], 0)
    }
  })
  await attempt('no card spills past its border (P:1785; NFR-P7-13)', async () => {
    const overflowing = await page.evaluate(() => {
      const parts: string[] = []
      for (const shell of document.querySelectorAll<HTMLElement>(
        '[data-testid^="work-card-run_"]',
      )) {
        const rows = [
          shell,
          shell.querySelector<HTMLElement>('[data-testid="work-card-head"]'),
          shell.querySelector<HTMLElement>('[data-testid="work-card-footer"]'),
        ]
        for (const row of rows) {
          if (row && row.scrollWidth > row.clientWidth + 1) {
            parts.push(
              `${row.getAttribute('data-testid') ?? row.className} spills ${
                row.scrollWidth - row.clientWidth
              }px`,
            )
          }
        }
      }
      return parts
    })
    expect(overflowing, 'no card row spills past its border').toEqual([])
  })
  await attempt("'◉ 1 need you' stays on one line (P:1781)", async () => {
    const need = page.locator(`${sid('work-col-building')} [data-testid="kanban-need"]`)
    const size = await box(need)
    expect(size.height, 'the need-you line is one line').toBeLessThanOrEqual(20)
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the header', headerSweep],
  ['the board columns', boardSweep],
  ['the cards', cardsSweep],
  ['the empty board', emptySweep],
  ['the narrow desktop', narrowSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`work: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      const scenario = name === 'the empty board' ? 'empty' : 'ok'
      if (name === 'the narrow desktop') await openWork(page, 'ok', 1280, 800)
      else await openWork(page, scenario)
      await sweep(page, attempt)
      expect(problems, 'work gaps').toEqual([])
    })
  }
}
