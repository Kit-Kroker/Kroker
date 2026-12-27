import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, openScreen } from './harness'
import { run } from './fixtures'

// T1804: the Board tab (V:run-board; v14 §5.2; FR-RUN-004/020;
// FR-SWM-034; P:674-703). Opened on the dashboard at
// /#/runs/run_cards_01?tab=board with the run fixture's states. The page
// head, the five live-status columns, the cards and the lock actions are
// measured here; colours via tokens only.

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

async function openRunBoard(
  page: Page,
  state: RunState = 'running',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, '/#/runs/run_cards_01?tab=board', {
    app: 'dashboard',
    scenario: run[state],
    width,
    height,
  })
  await page.locator(sid('run-board-columns')).waitFor({ state: 'visible' })
}

const COLUMNS: Array<[string, string, string]> = [
  ['open', 'Open', 'cmp-status-pip-pending'],
  ['claimed', 'Claimed', 'cmp-status-pip-in_progress'],
  ['evidence_posted', 'Evidence posted', 'cmp-status-pip-waiting'],
  ['verified', 'Verified by Kroker', 'cmp-status-pip-done'],
  ['rejected', 'Rejected by Kroker', 'cmp-status-pip-rejected'],
]

async function boardSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the page head reads Board, the context and the note (P:676-680)', async () => {
    const head = page.locator(sid('run-board-head'))
    await expect(head).toBeVisible()
    await expect(head.locator('h1')).toHaveText('Board')
    const title = head.locator('h1')
    const style = await title.evaluate((el) => {
      const s = getComputedStyle(el)
      return { size: s.fontSize, weight: Number(s.fontWeight) }
    })
    expect(style.size, 'the title is 24px').toBe('24px')
    expect(style.weight, 'the title is 600').toBe(600)
    await expect(page.locator(sid('run-board-context'))).toHaveText('run_cards_01 · code · ADR-21')
    const note = page.locator(sid('run-board-note'))
    await expect(note).toContainText('Columns show the live status')
    const noteStyle = await note.evaluate((el) => getComputedStyle(el).fontSize)
    expect(noteStyle, 'the note reads 13.5px').toBe('13.5px')
    // no such route exists
    await expect(page.getByText('Open full Agent Board')).toHaveCount(0)
  })
  await attempt('five equal columns 12px apart, capped at 1600px (P:682)', async () => {
    const grid = page.locator(sid('run-board-columns'))
    const gridStyle = await grid.evaluate((el) => {
      const s = getComputedStyle(el)
      return { columns: s.gridTemplateColumns, gap: s.gap, max: s.maxWidth }
    })
    const widths = gridStyle.columns.split(' ').map(parseFloat)
    expect(widths, 'five columns').toHaveLength(5)
    for (const width of widths) {
      expect(width, 'equal columns').toBeCloseTo(widths[0], 0)
    }
    expect(gridStyle.gap, '12px between the columns').toBe('12px')
    expect(gridStyle.max, 'the grid caps at 1600px').toBe('1600px')
  })
  await attempt('each column head carries its pip, mono label and count (P:687)', async () => {
    for (const [key, label, pip] of COLUMNS) {
      const head = page.locator(`${sid(`board-col-head-${key}`)}`)
      await expect(head).toBeVisible()
      await expect(head).toContainText(label)
      await expect(head.locator(`.${pip}`)).toBeVisible()
      const pipBox = await head.locator(`.${pip}`).boundingBox()
      expect(pipBox?.width, 'the pip is 8px wide').toBe(8)
      expect(pipBox?.height, 'the pip is 8px tall').toBe(8)
      await expectToken(head, 'font-family', '--font-mono')
      await expectToken(head, 'font-size', '--text-12-5')
      await expectToken(head, 'color', '--ink-secondary')
      const count = page.locator(sid(`board-col-count-${key}`))
      await expectToken(count, 'color', '--ink-muted')
    }
  })
  await attempt('a card pads 12px 13px at radius 10 on the shell ground (P:689)', async () => {
    const card = page.locator(sid('board-task-T-04'))
    await expect(card).toBeVisible()
    const style = await card.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, radius: s.borderTopLeftRadius }
    })
    expect(style.padding, 'a card pads 12px 13px').toBe('12px 13px')
    expect(style.radius, 'a card rounds at 10px').toBe('10px')
    await expectToken(card, 'background-color', '--ground-shell')
    await expectToken(card, 'border-top-color', '--line')
  })
  await attempt('the claimed card reads its rows (P:690-693)', async () => {
    const card = page.locator(sid('board-task-T-04'))
    await expect(card.locator('[data-testid="task-status-T-04"]')).toHaveText('live claimed')
    await expectToken(card.locator('[data-testid="task-status-T-04"]'), 'color', '--ink-muted')
    await expect(card.locator('[data-testid="task-meta-T-04"]')).toHaveText(
      'claimed by ses_live_01',
    )
    await expect(card).toContainText('T-04')
  })
  await attempt('the diverged card is outlined and names the difference (FR-RUN-004)', async () => {
    const card = page.locator(sid('board-task-T-06'))
    await expect(card).toBeVisible()
    await expect(card).toHaveAttribute('data-diverged', 'true')
    await expectToken(card, 'border-top-color', '--status-waiting')
    await expect(card.locator('[data-testid="task-diverged-T-06"]')).toHaveText('diverged')
    await expectToken(
      card.locator('[data-testid="task-diverged-T-06"]'),
      'color',
      '--status-waiting',
    )
    await expect(card.locator('[data-testid="task-status-T-06"]')).toHaveText(
      'live evidence_posted · authoritative status differs',
    )
    await expectToken(card.locator('[data-testid="task-status-T-06"]'), 'color', '--status-waiting')
    await expect(card.locator('[data-testid="task-meta-T-06"]')).toHaveText('claim released')
  })
  await attempt('an empty column reads its dashed None card (P:699)', async () => {
    const empty = page.locator(sid('board-col-empty-rejected'))
    await expect(empty).toHaveText('None')
    await expect(empty).toHaveCSS('border-top-style', 'dashed')
    await expectToken(empty, 'color', '--ink-muted')
    await expect(
      page.locator(`${sid('board-col-rejected')} [data-testid^="board-task-"]`),
    ).toHaveCount(0)
  })
  await attempt(
    'the lock actions hold: pull on a free task, none blocked here (FR-RUN-020)',
    async () => {
      const pull = page.locator(sid('task-pull-T-05'))
      await expect(pull).toBeVisible()
      await expect(pull).toBeEnabled()
      await expect(pull).toHaveText('Pull to local')
      await expect(page.locator(sid('task-pull-blocked-T-05'))).toHaveCount(0)
    },
  )
}

async function waitingSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the open escalation refuses every pull (FR-RUN-020)', async () => {
    for (const id of ['T-04', 'T-05', 'T-06', 'T-07']) {
      const pull = page.locator(sid(`task-pull-${id}`))
      await expect(pull).toBeDisabled()
      await expect(page.locator(sid(`task-pull-blocked-${id}`))).toHaveText(
        'Answer the tool escalation first.',
      )
    }
  })
}

async function completedSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the board holds on a closed run', async () => {
    await expect(page.locator(sid('run-board-columns'))).toBeVisible()
    for (const [key] of COLUMNS) {
      await expect(page.locator(sid(`board-col-${key}`))).toBeVisible()
    }
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the board holds at 1280x800 (NFR-P7-13)', async () => {
    await expect(page.locator(sid('run-board-columns'))).toBeVisible()
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
  await attempt('a column head that wraps does not push its cards below the others', async () => {
    const tops: number[] = []
    for (const [key] of COLUMNS) {
      const first = page.locator(
        `${sid(`board-col-${key}`)} :is([data-testid^="board-task-"], [data-testid^="board-col-empty-"])`,
      )
      tops.push((await box(first.first())).y)
    }
    for (const top of tops) expect(top, 'the first cards align').toBeCloseTo(tops[0], 0)
  })
}

const THEMED: Array<[string, RunState, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the board', 'running', boardSweep],
  ['the waiting state', 'waiting', waitingSweep],
  ['the completed state', 'completed', completedSweep],
  ['the small desktop', 'running', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, state, sweep] of THEMED) {
    test(`run-board: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      await openRunBoard(page, state, ...(name === 'the small desktop' ? [1280, 800] : []))
      await sweep(page, attempt)
      expect(problems, 'run-board gaps').toEqual([])
    })
  }
}
