import { expect, test } from '@playwright/test'

const BASE = 'http://localhost:4175'

test.describe('P7 v14 console (MSW)', () => {
  test('boots P7Shell and renders Home, Inbox, Work, NewWorkModal, and Settings', async ({
    page,
  }) => {
    await page.goto(BASE)

    await expect(page.getByTestId('p7-shell')).toBeVisible()
    await expect(page.getByLabel('Console navigation')).toBeVisible()
    await expect(page.getByTestId('p7-home-view')).toBeVisible()
    await expect(page.getByTestId('home-waiting-section')).toBeVisible()
    await expect(page.getByTestId('home-progress-section')).toBeVisible()

    // Navigate to Inbox
    await page.getByTestId('sidebar-nav-inbox').click()
    await expect(page.getByTestId('p7-inbox-view')).toBeVisible()
    await expect(page.getByTestId('segment-for_me')).toBeVisible()
    await expect(page.getByTestId('segment-my_projects')).toBeVisible()
    await expect(page.getByTestId('inbox-proposals-section')).toBeVisible()

    // Navigate to Work
    await page.getByTestId('sidebar-nav-work').click()
    await expect(page.getByTestId('p7-work-view')).toBeVisible()
    await expect(page.getByTestId('work-board')).toBeVisible()
    await expect(page.locator('[data-testid^="work-col-"]')).toHaveCount(6)

    // Switch to Table view
    await page.getByTestId('segment-table').click()
    await expect(page.getByTestId('work-table')).toBeVisible()

    // Open NewWorkModal and test validation + Swarm mode toggle
    await page.getByTestId('work-new-btn').click()
    await expect(page.getByTestId('new-work-modal')).toBeVisible()
    await page.getByTestId('new-work-submit').click()
    await expect(page.getByTestId('new-work-goal-error')).toHaveText(
      'Describe the work to queue it.',
    )

    await page.getByTestId('new-work-mode-swarm').click()
    await expect(page.getByTestId('new-work-submit')).toHaveText('Start swarm')
    await page
      .getByRole('dialog', { name: 'New work item' })
      .getByRole('button', { name: 'Close' })
      .click()
    await expect(page.getByTestId('new-work-modal')).toBeHidden()

    // Navigate to Settings
    await page.getByTestId('sidebar-settings').click()
    await expect(page.getByTestId('settings-view')).toBeVisible()
  })
})
