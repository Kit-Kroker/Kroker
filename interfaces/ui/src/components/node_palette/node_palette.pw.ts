import { test, expect } from '@playwright/test'

// T1805: the rebuilt palette in the showcase (V:node_palette). Structure,
// the search and the planned section in a real browser; pick and drag
// payloads are the unit spec's. The uppercase title rule and the empty
// sentence are presentation, so they live here.

const at = (profile: string) => `#showcase-node_palette-${profile}`

test('groups render in order with uppercase titles and keyed, draggable items', async ({
  page,
}) => {
  // clause: NODE_PALETTE-1
  await page.goto('/')
  const seed = page.locator(at('seed'))
  await expect(seed.getByText('Add a node')).toBeVisible()
  await expect(seed.getByText('drag or click')).toBeVisible()
  const titles = seed.locator('[data-testid="palette-title"]')
  await expect(titles).toHaveCount(2)
  await expect(titles.nth(0)).toHaveText('understand')
  await expect(titles.nth(1)).toHaveText('build')
  for (const i of [0, 1]) {
    const transform = await titles.nth(i).evaluate((el) => getComputedStyle(el).textTransform)
    expect(transform, 'a group title sets uppercase').toBe('uppercase')
  }
  const items = seed.locator('[data-testid="palette-item"]')
  await expect(items).toHaveCount(4)
  await expect(items.nth(0)).toHaveAttribute('data-key', 'intake')
  await expect(items.nth(0)).toContainText('coordinator')
  await expect(items.nth(3)).toHaveAttribute('data-key', 'review')
  await expect(items.nth(3)).toHaveAttribute('draggable', 'true')

  await expect(page.locator(`${at('empty')} [data-testid="palette-empty"]`)).toHaveText(
    'No node type matches.',
  )
})

test('the search filters items by key, right and group title', async ({ page }) => {
  // clause: NODE_PALETTE-3
  await page.goto('/')
  const seed = page.locator(at('seed'))
  const search = seed.getByTestId('palette-search')
  await expect(search).toHaveAttribute('aria-label', 'Filter node types')
  await expect(search).toHaveAttribute('placeholder', 'Filter by name, role or stage')
  await search.fill('review')
  const keys = await seed
    .locator('[data-testid="palette-item"]')
    .evaluateAll((els) => els.map((el) => (el as HTMLElement).dataset.key))
  // 'reviewer' on the right matches too: two planned steps carry it
  expect(keys).toEqual(['review', 'review.static', 'stack.up', 'publish.tasks'])
  // 'review' sits under build, so that title stays
  await expect(seed.locator('[data-testid="palette-title"]')).toHaveText(['build'])
})

test('the planned section opens on its toggle and on a matching query', async ({ page }) => {
  // clause: NODE_PALETTE-4
  await page.goto('/')
  const seed = page.locator(at('seed'))
  const toggle = seed.getByTestId('palette-planned-toggle')
  await expect(toggle).toHaveText(/Planned · not shipped/)
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(seed.locator('[data-testid="palette-item"]')).toHaveCount(4)
  // by key: the showcase's modal stories leave backdrops over later stories
  await toggle.press('Enter')
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  await expect(seed.locator('[data-testid="palette-item"]')).toHaveCount(12)
  await seed.getByTestId('palette-search').fill('retro')
  await expect(toggle).toHaveAttribute('aria-expanded', 'true')
  await expect(seed.locator('[data-testid="palette-item"]')).toHaveCount(1)
})
