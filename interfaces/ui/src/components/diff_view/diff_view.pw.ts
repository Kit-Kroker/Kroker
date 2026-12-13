import { test, expect } from '@playwright/test'

const at = (profile: string) => `#showcase-diff_view-${profile}`

test('header shows path and line delta counts', async ({ page }) => {
  // clause: DIFF_VIEW-1
  await page.goto('/')
  const root = page.locator(`${at('mixed')} .cmp-diff-view`)
  await expect(root.locator('.path')).toHaveText('brain/hypotheses/exp-118.md')
  await expect(root.locator('.adds')).toHaveText('+1')
  await expect(root.locator('.removes')).toHaveText('−1')
})

test('add and remove lines carry distinct classes and prefixes', async ({ page }) => {
  // clause: DIFF_VIEW-2
  await page.goto('/')
  const root = page.locator(`${at('mixed')} .cmp-diff-view`)
  await expect(root.locator('.cmp-diff-line-add .prefix')).toHaveText('+')
  await expect(root.locator('.cmp-diff-line-remove .prefix')).toHaveText('−')
})

test('line-number profile renders gutters', async ({ page }) => {
  // clause: DIFF_VIEW-3
  await page.goto('/')
  const gutters = page.locator(`${at('with-line-numbers')} .gutter`)
  await expect(gutters).toHaveCount(6)
})

test('empty profile renders empty state', async ({ page }) => {
  // clause: DIFF_VIEW-4
  await page.goto('/')
  await expect(page.locator(`${at('empty')} .cmp-diff-empty`)).toHaveText('No changes')
})
