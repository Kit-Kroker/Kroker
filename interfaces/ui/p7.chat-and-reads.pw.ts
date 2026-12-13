import { expect, test } from '@playwright/test'

const BASE = 'http://localhost:4175'

test.describe('P7 v14 Chat and reads (MSW)', () => {
  test('renders Chat, ChatDock, P7RunView (Observe, Board, Recall), and Artifacts', async ({
    page,
  }) => {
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

    // Navigate to P7RunView Observe, Board, Recall
    await page.goto(`${BASE}/#/runs/feature-billing-rate-limit`)
    await expect(page.getByTestId('p7-run-view')).toBeVisible()
    await expect(page.getByTestId('run-pinned')).toContainText('pinned ·')
    await expect(page.getByTestId('run-rail')).toBeVisible()
    await expect(page.getByTestId('run-graph-canvas')).toBeVisible()
    await expect(page.getByTestId('run-node-inspector')).toBeVisible()
    await expect(page.getByTestId('session-events-list')).toBeVisible()
    await expect(page.getByTestId('run-steer-form')).toBeVisible()

    // Board tab
    await page.getByTestId('run-tab-board').click()
    await expect(page.getByTestId('run-board-columns')).toBeVisible()
    await expect(page.getByTestId('board-col-open')).toBeVisible()
    await expect(page.getByTestId('board-col-verified')).toBeVisible()

    // Recall tab
    await page.getByTestId('run-tab-recall').click()
    await expect(page.getByTestId('recall-panel')).toBeVisible()
    await expect(page.getByTestId('recall-advisory')).toBeVisible()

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
