import type { Locator, Page } from '@playwright/test'

/**
 * Navigation by accessible name, the way a user finds things: a sidebar entry
 * or a palette command, never a URL or a route table. Each helper returns a
 * locator, so the caller decides what to assert.
 */

/** A sidebar entry by its name; the console may render it as a link or a button. */
export function sidebarEntry(page: Page, name: string): Locator {
  // fe2 renders live badges into the accessible names ("Inbox 1", "Work 9"), so the
  // match cannot be exact; scoped to the console navigation so main-content links
  // like "Inbox →" stay out. Reconciled 2026-12-27, per the label rule: a label that
  // moves is changed here, in one place.
  const nav = page.getByRole('complementary', { name: 'Console navigation' })
  return nav.getByRole('button', { name }).or(nav.getByRole('link', { name })).first()
}

/** Opens the command palette with Mod+K (Ctrl on Linux and Windows, Cmd on macOS). */
export async function openPalette(page: Page): Promise<void> {
  await page.keyboard.press('ControlOrMeta+K')
}

/** Closes the command palette with Escape, as the spec's Esc rule requires. */
export async function closePalette(page: Page): Promise<void> {
  await page.keyboard.press('Escape')
}

/** The palette's command by its label, found among the palette's options. */
export function paletteCommand(page: Page, label: string): Locator {
  return page.getByRole('option', { name: label, exact: true })
}

/** Runs a palette command: opens the palette, filters it by the label, activates the option. */
export async function runPaletteCommand(page: Page, label: string): Promise<void> {
  await openPalette(page)
  await page.getByRole('combobox').fill(label)
  await paletteCommand(page, label).click()
}
