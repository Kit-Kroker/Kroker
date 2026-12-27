import { expect, test, type Locator, type Page } from '@playwright/test'
import { expectType, openScreen } from './harness'
import { home, type Scenario } from './fixtures'

// T1501: the v14 Home (v14 §2.1; the page and lists span P:704-727 — the
// composer (P:728-749) is T1502 and only its structure is asserted here;
// FR-HOME-001). Opened on the dashboard at /#/home with the home.ok state.
// Geometry cites P; colours are asserted in BOTH themes against the
// resolved token, never a literal. Failures collect per section instead of
// short-circuiting.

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

async function openHome(page: Page, scenario: Scenario = home.ok) {
  await openScreen(page, '/#/home', { app: 'dashboard', scenario })
  await page.locator(sid('home-waiting-section')).waitFor({ state: 'visible' })
}

/** The Home root: the sole child of the shell's main area. */
const root = (page: Page) => page.locator('.p7-main > *').first()

/** A list row: the direct child holding a row title. */
const row = (page: Page, section: string, title: string) =>
  page
    .locator(`${sid(section)} > div`, { hasText: title })
    .filter({ has: page.locator('.cmp-mode-chip') })
    .first()

async function scaffold(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the root is a column painted over both tints (P:704)', async () => {
    const style = await root(page).evaluate((el) => {
      const s = getComputedStyle(el)
      const probe = document.createElement('div')
      probe.style.cssText =
        'background-image: radial-gradient(1100px 520px at 50% -8%, var(--status-waiting-tint), transparent 70%), radial-gradient(800px 420px at 85% 4%, var(--status-running-tint), transparent 70%); background-color: var(--ground-canvas)'
      ;(el.parentElement ?? document.body).appendChild(probe)
      const wanted = {
        image: getComputedStyle(probe).backgroundImage,
        colour: getComputedStyle(probe).backgroundColor,
      }
      probe.remove()
      return {
        image: s.backgroundImage,
        colour: s.backgroundColor,
        direction: s.flexDirection,
        wanted,
      }
    })
    expect(style.direction, 'the root flows as a column').toBe('column')
    expect(style.image, 'the ground names both tints, resolved (P:704)').toBe(style.wanted.image)
    expect(style.colour, 'the canvas ground sits under the tints').toBe(style.wanted.colour)
  })
  await attempt('a scroll column holds everything above the composer (P:705)', async () => {
    const info = await root(page).evaluate((el) => {
      const scroll = el.children[0]
      const s = scroll ? getComputedStyle(scroll) : null
      const composer = el.querySelector('[data-testid="home-composer"]')
      return {
        flexGrow: s?.flexGrow,
        minHeight: s?.minHeight,
        overflowY: s?.overflowY,
        alignItems: s?.alignItems,
        padding: s?.padding,
        composerSibling: composer ? composer.parentElement === el : null,
        composerInside: composer && scroll ? scroll.contains(composer) : null,
      }
    })
    expect(info.flexGrow, 'the scroll column flexes').toBe('1')
    expect(info.minHeight, 'the scroll column can shrink').toBe('0px')
    expect(info.overflowY, 'the scroll column scrolls').toBe('auto')
    expect(info.alignItems, 'the column centres its content').toBe('center')
    expect(info.padding, 'the column pads 0 40px 24px').toBe('0px 40px 24px')
    expect(info.composerSibling, 'the composer sits in a non-scrolling sibling').toBe(true)
    expect(info.composerInside, 'the composer never scrolls with the lists').toBe(false)
  })
  await attempt('120px opens the column and 56px follows the promise (P:706, P:710)', async () => {
    const info = await root(page).evaluate((el) => {
      const scroll = el.children[0]
      const kids: Element[] = [...scroll.children]
      const greeting = scroll.querySelector('[data-testid="home-greeting"]')
      const promise = scroll.querySelector('[data-testid="home-promise"]')
      const grid = kids.find((c) => getComputedStyle(c).display === 'grid')
      const top = greeting ? kids[kids.indexOf(greeting) - 1] : null
      const after = promise ? kids[kids.indexOf(promise) + 1] : null
      return {
        top: top ? top.getBoundingClientRect().height : 0,
        mid: after && after !== grid ? after.getBoundingClientRect().height : 0,
        midLeadsToGrid: after && after !== grid ? after.nextElementSibling === grid : false,
      }
    })
    expect(info.top, 'a 120px spacer opens the scroll column (P:706)').toBe(120)
    expect(info.mid, 'a 56px spacer follows the promise (P:710)').toBe(56)
    expect(info.midLeadsToGrid, 'the 56px spacer sits before the lists').toBe(true)
  })
}

async function greeting(page: Page, attempt: Attempt): Promise<void> {
  const h1 = page.locator(sid('home-greeting'))
  await attempt('the greeting is 48px/600, centred (P:707)', async () => {
    await expectType(h1, { size: 48, weight: 600 })
    const style = await h1.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        lineHeight: parseFloat(s.lineHeight),
        letterSpacing: s.letterSpacing,
        align: s.textAlign,
      }
    })
    // Firefox quantizes the used line-height to 1/60px (53.7667 vs 53.76),
    // so assert the ratio, not the exact string.
    expect(style.lineHeight / 48, 'line-height 1.12 (P:707)').toBeCloseTo(1.12, 2)
    expect(style.letterSpacing, 'letter-spacing -0.025em of 48px').toBe('-1.2px')
    expect(style.align, 'the greeting is centred').toBe('center')
  })
  await attempt('two lines: name, waiting dot, then the question (P:707)', async () => {
    const text = (await h1.textContent()) ?? ''
    expect(text, 'the greeting uses the first word of the name').toContain('Hi Ann')
    expect(text, 'the greeting asks the question').toContain('What should the factory build next?')
    await expect(h1.locator('br')).toHaveCount(1)
    const dot = h1.locator('span').first()
    await resolvesTo(dot, 'color', 'var(--status-waiting)')
    expect(await dot.textContent(), 'the span is the full stop').toBe('.')
  })
}

async function promise(page: Page, attempt: Attempt): Promise<void> {
  const p = page.locator(sid('home-promise'))
  await attempt('the promise is 15px secondary under the greeting (P:708)', async () => {
    await expectType(p, { size: 15 })
    await resolvesTo(p, 'color', 'var(--ink-secondary)')
    const style = await p.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        lineHeight: s.lineHeight,
        maxWidth: s.maxWidth,
        marginTop: s.marginTop,
        align: s.textAlign,
      }
    })
    expect(style.lineHeight, 'line-height 1.55 of 15px').toBe('23.25px')
    expect(style.maxWidth, 'the promise wraps at 720px').toBe('720px')
    expect(style.marginTop, '16px below the greeting').toBe('16px')
    expect(style.align, 'the promise is centred').toBe('center')
  })
  await attempt('no single project selected: the promise says your projects', async () => {
    await expect(p).toHaveText(
      'I build with your projects’s graphs, ask the right person at each gate, and show the evidence for every change.',
    )
  })
}

async function lists(page: Page, attempt: Attempt): Promise<void> {
  await attempt('two equal 542px columns, 1100px wide, 16px apart (P:709-710)', async () => {
    const info = await page.evaluate(() => {
      const section = document.querySelector('[data-testid="home-waiting-section"]')
      const g = section?.parentElement
      const s = g ? getComputedStyle(g) : null
      const r = g?.getBoundingClientRect()
      const cols = s ? s.gridTemplateColumns.split(' ').map(parseFloat) : []
      return { display: s?.display, cols, width: r ? Math.round(r.width) : 0, gap: s?.gap }
    })
    expect(info.display, 'the lists lay out as a grid').toBe('grid')
    expect(info.cols, 'two equal columns (P:710)').toEqual([542, 542])
    expect(info.width, 'the lists span 1100px').toBe(1100)
    expect(info.gap, '16px between the sections').toBe('16px')
  })
  for (const sel of ['home-waiting-section', 'home-progress-section']) {
    await attempt(`${sel}: radius-14 shell card, 1px line, hidden overflow (P:711)`, async () => {
      const section = page.locator(sid(sel))
      await resolvesTo(section, 'border-radius', 'var(--radius-14)')
      await resolvesTo(section, 'border-top-color', 'var(--line)')
      await resolvesTo(section, 'background-color', 'var(--ground-shell)')
      const style = await section.evaluate((el) => {
        const s = getComputedStyle(el)
        return { width: s.borderTopWidth, overflow: s.overflow }
      })
      expect(style.width, 'a 1px line border').toBe('1px')
      expect(style.overflow, 'the section clips its corners').toBe('hidden')
    })
  }
  await attempt('headers pad 14px 18px 10px, baseline aligned, 10px gap (P:711)', async () => {
    const style = await page.locator(sid('home-waiting-section')).evaluate((el) => {
      const s = getComputedStyle(el.children[0])
      return { align: s.alignItems, gap: s.gap, padding: s.padding }
    })
    expect(style.align, 'the header baseline-aligns').toBe('baseline')
    expect(style.gap, '10px between title and count').toBe('10px')
    expect(style.padding, 'header padding').toBe('14px 18px 10px')
  })
  await attempt('the titles read Waiting on you / In progress at 15px/600 (P:711)', async () => {
    for (const [sel, title] of [
      ['home-waiting-section', 'Waiting on you'],
      ['home-progress-section', 'In progress'],
    ] as const) {
      const t = page
        .locator(`${sid(sel)} > *`)
        .first()
        .getByText(title, { exact: true })
      await expect(t).toBeVisible()
      await expectType(t, { size: 15, weight: 600 })
    }
  })
  await attempt(
    'counts are mono 12px; a waiting count > 0 reads --status-waiting (P:711)',
    async () => {
      const counts = await page.evaluate(() => {
        const read = (sel: string) => {
          const section = document.querySelector(`[data-testid="${sel}"]`)
          const head = section?.children[0]
          if (!section || !head) return null
          const probe = document.createElement('div')
          probe.style.cssText = 'font-family: var(--font-mono); font-size: var(--text-sm)'
          section.appendChild(probe)
          const wantFamily = getComputedStyle(probe).fontFamily
          const wantSize = getComputedStyle(probe).fontSize
          probe.style.cssText = 'color: var(--status-waiting)'
          const wantWaiting = getComputedStyle(probe).color
          probe.remove()
          const kids = [...head.children].map((c) => ({
            text: (c.textContent ?? '').trim(),
            family: getComputedStyle(c).fontFamily,
            size: getComputedStyle(c).fontSize,
            colour: getComputedStyle(c).color,
          }))
          return { kids, wantFamily, wantSize, wantWaiting }
        }
        return { waiting: read('home-waiting-section'), progress: read('home-progress-section') }
      })
      const waitingCount = counts.waiting?.kids.find((k) => k.family === counts.waiting?.wantFamily)
      expect(waitingCount?.text, 'the waiting count is 2').toBe('2')
      expect(waitingCount?.size, 'the count is --text-sm').toBe(counts.waiting?.wantSize)
      expect(waitingCount?.colour, 'a waiting count > 0 reads --status-waiting').toBe(
        counts.waiting?.wantWaiting,
      )
      const progressCount = counts.progress?.kids.find(
        (k) => k.family === counts.progress?.wantFamily,
      )
      expect(progressCount?.text, 'the progress count is 3').toBe('3')
      expect(progressCount?.size, 'the progress count is --text-sm').toBe(counts.progress?.wantSize)
    },
  )
  await attempt('the links read Inbox → / All work → in secondary 12px (P:711)', async () => {
    for (const [sel, text] of [
      ['home-inbox-link', 'Inbox →'],
      ['home-work-link', 'All work →'],
    ] as const) {
      const link = page.locator(sid(sel))
      await expect(link).toHaveText(text)
      await expectType(link, { size: 12 })
      await resolvesTo(link, 'color', 'var(--ink-secondary)')
    }
  })
}

async function rows(page: Page, attempt: Attempt): Promise<void> {
  await attempt('rows: flex, centred, 12px gap, 10px 18px, line top border (P:712)', async () => {
    const style = await page
      .locator(`${sid('home-progress-section')} > div`)
      .filter({ has: page.locator('[data-testid^="home-open-run-"]') })
      .first()
      .evaluate((el) => {
        const s = getComputedStyle(el)
        const probe = document.createElement('div')
        probe.style.cssText = 'border-top-color: var(--line)'
        el.appendChild(probe)
        const wanted = getComputedStyle(probe).borderTopColor
        probe.remove()
        return {
          display: s.display,
          align: s.alignItems,
          gap: s.gap,
          padding: s.padding,
          borderColour: s.borderTopColor,
          wanted,
        }
      })
    expect(style.display, 'the row is a flex row').toBe('flex')
    expect(style.align, 'the row centres its cells').toBe('center')
    expect(style.gap, '12px between the cells').toBe('12px')
    expect(style.padding, 'row padding').toBe('10px 18px')
    expect(style.borderColour, 'the row divides by --line').toBe(style.wanted)
  })
  await attempt('each row opens with an 8px round status dot (P:713)', async () => {
    for (const section of ['home-waiting-section', 'home-progress-section']) {
      const dot = await page
        .locator(`${sid(section)} > div`)
        .filter({ has: page.locator('.cmp-mode-chip') })
        .first()
        .evaluate((el) => {
          const first = el.children[0]
          const s = first ? getComputedStyle(first) : null
          const r = first?.getBoundingClientRect()
          return {
            width: r ? Math.round(r.width) : 0,
            height: r ? Math.round(r.height) : 0,
            radius: s?.borderRadius ?? '',
          }
        })
      expect(dot.width, `${section}: the dot is 8px wide`).toBe(8)
      expect(dot.height, `${section}: the dot is 8px tall`).toBe(8)
      expect(parseFloat(dot.radius), `${section}: the dot is round`).toBeGreaterThan(3)
    }
  })
  await attempt(
    'the text column flexes, gaps 2px, chip beside a 14px ellipsised title (P:713)',
    async () => {
      const style = await row(
        page,
        'home-progress-section',
        'CSV export for billing reports',
      ).evaluate((el) => {
        const column = el.children[1]
        const cs = column ? getComputedStyle(column) : null
        const line1 = column?.children[0]
        const ls = line1 ? getComputedStyle(line1) : null
        const chip = line1?.querySelector('.cmp-mode-chip')
        const title = line1?.children[1] ?? null
        const ts = title ? getComputedStyle(title) : null
        return {
          column: cs?.flexDirection,
          grow: cs?.flexGrow,
          columnGap: cs?.gap,
          line1: ls?.display,
          line1Gap: ls?.gap,
          hasChip: Boolean(chip),
          titleSize: ts ? parseFloat(ts.fontSize) : 0,
          titleWrap: ts?.whiteSpace,
          titleOverflow: ts?.textOverflow,
        }
      })
      expect(style.column, 'the text column stacks').toBe('column')
      expect(style.grow, 'the text column takes the remaining width').toBe('1')
      expect(style.columnGap, '2px between the lines').toBe('2px')
      expect(style.line1, 'line 1 lays the chip beside the title').toBe('flex')
      expect(style.line1Gap, '6px between chip and title').toBe('6px')
      expect(style.hasChip, 'line 1 opens with the mode chip').toBe(true)
      expect(style.titleSize, 'the title reads 14px').toBe(14)
      expect(style.titleWrap, 'the title stays on one line').toBe('nowrap')
      expect(style.titleOverflow, 'the title ellipsises').toBe('ellipsis')
    },
  )
  await attempt('line 2 reads 12px muted, one line, ellipsised (P:713)', async () => {
    const style = await row(
      page,
      'home-progress-section',
      'CSV export for billing reports',
    ).evaluate((el) => {
      const column = el.children[1]
      const line2 = column?.children[1]
      const s = line2 ? getComputedStyle(line2) : null
      const probe = document.createElement('div')
      probe.style.cssText = 'color: var(--ink-muted); font-size: var(--text-sm)'
      el.appendChild(probe)
      const wanted = {
        colour: getComputedStyle(probe).color,
        size: getComputedStyle(probe).fontSize,
      }
      probe.remove()
      return {
        colour: s?.color,
        size: s?.fontSize,
        wrap: s?.whiteSpace,
        overflow: s?.textOverflow,
        wanted,
      }
    })
    expect(style.colour, 'line 2 is muted ink').toBe(style.wanted.colour)
    expect(style.size, 'line 2 is --text-sm').toBe(style.wanted.size)
    expect(style.wrap, 'line 2 stays on one line').toBe('nowrap')
    expect(style.overflow, 'line 2 ellipsises').toBe('ellipsis')
  })
  await attempt('run row line 2 names id, source, reference and stage (P:714)', async () => {
    await expect(
      row(page, 'home-progress-section', 'CSV export for billing reports'),
    ).toContainText('run_board_a · linear LIN-418 · build')
    await expect(row(page, 'home-progress-section', 'Typo-tolerant search')).toContainText(
      'run_b · console · docs',
    )
  })
  await attempt('the swarm row reads criteria, agents and claims (P:714)', async () => {
    const summary = page.locator(sid('home-swarm-summary'))
    await expect(summary).toHaveText('criteria 2/5 · 3 agents · claims 7/20')
  })
  await attempt(
    'waiting rows chip the run mode from the shell, falling back to chain (P:714)',
    async () => {
      const chips = page.locator(`${sid('home-waiting-section')} .cmp-mode-chip`)
      await expect(chips).toHaveCount(2)
      await expect(chips.first()).toHaveText('Chain')
      await expect(chips.nth(1)).toHaveText('Chain')
      await expect(
        row(page, 'home-waiting-section', 'Approve the plan for CSV export'),
      ).toContainText('run_board_a · gate.plan')
      await expect(
        row(page, 'home-waiting-section', 'Which currency do credit notes use?'),
      ).toContainText('run_gone · clarify')
    },
  )
  await attempt('the elapsed cell is mono 12px muted and never empty (P:713)', async () => {
    const info = await row(
      page,
      'home-progress-section',
      'CSV export for billing reports',
    ).evaluate((el) => {
      const elapsed = el.children[2]
      const s = elapsed ? getComputedStyle(el.children[2]) : null
      const probe = document.createElement('div')
      probe.style.cssText =
        'font-family: var(--font-mono); font-size: var(--text-sm); color: var(--ink-muted)'
      el.appendChild(probe)
      const wanted = {
        family: getComputedStyle(probe).fontFamily,
        size: getComputedStyle(probe).fontSize,
        colour: getComputedStyle(probe).color,
      }
      probe.remove()
      return {
        family: s?.fontFamily,
        size: s?.fontSize,
        colour: s?.color,
        text: elapsed?.textContent ?? '',
        wanted,
      }
    })
    expect(info.family, 'the elapsed reads mono').toBe(info.wanted.family)
    expect(info.size, 'the elapsed is --text-sm').toBe(info.wanted.size)
    expect(info.colour, 'the elapsed is muted').toBe(info.wanted.colour)
    expect(info.text.trim(), 'the elapsed is never empty').not.toBe('')
  })
  await attempt('the Open button pads 5px 12px at radius-7, 12px/500 (P:714)', async () => {
    const button = page.locator(sid('home-open-run-run_board_a'))
    await expect(button).toHaveText('Open')
    const style = await button.evaluate((el) => {
      const s = getComputedStyle(el)
      return {
        padding: s.padding,
        radius: s.borderRadius,
        width: s.borderTopWidth,
        size: parseFloat(s.fontSize),
        weight: Number(s.fontWeight),
      }
    })
    expect(style.padding, 'the Open button pads 5px 12px').toBe('5px 12px')
    expect(style.radius, 'the Open button rounds at radius-7').toBe('7px')
    expect(style.width, 'the Open button carries a 1px border').toBe('1px')
    expect(style.size, 'the Open button reads --text-sm').toBe(12)
    expect(style.weight, 'the Open button is weight 500').toBe(500)
  })
  await attempt('every run row carries its Open button', async () => {
    for (const id of ['run_board_a', 'run_b', 'run_swm']) {
      await expect(page.locator(sid(`home-open-run-${id}`))).toBeVisible()
    }
  })
}

async function emptyState(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the empty texts hold, muted 13px under a line border (P:715)', async () => {
    await expect(page.locator(sid('home-waiting-empty'))).toHaveText(
      'Nothing needs you. The factory is working on its own.',
    )
    await expect(page.locator(sid('home-progress-empty'))).toHaveText('Nothing running.')
    for (const sel of ['home-waiting-empty', 'home-progress-empty']) {
      const el = page.locator(sid(sel))
      const style = await el.evaluate((node) => {
        const s = getComputedStyle(node)
        const probe = document.createElement('div')
        probe.style.cssText =
          'color: var(--ink-muted); border-top-color: var(--line); border-top-style: solid'
        ;(node.parentElement ?? document.body).appendChild(probe)
        const wanted = {
          colour: getComputedStyle(probe).color,
          border: getComputedStyle(probe).borderTopColor,
        }
        probe.remove()
        return {
          colour: s.color,
          border: s.borderTopColor,
          size: parseFloat(s.fontSize),
          padding: s.padding,
          width: s.borderTopWidth,
          wanted,
        }
      })
      expect(style.colour, `${sel}: the empty text is muted`).toBe(style.wanted.colour)
      expect(style.border, `${sel}: the empty divides by --line`).toBe(style.wanted.border)
      expect(style.size, `${sel}: the empty text is --text-md`).toBe(13)
      expect(style.padding, `${sel}: the empty pads 14px 18px`).toBe('14px 18px')
      expect(style.width, `${sel}: the empty carries a top border`).toBe('1px')
    }
  })
}

const THEMED: Array<[string, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the page scaffold', scaffold],
  ['the greeting', greeting],
  ['the promise', promise],
  ['the lists', lists],
  ['the rows', rows],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, sweep] of THEMED) {
    test(`home: ${name} holds in the ${theme} theme`, async ({ page }) => {
      await openHome(page)
      const { attempt, problems } = collector()
      await sweep(page, attempt)
      expect(problems, 'home gaps').toEqual([])
    })
  }
  test(`home: the empty states hold in the ${theme} theme`, async ({ page }) => {
    await openHome(page, home.empty)
    const { attempt, problems } = collector()
    await emptyState(page, attempt)
    expect(problems, 'home gaps').toEqual([])
  })
}

test('home: Open routes rows to the inbox, the chat, or the run board', async ({ page }) => {
  const destinations: Array<[string, string]> = [
    ['home-open-run-run_board_a', '#/chat/thr_busy_1'],
    ['home-open-run-run_b', '#/runs/run_b'],
    ['home-open-run-run_swm', '#/runs/run_swm'],
  ]
  for (const [testid, hash] of destinations) {
    await openHome(page)
    await page.locator(sid(testid)).click()
    await expect.poll(() => page.evaluate(() => location.hash)).toBe(hash)
  }
  await openHome(page)
  await page
    .locator(`${sid('home-waiting-section')} button`)
    .filter({ hasText: 'Open' })
    .first()
    .click()
  await expect.poll(() => page.evaluate(() => location.hash)).toBe('#/inbox')
})
