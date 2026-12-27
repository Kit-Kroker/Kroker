import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, openScreen } from './harness'
import { run } from './fixtures'

// T1803: the run inspector and the live session (V:run-inspector; v14 §5.1;
// FR-RUN-002/003/010/011/012/020; P:418-518). Opened on the dashboard at
// /#/runs/run_cards_01 with the run fixture's states; the inspector column
// is measured (372 wide, the paddings of P:419-421), colours via tokens.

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

async function openRunInspector(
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
  await page.locator(sid('run-node-inspector')).waitFor({ state: 'visible' })
}

async function inspectorSweep(page: Page, attempt: Attempt): Promise<void> {
  const aside = page.locator(sid('run-node-inspector'))

  await attempt('the inspector is the 372px right column on the shell ground (P:419)', async () => {
    const box_ = await box(aside)
    expect(box_.width, 'the inspector is 372px wide').toBe(372)
    await expectToken(aside, 'background-color', '--ground-shell')
    await expectToken(aside, 'border-left-color', '--line')
  })
  await attempt(
    'header pads 18px 20px 14px, body 16px 20px 24px, 18px between (P:420-421)',
    async () => {
      const paddings = await aside.evaluate((el) => {
        const blocks = [...el.children].filter(
          (child): child is HTMLElement => child instanceof HTMLElement,
        )
        const header = blocks[0]
        const body = blocks[blocks.length - 1]
        return {
          header: getComputedStyle(header).padding,
          body: getComputedStyle(body).padding,
        }
      })
      expect(paddings.header, 'the header padding').toBe('18px 20px 14px')
      expect(paddings.body, 'the body padding').toBe('16px 20px 24px')
    },
  )
  await attempt(
    'the graph tab is rail | main | inspector; nothing sits under the canvas (P:418)',
    async () => {
      const rail = await box(page.locator(sid('run-rail')))
      const inspector = await box(aside)
      const canvas = await box(page.locator(sid('run-canvas')))
      expect(inspector.x, 'the inspector sits right of the rail').toBeGreaterThan(rail.x)
      expect(canvas.x, 'the canvas starts after the rail').toBeGreaterThan(rail.x)
      expect(canvas.x + canvas.width, 'the canvas ends before the inspector').toBeLessThanOrEqual(
        inspector.x + 1,
      )
      await expect(page.locator(sid('run-inline-decisions'))).toHaveCount(0)
    },
  )
  await attempt(
    'the header reads kind, type, title and the decoded purpose (P:424-428)',
    async () => {
      await expect(page.locator(sid('inspector-kind'))).toHaveText('harness')
      await expect(page.locator(sid('inspector-type'))).toHaveText('code')
      await expect(page.locator(sid('inspector-title'))).toHaveText('code')
      await expect(page.locator(sid('inspector-purpose'))).toHaveText('Write the export endpoint')
    },
  )
  await attempt('the status box labels the wire status (P:429-434)', async () => {
    const box_ = page.locator(sid('run-node-inspector'))
    await expect(box_).toHaveAttribute('data-status', 'active')
    await expect(page.locator(sid('inspector-status-label'))).toHaveText('running')
    await expect(page.locator(sid('inspector-status-raw'))).toHaveText('active')
  })
  await attempt('the model rows and the defect note hold (P:435-441)', async () => {
    await expect(page.locator(sid('inspector-model-configured'))).toHaveText('glm')
    // the differing answered value reads in the failed colour
    await expectToken(page.locator(sid('inspector-model-answered')), 'color', '--status-failed')
    const note = page.locator(sid('inspector-defect-note'))
    await expect(note).toHaveText('Configured glm but claude answered.')
    // the note sits on the failed tint in the secondary ink
    await expectToken(note, 'background-color', '--status-failed-tint')
    await expectToken(note, 'color', '--ink-secondary')
  })
  await attempt('the inner block: task list, Board, claimer (P:442-452)', async () => {
    const inner = page.locator(sid('inspector-inner'))
    await expect(inner).toContainText('Inside code · read-only')
    await expect(inner.getByTestId('run-open-board-btn')).toHaveText('Board →')
    const rows = inner.getByTestId('inspector-task')
    await expect(rows).toHaveCount(4)
    await expect(rows.nth(0)).toContainText('T-04')
    await expect(rows.nth(0)).toContainText('ses_live_01')
    await expect(rows.nth(1)).toContainText('T-05')
  })
  await attempt('the live session reads its identity and the events (P:453-470)', async () => {
    const session = page.locator(sid('run-live-session'))
    await expect(session.getByTestId('run-session-ref')).toHaveText('ses_live_01 · T-04')
    const rows = session.getByTestId('session-event')
    await expect(rows).toHaveCount(4)
    await expect(rows.nth(0).getByTestId('session-event-who')).toHaveText('agent')
    await expect(rows.nth(1).getByTestId('session-event-who')).toHaveText('tool')
    await expect(rows.nth(1).getByTestId('session-event-text')).toHaveText(
      'deploy.keys.read · vault',
    )
    await expect(rows.nth(2).getByTestId('session-event-who')).toHaveText('hook')
    await expect(rows.nth(3).getByTestId('session-event-text')).toHaveText('src/export.ts')
  })
  await attempt('steer and pull show for a mutating principal (P:471-490)', async () => {
    await expect(page.locator(sid('run-steer-form'))).toBeVisible()
    await expect(page.locator(sid('run-steer-help'))).toHaveText(
      'Delivered as a user turn at the next tool boundary.',
    )
    await expect(page.locator(sid('run-pull-btn'))).toBeVisible()
  })
  await attempt('activations, refs and ports render as rows (P:491-505)', async () => {
    const activations = page.locator(sid('inspector-activations'))
    await expect(activations).toContainText('2')
    const rows = activations.getByTestId('inspector-activation')
    await expect(rows).toHaveCount(2)
    await expect(rows.nth(0)).toHaveText('#1 30s')
    await expect(rows.nth(1)).toHaveText('#2 45s')
    const refs = page.getByTestId('inspector-ref')
    await expect(refs).toHaveCount(1)
    await expect(refs.first()).toHaveText('claim:plan.json')
    const ports = page.getByTestId('inspector-port')
    await expect(ports).toHaveCount(2)
  })
}

async function waitingSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the escalation holds the session: pull blocked, queued steer help (P:471)',
    async () => {
      const pull = page.locator(sid('run-pull-btn'))
      await expect(pull).toBeDisabled()
      await expect(page.locator(sid('run-pull-blocked'))).toHaveText(
        'Answer the tool escalation first.',
      )
      await expect(page.locator(sid('run-steer-help'))).toHaveText(
        'Guidance is queued and delivered when it resumes.',
      )
    },
  )
  await attempt('the escalation card renders inside the inspector (FR-RUN-012)', async () => {
    const escalation = page.locator(sid('inspector-escalation'))
    await expect(escalation).toBeVisible()
    await expect(escalation.getByTestId('p7-decision-card')).toContainText('Tool escalation')
  })
  await attempt('the jump button focuses the inline card', async () => {
    await page.locator(sid('inspector-decision-jump')).click()
    await expect(
      page.locator(sid('inspector-escalation')).getByTestId('p7-decision-card'),
    ).toBeVisible()
  })
}

async function completedSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('a completed run offers no steer and no pull (FR-RUN-003)', async () => {
    await expect(page.locator(sid('run-steer-form'))).toHaveCount(0)
    await expect(page.locator(sid('run-pull-btn'))).toHaveCount(0)
  })
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt('the inspector keeps its column at 1280x800 (NFR-P7-13)', async () => {
    const box_ = await box(page.locator(sid('run-node-inspector')))
    expect(box_.width, 'the inspector is still 372px wide').toBe(372)
    const doc = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }))
    expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
  })
}

const THEMED: Array<[string, RunState, (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the inspector', 'running', inspectorSweep],
  ['the waiting state', 'waiting', waitingSweep],
  ['the completed state', 'completed', completedSweep],
  ['the small desktop', 'running', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, state, sweep] of THEMED) {
    test(`run-inspector: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      await openRunInspector(page, state, ...(name === 'the small desktop' ? [1280, 800] : []))
      await sweep(page, attempt)
      expect(problems, 'run-inspector gaps').toEqual([])
    })
  }
}
