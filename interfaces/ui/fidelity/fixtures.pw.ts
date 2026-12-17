import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'
import { expect, test } from '@playwright/test'
import { openScreen } from './harness'
import { home, type State } from './fixtures'

// T1110: deterministic states on the same route. Every fidelity spec opens
// '/' through openScreen's scenario option and asserts what the user sees:
// error shows the load-error banner while identity stays ok, empty shows
// both empty texts with no rows, busy shows three waiting rows, three run
// rows (chain and swarm) and live sidebar activity, and ok — the T1501
// home state — is clean again after another state ran on the same page.
//
// The builds must carry the scenario wiring honestly: the production dist
// contains no __krokerScenario anywhere, and the msw build must contain it —
// that second check is the guard against the production grep passing
// vacuously. The greps are node-side and read only the two gitignored
// dist trees, never the prototype.

const HERE = dirname(fileURLToPath(import.meta.url))
const DASHBOARD = join(HERE, '../..', 'dashboard', 'frontend')
const DIST = join(DASHBOARD, 'dist')
const DIST_MSW = join(DASHBOARD, 'dist-msw')
const TEXT_SUFFIXES = new Set(['.js', '.css', '.html', '.json', '.map', '.svg', '.txt'])

function filesUnder(dir: string): string[] {
  const out: string[] = []
  for (const entry of readdirSync(dir, { withFileTypes: true })) {
    const full = join(dir, entry.name)
    if (entry.isDirectory()) out.push(...filesUnder(full))
    else if (TEXT_SUFFIXES.has(entry.name.slice(entry.name.lastIndexOf('.')))) out.push(full)
  }
  return out.sort()
}

function filesMentioning(dir: string, needle: string): string[] {
  return filesUnder(dir).filter((file) => readFileSync(file, 'utf8').includes(needle))
}

// A list row: a direct div child of the section that carries a mode chip.
const WAITING_CARDS = '[data-testid="home-waiting-section"] > div:has(.cmp-mode-chip)'
const RUN_CARDS = '[data-testid="home-progress-section"] > div:has(.cmp-mode-chip)'
const RUN_BUTTONS = '[data-testid^="home-open-run-"]'

async function withState(page: import('@playwright/test').Page, state: State): Promise<void> {
  await openScreen(page, '/', { scenario: home[state] })
}

test('error shows the load-error banner while identity stays ok', async ({ page }) => {
  await withState(page, 'error')
  await expect(page.getByTestId('home-load-error')).toBeVisible()
  await expect(page.getByTestId('home-load-error')).toHaveText('Could not load Home.')
  // identity and capabilities stay ok, so the greeting still resolves
  await expect(page.getByTestId('home-greeting')).toContainText('Hi Ann.')
  await expect(page.getByTestId('home-greeting')).toContainText(
    'What should the factory build next?',
  )
})

test('empty shows both empty texts and no rows', async ({ page }) => {
  await withState(page, 'empty')
  await expect(page.getByTestId('home-waiting-empty')).toBeVisible()
  await expect(page.getByTestId('home-progress-empty')).toBeVisible()
  await expect(page.locator(WAITING_CARDS)).toHaveCount(0)
  await expect(page.locator(RUN_CARDS)).toHaveCount(0)
  await expect(page.getByTestId('home-load-error')).toHaveCount(0)
})

test('busy shows three waiting cards, three run cards and live sidebar activity', async ({
  page,
}) => {
  await withState(page, 'busy')
  await expect(page.locator(WAITING_CARDS)).toHaveCount(3)
  await expect(page.locator(RUN_BUTTONS)).toHaveCount(3)
  // the swarm runs surface the criteria/agents/claims summary
  await expect(page.getByTestId('home-swarm-summary')).toBeVisible()
  // live agent connections feed the sidebar indicator
  const agents = await page.getByTestId('agents-online').innerText()
  expect(Number(/(\d+)/.exec(agents)?.[1])).toBeGreaterThan(0)
  // several chat threads feed the sidebar chat list
  await expect(page.locator('[data-testid^="chat-row-"]').first()).toBeVisible()
})

test('ok is clean again after another state ran on the same page', async ({ page }) => {
  await withState(page, 'busy')
  await expect(page.locator(WAITING_CARDS)).toHaveCount(3)
  await withState(page, 'ok')
  // the T1501 ok state: two waiting decisions, three running runs
  await expect(page.getByTestId('home-load-error')).toHaveCount(0)
  await expect(page.locator(WAITING_CARDS)).toHaveCount(2)
  await expect(page.locator(RUN_BUTTONS)).toHaveCount(3)
  await expect(page.getByTestId('home-waiting-empty')).toHaveCount(0)
  await expect(page.getByTestId('home-progress-empty')).toHaveCount(0)
})

test('the production build carries no scenario hook', () => {
  expect(
    existsSync(DIST),
    'interfaces/dashboard/frontend/dist is missing — build it first: npm run build -w sdlc-dashboard (check_ui builds it before fidelity)',
  ).toBe(true)
  expect(
    filesMentioning(DIST, '__krokerScenario'),
    'production files that reference __krokerScenario',
  ).toEqual([])
})

test('the msw build carries the scenario hook (guard against a vacuous pass)', () => {
  expect(existsSync(DIST_MSW), 'dist-msw is missing — check_ui builds it for the msw tier').toBe(
    true,
  )
  const hits = filesMentioning(DIST_MSW, '__krokerScenario')
  expect(
    hits.length,
    'dist-msw must wire window.__krokerScenario, or the production grep passes vacuously',
  ).toBeGreaterThan(0)
})
