import AxeBuilder from '@axe-core/playwright'
import type { Page } from '@playwright/test'

/**
 * Accessibility scan for the a11y leg (Q314). Import this only from the specs
 * that scan a screen. The flow and harness specs must not import it: axe is
 * runtime weight, and an unused import here is still paid for by every test
 * that loads the module.
 *
 * Usage, in a Q314 spec:
 *
 *   import { expect, test } from '@playwright/test'
 *   import { axeViolations } from '../../support/a11y'
 *   import { sidebarEntry } from '../../support/nav'
 *
 *   test('the Work screen has no serious accessibility violations', async ({ page }) => {
 *     await sidebarEntry(page, 'Work').click()
 *     const violations = await axeViolations(page)
 *     expect(violations).toEqual([])
 *   })
 *
 * Returns the violations as axe reports them, so a failure prints each rule,
 * its impact and the nodes it hit. Scope and tags are left to the caller.
 */
export async function axeViolations(page: Page) {
  const results = await new AxeBuilder({ page }).analyze()
  return results.violations
}
