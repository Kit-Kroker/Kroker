import { expect, test } from '@playwright/test'

const BASE = 'http://localhost:4175'

test.describe('P7 v14 Chat and reads (MSW)', () => {
  test('renders Chat, ChatDock, P7RunView (Graph, Board), and Artifacts', async ({ page }) => {
    await page.goto(`${BASE}/#/chat/thr_billing_export`)

    await expect(page.getByTestId('p7-chat-view')).toBeVisible()
    await expect(page.getByTestId('chat-title')).toHaveText('Billing export')
    await expect(page.getByTestId('chat-right-panel')).toBeVisible()
    await expect(page.getByTestId('chat-vis-project')).toBeVisible()

    // Open ChatDock via Ctrl+J, then Open full
    await page.keyboard.press('Control+j')
    await expect(page.getByTestId('chat-dock')).toBeVisible()
    await page.getByTestId('chat-dock-open-full').click()
    await expect(page.getByTestId('chat-dock')).toBeHidden()

    // Navigate to P7RunView Observe and Board (T1801: the Recall tab is gone)
    await page.goto(`${BASE}/#/runs/feature-billing-rate-limit`)
    await expect(page.getByTestId('p7-run-view')).toBeVisible()
    await expect(page.getByTestId('run-header')).toBeVisible()
    await expect(page.getByTestId('run-rail')).toBeVisible()
    await expect(page.getByTestId('run-pinned')).toContainText('pinned ·')
    await expect(page.getByTestId('run-graph-canvas')).toBeVisible()
    await expect(page.getByTestId('run-node-inspector')).toBeVisible()
    // the live session and the steer box live on the code node: select it
    // on the canvas first (the mock graph's active node is plan)
    const codeNode = page.locator(
      '[data-testid="run-canvas"] [data-testid="graph-node"][data-key="code"]',
    )
    await codeNode.click()
    await expect(page.getByTestId('session-events-list')).toBeVisible()
    await expect(page.getByTestId('run-steer-form')).toBeVisible()

    // Board tab through the segmented control
    await page.getByTestId('segment-board').click()
    await expect(page.getByTestId('run-board-columns')).toBeVisible()
    await expect(page.getByTestId('board-col-open')).toBeVisible()
    await expect(page.getByTestId('board-col-verified')).toBeVisible()

    // Artifacts
    await page.goto(`${BASE}/#/artifacts`)
    await expect(page.getByTestId('p7-artifacts-view')).toBeVisible()
    await page.getByTestId('artifact-chip-plan').click()
    await expect(page.getByTestId('artifact-row-art_01h9k2m4')).toBeVisible()
    await page.getByTestId('artifact-row-art_01h9k2m4').click()
    await expect(page.getByTestId('artifact-detail-title')).toHaveText(
      'Implementation plan - billing exports',
    )
    await expect(page.getByTestId('artifact-show-graph')).toBeVisible()
  })
})
