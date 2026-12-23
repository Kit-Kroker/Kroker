import { expect, test, type Page } from '@playwright/test'
import { box, expectToken, expectType, openScreen } from './harness'
import { design, DESIGN_SHA } from './fixtures'

// T1806: the design inspector and validation panel (V:design-inspector;
// v14 §5.3; FR-FAC-020, FR-X-018; P:418-428, 519-600, 644-668). Opened on
// the dashboard at /#/graphs/<DESIGN_SHA> with the design fixture's states.
// The aside stays 372px; the inspector's header carries its own bottom line
// and the body scrolls under it; colours via tokens only.

const sid = (testid: string) => `[data-testid="${testid}"]`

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

async function openDesign(
  page: Page,
  state: 'ok' | 'errors' = 'ok',
  width = 1920,
  height = 1080,
): Promise<void> {
  page.setDefaultTimeout(5000)
  test.setTimeout(90_000)
  await openScreen(page, `/#/graphs/${DESIGN_SHA}`, {
    app: 'dashboard',
    scenario: design[state],
    width,
    height,
  })
  await page.locator(sid('design-canvas')).waitFor({ state: 'visible' })
}

const pick = (page: Page, key: string) => page.locator(`[data-key="${key}"]`).click()

async function inspectorSweep(page: Page, attempt: Attempt): Promise<void> {
  const aside = () => page.locator(sid('design-aside'))
  await attempt(
    'at load the validation panel shows and reads valid (S5.3, P:644-650)',
    async () => {
      expect((await box(aside())).width, 'the aside stays 372px').toBe(372)
      const panel = page.locator(sid('validation-panel'))
      await expect(panel).toBeVisible()
      const head = panel.locator(sid('validation-head'))
      await expect(head).toHaveText('Graph valid')
      await expectToken(head, 'color', '--status-done')
      await expectType(head, { size: 19, weight: 600 })
    },
  )
  await attempt('a node swaps the panel for the inspector (P:418-428)', async () => {
    await pick(page, 'n2')
    const inspector = page.locator(sid('node-inspector'))
    await expect(inspector).toBeVisible()
    await expect(page.locator(sid('validation-panel'))).toHaveCount(0)
    const header = inspector.locator('> :first-child')
    const headerStyle = await header.evaluate((el) => {
      const s = getComputedStyle(el)
      return { padding: s.padding, line: s.borderBottomWidth }
    })
    expect(headerStyle.padding, 'the header pads 18px 20px 14px').toBe('18px 20px 14px')
    expect(headerStyle.line, 'the header carries its own bottom line').toBe('1px')
    await expectToken(header, 'border-bottom-color', '--line')
    await expect(inspector.locator(sid('inspector-kind'))).toHaveText('gate')
    const title = inspector.locator(sid('inspector-title'))
    await expect(title).toHaveText('n2')
    await expectType(title, { size: 19, weight: 600, family: 'mono' })
    const body = inspector.locator('> :nth-child(2)')
    const bodyPadding = await body.evaluate((el) => getComputedStyle(el).padding)
    expect(bodyPadding, 'the body pads 16px 20px 24px').toBe('16px 20px 24px')
  })
  await attempt(
    'the body says no settings and lists the ports with their flags (P:530-560)',
    async () => {
      await pick(page, 'n2')
      const inspector = page.locator(sid('node-inspector'))
      await expect(inspector.locator(sid('inspector-no-config'))).toHaveText(
        'No settings here: the graph document holds only the node’s type and ports.',
      )
      const rows = inspector.locator(sid('inspector-port'))
      await expect(rows).toHaveCount(2)
      await expect(rows.nth(0)).toHaveAttribute('data-key', 'in:in')
      await expect(rows.nth(1)).toHaveAttribute('data-key', 'out:out')
      await expect(
        inspector.locator(
          `${sid('inspector-port')}[data-key="in:in"] ${sid('inspector-port-flag')}`,
        ),
      ).toHaveText('2 edges')
      await expect(
        inspector.locator(
          `${sid('inspector-port')}[data-key="out:out"] ${sid('inspector-port-flag')}`,
        ),
      ).toHaveText('→ 1')
      const rowStyle = await rows.first().evaluate((el) => {
        const s = getComputedStyle(el)
        const box = el.parentElement ? getComputedStyle(el.parentElement) : null
        return {
          columns: s.gridTemplateColumns.split(' ')[0],
          padding: s.padding,
          radius: box?.borderTopLeftRadius,
          line: box?.borderTopColor,
          ground: box?.backgroundColor,
        }
      })
      expect(rowStyle.columns, 'the row grid starts at 26px').toBe('26px')
      expect(rowStyle.padding, 'a row pads 6px 10px').toBe('6px 10px')
      const boxEl = rows.first().locator('xpath=..')
      await expectToken(boxEl, 'border-top-color', '--line')
      await expectToken(boxEl, 'background-color', '--ground-canvas')
      await expectToken(boxEl, 'border-top-left-radius', '--radius-md')
    },
  )
  await attempt(
    'an unknown id carries no detail rows; the delete is styled and works (P:596-600)',
    async () => {
      await pick(page, 'n2')
      const inspector = page.locator(sid('node-inspector'))
      await expect(inspector.locator(sid('inspector-detail'))).toHaveCount(0)
      const del = inspector.locator(sid('inspector-delete'))
      await expect(del).toHaveText('Delete node')
      const delStyle = await del.evaluate((el) => {
        const s = getComputedStyle(el)
        return { padding: s.padding, radius: s.borderTopLeftRadius }
      })
      expect(delStyle.padding, 'the delete pads 7px 13px').toBe('7px 13px')
      expect(delStyle.radius, 'the delete rounds at radius 7').toBe('7px')
      await expectToken(del, 'border-top-color', '--line-strong')
      await expectToken(del, 'color', '--status-failed')
      await expectToken(del, 'font-size', '--text-12-5')
      await del.click()
      await expect(page.locator(`${sid('design-canvas')} [data-key="n2"]`)).toHaveCount(0)
      // n3>n4 touches no deleted node, so it stays
      await expect(page.locator(`${sid('design-canvas')} [data-testid="graph-edge"]`)).toHaveCount(
        1,
      )
      await expect(page.locator(sid('validation-panel'))).toBeVisible()
      await page.locator(sid('design-undo')).click()
      await expect(page.locator(`${sid('design-canvas')} [data-key="n2"]`).first()).toBeVisible()
    },
  )
  await attempt(
    'a catalog step names its stage and who, and a long id does not clip (P:560-572)',
    async () => {
      await pick(page, 'architecture')
      const inspector = page.locator(sid('node-inspector'))
      const kind = inspector.locator(sid('inspector-kind'))
      await expect(kind).toContainText('gate')
      await expect(kind).toContainText('design')
      await expect(inspector.locator(sid('inspector-title'))).toHaveText('architecture_5')
      const rows = inspector.locator(sid('inspector-detail'))
      await expect(rows).toHaveCount(2)
      await expect(rows.nth(0)).toHaveAttribute('data-key', 'stage')
      await expect(rows.nth(0)).toContainText('canonical_stage')
      await expect(rows.nth(0)).toContainText('design')
      await expect(rows.nth(1)).toHaveAttribute('data-key', 'who')
      await expect(rows.nth(1)).toContainText('builder')
      const labelWidth = await rows
        .first()
        .evaluate((el) => el.firstElementChild?.getBoundingClientRect().width ?? 0)
      expect(labelWidth, 'the detail label column is 112px').toBeGreaterThanOrEqual(111)
      expect(labelWidth, 'the detail label column is 112px').toBeLessThanOrEqual(113)
      const title = await box(inspector.locator(sid('inspector-title')))
      const frame = await box(page.locator(sid('design-aside')))
      expect(title.x + title.width, 'the long node id stays inside the aside').toBeLessThanOrEqual(
        frame.x + frame.width + 1,
      )
      const overflow = await inspector.evaluate((el) => el.scrollWidth - el.clientWidth)
      expect(overflow, 'nothing is clipped sideways in the inspector').toBeLessThanOrEqual(1)
    },
  )
}

async function validationSweep(page: Page, attempt: Attempt): Promise<void> {
  const panel = () => page.locator(sid('validation-panel'))
  await attempt('the head reads the two blockers and the counts line (P:644-650)', async () => {
    const frame = await box(page.locator(sid('design-aside')))
    expect(frame.width, 'the aside stays 372px').toBe(372)
    const content = await panel().evaluate((el) => getComputedStyle(el).padding)
    expect(content, 'the panel pads 16px 20px 24px').toBe('16px 20px 24px')
    const head = panel().locator(sid('validation-head'))
    await expect(head).toHaveText('2 errors block this graph')
    await expectToken(head, 'color', '--status-failed')
    await expectType(head, { size: 19, weight: 600 })
    const counts = panel().locator(sid('validation-counts'))
    await expect(counts).toHaveText('4 nodes · 4 edges · 2 gate nodes · 1 bounded loop')
    await expectToken(counts, 'font-family', '--font-mono')
    await expectToken(counts, 'font-size', '--text-11-5')
    await expectToken(counts, 'color', '--ink-muted')
  })
  await attempt('one row per check with mark, name, ref and result (P:651-661)', async () => {
    const rows = panel().locator(sid('validation-check'))
    await expect(rows).toHaveCount(8)
    await expect(rows.nth(1)).toHaveAttribute('data-key', 'port compatibility')
    await expect(rows.nth(1)).toHaveAttribute('data-passed', 'false')
    await expect(rows.nth(0)).toHaveAttribute('data-key', 'reachability')
    await expect(rows.nth(0)).toHaveAttribute('data-passed', 'true')
    await expect(rows.nth(0).locator(sid('validation-mark'))).toHaveText('✓')
    await expect(rows.nth(1).locator(sid('validation-mark'))).toHaveText('✕')
    await expectToken(rows.nth(0).locator(sid('validation-mark')), 'color', '--status-done')
    await expectToken(rows.nth(1).locator(sid('validation-mark')), 'color', '--status-failed')
    await expect(rows.nth(1).locator(sid('validation-name'))).toHaveText('Port compatibility')
    await expect(rows.nth(6).locator(sid('validation-name'))).toHaveText(
      'Path to a terminal outcome',
    )
    await expectToken(rows.nth(1).locator(sid('validation-name')), 'font-size', '--text-md')
    const rowStyle = await rows.first().evaluate((el) => {
      const s = getComputedStyle(el)
      const parent = el.parentElement ? getComputedStyle(el.parentElement) : null
      return { padding: s.padding, radius: parent?.borderTopLeftRadius }
    })
    expect(rowStyle.padding, 'a row pads 8px 11px').toBe('8px 11px')
    const rowsBox = rows.first().locator('xpath=..')
    await expectToken(rowsBox, 'border-top-color', '--line')
    await expectToken(rowsBox, 'background-color', '--ground-canvas')
    await expectToken(rowsBox, 'border-top-left-radius', '--radius-md')
    const ref = rows.nth(1).locator(sid('validation-ref'))
    const refText = (await ref.textContent()) ?? ''
    expect(refText.trim().length, 'the ref says something').toBeGreaterThan(0)
    await expectToken(ref, 'font-family', '--font-mono')
    await expectToken(ref, 'font-size', '--text-10-5')
    await expectToken(ref, 'color', '--ink-muted')
    await expect(rows.nth(1).locator(sid('validation-result'))).toHaveText('fail')
    await expect(rows.nth(0).locator(sid('validation-result'))).toHaveText('pass')
    await expectToken(rows.nth(1).locator(sid('validation-result')), 'color', '--status-failed')
    await expectToken(rows.nth(0).locator(sid('validation-result')), 'color', '--status-done')
    await expect(panel().locator(sid('validation-reason'))).toHaveCount(2)
    const reason = panel().locator(sid('validation-reason')).first()
    expect(((await reason.textContent()) ?? '').trim().length).toBeGreaterThan(0)
  })
  await attempt(
    'the note closes the panel and nothing clips with the long reasons (P:668)',
    async () => {
      await expect(panel().locator(sid('validation-note'))).toBeVisible()
      const frame = await box(page.locator(sid('design-aside')))
      const clip = await panel().evaluate((el) => ({
        scroll: el.scrollWidth,
        client: el.clientWidth,
      }))
      expect(clip.scroll, 'the panel does not scroll sideways').toBeLessThanOrEqual(clip.client + 1)
      const rows = panel().locator(sid('validation-check'))
      const count = await rows.count()
      for (let i = 0; i < count; i++) {
        const row = await box(rows.nth(i))
        expect(row.x + row.width, `row ${i} stays inside the aside`).toBeLessThanOrEqual(
          frame.x + frame.width + 1,
        )
      }
    },
  )
}

async function smallSweep(page: Page, attempt: Attempt): Promise<void> {
  await attempt(
    'the aside holds 372px at 1280 and the inspector stays usable (NFR-P7-13)',
    async () => {
      const frame = await box(page.locator(sid('design-aside')))
      expect(frame.width, 'the aside stays 372px').toBe(372)
      await pick(page, 'n2')
      const inspector = page.locator(sid('node-inspector'))
      await expect(inspector).toBeVisible()
      const clip = await inspector.evaluate((el) => el.scrollWidth - el.clientWidth)
      expect(clip, 'nothing clips sideways').toBeLessThanOrEqual(1)
      const doc = await page.evaluate(() => ({
        scroll: document.documentElement.scrollWidth,
        client: document.documentElement.clientWidth,
      }))
      expect(doc.scroll, 'the page does not scroll sideways').toBeLessThanOrEqual(doc.client + 1)
    },
  )
}

const THEMED: Array<[string, 'ok' | 'errors', (page: Page, attempt: Attempt) => Promise<void>]> = [
  ['the inspector', 'ok', inspectorSweep],
  ['the validation panel', 'errors', validationSweep],
  ['the small desktop', 'ok', smallSweep],
]

for (const theme of ['dark', 'light'] as const) {
  for (const [name, state, sweep] of THEMED) {
    test(`design-inspector: ${name} holds in the ${theme} theme`, async ({ page }) => {
      const { attempt, problems } = collector()
      if (name === 'the small desktop') await openDesign(page, state, 1280, 800)
      else await openDesign(page, state)
      await sweep(page, attempt)
      expect(problems, 'design-inspector gaps').toEqual([])
    })
  }
}
