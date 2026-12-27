import { expect, test, type Page } from '@playwright/test'
import { openScreen } from './harness'
import type { Scenario } from './fixtures'
import { automationsOk } from './fixtures/automations'
import { brainDocs } from './fixtures/brain-docs'
import { chat } from './fixtures/chat'
import { compareScreens } from './fixtures/compare'
import { connectedAgents } from './fixtures/connected-agents'
import { design } from './fixtures/design'
import { agentBuilder } from './fixtures/agent-builder'
import { factoryFrame } from './fixtures/factory-frame'
import { factoryAgents } from './fixtures/factory-agents'
import { factoryPipeline } from './fixtures/factory-pipeline'
import { factoryHarnesses } from './fixtures/factory-harnesses'
import { graphs } from './fixtures/graphs'
import { inbox } from './fixtures/inbox'
import { labExperiments } from './fixtures/lab-experiments'
import { metricsOk } from './fixtures/metrics'
import { run } from './fixtures/run'
import { settingsOk } from './fixtures/settings'
import { swarmBoard } from './fixtures/swarm-board'
import { swarmLeft } from './fixtures/swarm-left'
import { work } from './fixtures/work'
import { artifacts } from './fixtures/artifacts'

// T2203: the desktop-widths sweep (NFR-P7-13, D3). Load each route once at
// 1920, then resize 1440 / 1280 / 1024 and check, per width: W1 no
// horizontal page scroll and nothing pushed past the right edge; W2 no
// crushed text (a ≥8-char run in a box narrower than 60px that is ≥4 lines
// tall). W3 measures the centre columns at 1280 and 1024; W4 checks the
// shell navigation. Dark only; problems collect per test, named by route
// and width.

const sid = (testid: string) => `[data-testid="${testid}"]`
const WIDTHS = [1920, 1440, 1280, 1024] as const

const CHAIN_RUN = 'feature-billing-rate-limit'
const CHAT_THREAD = 'thr_retry_linear'

interface Route {
  path: string
  loaded: string
  label: string
  scenario: Scenario
  tab?: string
}

const swarmScenario: Scenario = { ...swarmLeft.ok, ...swarmBoard.ok }

const ROUTES: Route[] = [
  { path: '/home', loaded: 'home-greeting', label: 'home', scenario: {} },
  { path: '/inbox', loaded: 'inbox-list-pane', label: 'inbox', scenario: inbox.ok },
  { path: '/work', loaded: 'p7-work-view', label: 'work', scenario: work.ok },
  { path: `/chat/${CHAT_THREAD}`, loaded: 'p7-chat-view', label: 'chat', scenario: chat.ok },
  { path: `/runs/${CHAIN_RUN}`, loaded: 'p7-run-view', label: 'run view', scenario: run.waiting },
  {
    path: `/runs/run_cards_01?tab=board`,
    loaded: 'run-board-columns',
    label: 'run board',
    scenario: run.waiting,
  },
  {
    path: `/runs/feature-search-dark-launch`,
    loaded: 'swarm-run-view',
    label: 'swarm view',
    scenario: swarmScenario,
  },
  { path: '/artifacts', loaded: 'artifacts-list', label: 'artifacts', scenario: artifacts.ok },
  { path: '/brain', loaded: 'brain-documents-tab', label: 'brain', scenario: brainDocs.ok },
  {
    path: '/factory',
    loaded: 'factory-pipeline-tab',
    label: 'factory pipeline',
    scenario: { ...factoryFrame.draft, ...factoryPipeline.ok },
  },
  {
    path: '/factory?tab=agents',
    loaded: 'factory-agents-tab',
    label: 'factory agents',
    scenario: { ...factoryFrame.draft, ...factoryAgents.ok },
  },
  {
    path: '/factory?tab=harnesses',
    loaded: 'factory-harnesses-tab',
    label: 'factory harnesses',
    scenario: { ...factoryFrame.draft, ...factoryHarnesses.ok },
  },
  {
    path: '/factory?tab=connected-agents',
    loaded: 'connected-agents-view',
    label: 'factory connected agents',
    scenario: { ...factoryFrame.draft, ...connectedAgents.ok },
  },
  { path: '/lab', loaded: 'lab-experiments-tab', label: 'lab', scenario: labExperiments.ok },
  {
    path: '/lab?tab=islands',
    loaded: 'lab-islands-tab',
    label: 'lab islands',
    scenario: labExperiments.ok,
    tab: 'lab-tab-islands',
  },
  {
    path: '/lab?tab=case-sets',
    loaded: 'lab-case-sets-tab',
    label: 'lab case sets',
    scenario: labExperiments.ok,
    tab: 'lab-tab-case-sets',
  },
  {
    path: '/lab?tab=rules',
    loaded: 'lab-rules-tab',
    label: 'lab rules',
    scenario: labExperiments.ok,
    tab: 'lab-tab-rules',
  },
  {
    path: '/lab?tab=health',
    loaded: 'lab-health-tab',
    label: 'lab health',
    scenario: labExperiments.ok,
    tab: 'lab-tab-health',
  },
  {
    path: '/automations',
    loaded: 'automations-view',
    label: 'automations',
    scenario: automationsOk.ok,
  },
  { path: '/metrics', loaded: 'metrics-lede', label: 'metrics', scenario: metricsOk.ok },
  { path: '/compare', loaded: 'compare-view', label: 'compare', scenario: compareScreens.ok },
  { path: '/interfaces', loaded: 'if-view', label: 'interfaces', scenario: {} },
  { path: '/graphs', loaded: 'graphs-view', label: 'graphs', scenario: graphs.ok },
]

const SETTINGS_SECTIONS = [
  'members',
  'deciders',
  'connected-resources',
  'quotas',
  'tool-access',
  'brain-spaces',
  'people',
  'integrations',
  'models-keys',
  'data',
  'organization',
  'my-agents',
  'preferences',
]
const GRAPH_SHA = 'sha256:d51af19e7c0b4a2e9f63b8d15c07e4a2b91f6c8d3e7a504b9c2d1e0f8a7b6c5d'
ROUTES.push({
  path: `/graphs/${GRAPH_SHA}`,
  loaded: 'design-canvas',
  label: 'graph editor',
  scenario: design.ok,
})

for (const section of SETTINGS_SECTIONS) {
  ROUTES.push({
    path: `/settings/${section}`,
    loaded: 'settings-view',
    label: `settings ${section}`,
    scenario: settingsOk.ok,
  })
}

async function openRoute(page: Page, route: Route): Promise<void> {
  // a hash change alone keeps the document, and with it the last route's data
  await page.goto('about:blank')
  await openScreen(page, `/#${route.path}`, {
    app: 'dashboard',
    scenario: route.scenario,
    theme: 'dark',
  })
  if (route.tab) await page.locator(sid(route.tab)).click()
  await page
    .locator(sid(route.loaded))
    .first()
    .waitFor({ state: 'visible', timeout: 8000 })
    .catch(() => {
      throw new Error(`the content never loaded (no ${route.loaded} within 8 s)`)
    })
}

interface WidthCheck {
  problems: string[]
}

async function widthProblems(page: Page, width: number): Promise<WidthCheck> {
  return page.evaluate((vw) => {
    const problems: string[] = []
    const name = (el: Element): string => {
      const testid = el.getAttribute('data-testid')
      const text = (el.textContent ?? '').trim().slice(0, 24)
      return `${el.tagName.toLowerCase()}${testid ? `[${testid}]` : ''}${text ? ` “${text}”` : ''}`
    }
    const doc = document.documentElement
    if (doc.scrollWidth > vw + 1) {
      problems.push(`the page scrolls horizontally (${doc.scrollWidth} > ${vw})`)
    }
    const clipped: string[] = []
    const walk = (el: Element): void => {
      for (const child of Array.from(el.children)) walk(child)
      const html = el as HTMLElement
      if (html.tagName === 'SCRIPT' || html.tagName === 'STYLE') return
      if (html.closest('.vue-flow')) return
      const r = html.getBoundingClientRect()
      if (r.width < 2 || r.height < 2) return
      const style = getComputedStyle(html)
      if (style.visibility === 'hidden' || style.display === 'none') return
      if (parseFloat(style.opacity) === 0) return
      if (r.right > vw + 2) {
        let a: HTMLElement | null = html.parentElement
        let scrolled = false
        while (a && a !== document.body) {
          const as = getComputedStyle(a)
          if (/(auto|scroll)/.test(as.overflowX) && a.scrollWidth > a.clientWidth) {
            scrolled = true
            break
          }
          a = a.parentElement
        }
        if (!scrolled) problems.push(`${name(html)} reaches ${Math.round(r.right)}, past ${vw}`)
      }
      for (
        let a: HTMLElement | null = html.parentElement;
        a && a !== document.body;
        a = a.parentElement
      ) {
        const as = getComputedStyle(a)
        if (
          as.overflowX === 'hidden' &&
          a.scrollWidth > a.clientWidth + 2 &&
          r.right > a.getBoundingClientRect().right + 2
        ) {
          const ellipsis = style.textOverflow === 'ellipsis' || as.textOverflow === 'ellipsis'
          const hasOwnText = Array.from(html.childNodes).some(
            (n) => n.nodeType === 3 && (n.textContent ?? '').trim().length > 0,
          )
          const interactive = html.matches('button, a, input, select, textarea')
          if (!ellipsis && (hasOwnText || interactive)) clipped.push(name(html))
          break
        }
      }
      if (
        style.overflowX === 'hidden' &&
        html.scrollWidth > html.clientWidth + 2 &&
        r.right > html.getBoundingClientRect().right + 2
      ) {
        const hasOwnText = Array.from(html.childNodes).some(
          (n) => n.nodeType === 3 && (n.textContent ?? '').trim().length > 0,
        )
        if (hasOwnText || html.matches('button, a, input, select, textarea')) {
          clipped.push(`self ${name(html)}`)
        }
      }
      // W2 crushed text: a leaf text run of 8+ chars in a box narrower than
      // 60px that is 4+ lines tall.
      const isCell = html.tagName === 'TD' || html.tagName === 'TH'
      const leaf = html.children.length === 0
      const text = (html.textContent ?? '').trim()
      // vertical column headings are a chart's own layout, not a crush
      const upright = style.writingMode === 'horizontal-tb'
      if (upright && (leaf || isCell) && text.length >= 8 && r.width < 60) {
        const lh =
          style.lineHeight === 'normal'
            ? parseFloat(style.fontSize) * 1.2
            : parseFloat(style.lineHeight)
        if (lh > 0 && r.height >= lh * 4) {
          problems.push(
            `crushed text “${text.slice(0, 24)}” in a ${Math.round(r.width)}×${Math.round(r.height)} box`,
          )
        }
      }
    }
    walk(document.body)
    for (const c of clipped.slice(0, 8)) problems.push(`cut off without ellipsis: ${c}`)
    return { problems }
  }, width)
}

test.describe('W1+W2 widths', () => {
  for (const route of ROUTES) {
    // clause: CONSOLE-58
    test(`W1+W2 ${route.label} holds at 1920, 1440, 1280 and 1024`, async ({ page }) => {
      test.setTimeout(90_000)
      const problems: string[] = []
      await openRoute(page, route)
      for (const width of WIDTHS) {
        await page.setViewportSize({ width, height: 900 })
        await page.waitForTimeout(120)
        const { problems: found } = await widthProblems(page, width)
        for (const problem of found) problems.push(`${route.label} at ${width}: ${problem}`)
      }
      expect(problems, 'W1/W2 width gaps').toEqual([])
    })
  }
})

// --- W3: the centre columns keep room ---------------------------------------

interface ColumnProbe {
  route: Route
  columns?: Array<{ name: string; testid?: string; klass?: string; min: number }>
  boards?: Array<{ name: string; columns: string }>
}

const W3_ROUTES: Array<ColumnProbe> = [
  {
    route: {
      path: `/runs/feature-search-dark-launch`,
      loaded: 'swarm-run-view',
      label: 'swarm view',
      scenario: swarmScenario,
    },
    columns: [{ name: 'swarm centre', testid: 'swarm-centre', min: 440 }],
    boards: [{ name: 'swarm task board', columns: '[data-testid="swarm-board"] .column' }],
  },
  {
    route: {
      path: `/runs/${CHAIN_RUN}`,
      loaded: 'p7-run-view',
      label: 'run view',
      scenario: run.waiting,
    },
    columns: [{ name: 'run graph canvas', testid: 'run-graph-canvas', min: 340 }],
  },
  {
    route: {
      path: '/factory?tab=agents',
      loaded: 'factory-agents-tab',
      label: 'factory agents',
      scenario: { ...factoryFrame.draft, ...factoryAgents.ok },
    },
    columns: [{ name: 'agent settings column', testid: 'agent-detail', min: 440 }],
  },
  {
    route: {
      path: '/factory',
      loaded: 'factory-pipeline-tab',
      label: 'factory pipeline',
      scenario: { ...factoryFrame.draft, ...factoryPipeline.ok },
    },
    columns: [
      { name: 'phase area', klass: '.phases', min: 400 },
      { name: 'phase column Understand', testid: 'phase-understand', min: 140 },
      { name: 'phase column Build', testid: 'phase-build', min: 140 },
    ],
  },
  {
    route: {
      path: '/artifacts',
      loaded: 'artifacts-list',
      label: 'artifacts',
      scenario: artifacts.ok,
    },
    columns: [{ name: 'artifacts list column', testid: 'artifacts-list', min: 320 }],
  },
  {
    route: { path: '/inbox', loaded: 'inbox-list-pane', label: 'inbox', scenario: inbox.ok },
    columns: [{ name: 'inbox decision detail', testid: 'inbox-detail-pane', min: 400 }],
  },
  {
    route: {
      path: `/chat/${CHAT_THREAD}`,
      loaded: 'p7-chat-view',
      label: 'chat',
      scenario: chat.ok,
    },
    columns: [{ name: 'chat message column', testid: 'chat-messages', min: 420 }],
  },
  {
    route: {
      path: '/brain',
      loaded: 'brain-documents-tab',
      label: 'brain',
      scenario: brainDocs.ok,
    },
    // the document column has no testid: it is the parent of brain-doc-body
    columns: [{ name: 'brain document column', klass: '.doc-body-parent', min: 360 }],
  },
  {
    route: {
      path: `/graphs/${GRAPH_SHA}`,
      loaded: 'design-canvas',
      label: 'graph editor',
      scenario: design.ok,
    },
    columns: [{ name: 'graph editor canvas', testid: 'design-canvas', min: 400 }],
  },
  {
    route: {
      path: `/runs/run_cards_01?tab=board`,
      loaded: 'run-board-columns',
      label: 'run board',
      scenario: run.waiting,
    },
    boards: [{ name: 'run board', columns: '[data-testid="run-board-columns"] > *' }],
  },
  {
    route: { path: '/work', loaded: 'p7-work-view', label: 'work', scenario: work.ok },
    boards: [{ name: 'work board', columns: '[data-testid^="work-col-"]' }],
  },
]

test.describe('W3 centre columns', () => {
  test('W3 the centre columns keep room at 1280 and 1024', async ({ page }) => {
    test.setTimeout(240_000)
    const problems: string[] = []
    for (const probe of W3_ROUTES) {
      await openRoute(page, probe.route)
      for (const width of [1280, 1024]) {
        await page.setViewportSize({ width, height: 900 })
        await page.waitForTimeout(120)
        for (const column of probe.columns ?? []) {
          if (column.testid) {
            await page
              .locator(sid(column.testid))
              .first()
              .waitFor({ state: 'visible', timeout: 5000 })
              .catch(() => undefined)
          }
        }
        const found = await page.evaluate((columns) => {
          const out: Array<{ name: string; width: number; missing: boolean }> = []
          for (const column of columns) {
            let el: HTMLElement | null = null
            if (column.testid) el = document.querySelector(`[data-testid="${column.testid}"]`)
            else if (column.klass === '.phases') el = document.querySelector('.phases')
            else if (column.klass === '.doc-body-parent') {
              const body = document.querySelector('[data-testid="brain-doc-body"]')
              el = (body?.parentElement as HTMLElement) ?? null
            }
            out.push({
              name: column.name,
              width: el ? Math.round(el.getBoundingClientRect().width) : NaN,
              missing: !el,
            })
          }
          return { columns: out }
        }, probe.columns ?? [])
        for (const column of found.columns) {
          // D3: at 1280 the side panels keep their width, so the centre only
          // has to stay usable; the contract's minimum binds below 1280
          const wanted = probe.columns?.find((c) => c.name === column.name)?.min ?? 0
          const usable = column.name.startsWith('phase column') ? 125 : 300
          const min = width < 1280 ? wanted : Math.min(wanted, usable)
          if (column.missing) {
            problems.push(`${probe.route.label} at ${width}: ${column.name} not found`)
          } else {
            if (column.width < min) {
              problems.push(
                `${probe.route.label} at ${width}: ${column.name} is ${column.width}px, needs ${min}`,
              )
            }
          }
        }
        for (const board of probe.boards ?? []) {
          const widths = await page
            .locator(board.columns)
            .evaluateAll((els) => els.map((el) => Math.round(el.getBoundingClientRect().width)))
          if (!widths.length) {
            problems.push(`${probe.route.label} at ${width}: ${board.name} has no columns`)
          } else if (Math.min(...widths) < 125) {
            problems.push(
              `${probe.route.label} at ${width}: ${board.name} column shrinks to ${Math.min(...widths)}px`,
            )
          }
        }
      }
    }
    expect(problems, 'W3 gaps').toEqual([])
  })
})

// --- W4: the shell navigation ------------------------------------------------

test.describe('W4 shell navigation', () => {
  test('W4 the sidebar is in flow at 1280+ and a drawer at 1024', async ({ page }) => {
    test.setTimeout(120_000)
    const problems: string[] = []
    await openRoute(page, { path: '/home', loaded: 'home-greeting', label: 'home', scenario: {} })
    for (const width of [1920, 1440, 1280]) {
      await page.setViewportSize({ width, height: 900 })
      await page.waitForTimeout(120)
      const state = await page.evaluate(() => {
        const aside = document.querySelector('aside.cmp-console-sidebar')
        const toggle = document.querySelector('[data-testid="shell-nav-toggle"]')
        const main = document.querySelector('main')
        return {
          hasSidebar: aside !== null,
          sidebarX: aside ? Math.round(aside.getBoundingClientRect().x) : NaN,
          sidebarWidth: aside ? Math.round(aside.getBoundingClientRect().width) : NaN,
          hasToggle: toggle !== null,
          mainX: main ? Math.round(main.getBoundingClientRect().x) : NaN,
        }
      })
      if (!state.hasSidebar) problems.push(`home at ${width}: the sidebar is gone`)
      if (state.sidebarX !== 0)
        problems.push(`home at ${width}: the sidebar is not in flow (x=${state.sidebarX})`)
      if (state.sidebarWidth !== 260)
        problems.push(`home at ${width}: the sidebar is ${state.sidebarWidth}px, not 260`)
      if (state.hasToggle) problems.push(`home at ${width}: a nav toggle shows at 1280+`)
      if (state.mainX !== 260)
        problems.push(`home at ${width}: main starts at x=${state.mainX}, not 260`)
    }
    for (const width of [1024]) {
      await page.setViewportSize({ width, height: 900 })
      await page.waitForTimeout(200)
      const state = await page.evaluate(() => {
        const main = document.querySelector('main')
        return {
          mainX: main ? Math.round(main.getBoundingClientRect().x) : NaN,
          mainW: main ? Math.round(main.getBoundingClientRect().width) : NaN,
          vw: window.innerWidth,
        }
      })
      if (state.mainX !== 0) {
        problems.push(`home at ${width}: main starts at x=${state.mainX}, not 0`)
      }
      const toggle = page.locator(sid('shell-nav-toggle'))
      const visible = await toggle.isVisible().catch(() => false)
      if (!visible) {
        problems.push(`home at ${width}: shell-nav-toggle is not visible`)
      }
    }
    expect(problems, 'W4 width gaps').toEqual([])
  })
})

test('W4 the drawer opens, closes and hands focus back in the browser', async ({ page }) => {
  page.setDefaultTimeout(5000)
  await openRoute(page, { path: '/work', loaded: 'p7-work-view', label: 'work', scenario: work.ok })
  await page.setViewportSize({ width: 1024, height: 900 })
  const toggle = page.getByRole('button', { name: 'Open navigation' })
  const sidebar = page.locator('aside.cmp-console-sidebar')
  const backdrop = page.locator(sid('shell-nav-backdrop'))
  const link = page.locator(sid('sidebar-nav-inbox'))
  await expect(toggle).toHaveAttribute('aria-expanded', 'false')
  await expect(link).toBeHidden()
  const covered = await page.evaluate(() => {
    const t = document.querySelector('[data-testid="shell-nav-toggle"]')!.getBoundingClientRect()
    return [...document.querySelectorAll('main h1, main h2, main button, main a, main input')]
      .filter((el) => {
        const r = el.getBoundingClientRect()
        return (
          r.width && r.left < t.right && r.right > t.left && r.top < t.bottom && r.bottom > t.top
        )
      })
      .map((el) => (el.textContent ?? '').trim().slice(0, 24))
  })
  expect(covered, 'the toggle covers nothing').toEqual([])

  await toggle.click()
  await expect(sidebar).toBeInViewport()
  await expect(backdrop).toBeVisible()
  await page.keyboard.press('Escape')
  await expect(backdrop).toHaveCount(0)
  await expect(toggle).toBeFocused()

  await toggle.click()
  const size = page.viewportSize()!
  await backdrop.click({ position: { x: size.width - 20, y: size.height / 2 } })
  await expect(backdrop).toHaveCount(0)
  await expect(toggle).toBeFocused()

  await toggle.click()
  await link.click()
  await expect(backdrop).toHaveCount(0)
  await expect(page).toHaveURL(/#\/inbox/)
})

// --- W5: overlays fit a 1024 window ------------------------------------------

interface Overlay {
  name: string
  route: Route
  open: (page: Page) => Promise<void>
  surface: string
  action: string
}

const workRoute: Route = { path: '/work', loaded: 'work-board', label: 'work', scenario: work.ok }
const agentsRoute: Route = {
  path: '/factory?tab=agents',
  loaded: 'factory-agents-tab',
  label: 'factory agents',
  scenario: agentBuilder.ok,
}

const OVERLAYS: Overlay[] = [
  {
    name: 'command palette',
    route: workRoute,
    open: (page) => page.keyboard.press('Control+k'),
    surface: `${sid('palette-backdrop')} > div`,
    action: sid('palette-command'),
  },
  {
    name: 'new work modal',
    route: workRoute,
    open: (page) => page.locator(sid('work-new-btn')).click(),
    surface: sid('new-work-modal'),
    action: sid('new-work-submit'),
  },
  {
    name: 'new swarm form',
    route: workRoute,
    open: async (page) => {
      await page.locator(sid('work-new-btn')).click()
      await page.locator(sid('new-work-mode-swarm')).click()
    },
    surface: sid('new-work-modal'),
    action: sid('new-work-submit'),
  },
  {
    name: 'new agent modal',
    route: agentsRoute,
    open: (page) => page.locator(sid('new-agent-btn')).click(),
    surface: sid('new-agent-modal'),
    action: sid('new-agent-create'),
  },
  {
    name: 'agent builder overlay',
    route: agentsRoute,
    open: async (page) => {
      await page.locator(sid('agent-item-def_reviewer')).click()
      await page.locator(sid('agent-duplicate')).click()
    },
    surface: sid('agent-builder-modal'),
    action: sid('builder-primary'),
  },
  {
    name: 'chat dock on a run',
    route: {
      path: `/runs/${CHAIN_RUN}`,
      loaded: 'p7-run-view',
      label: 'run',
      scenario: run.waiting,
    },
    open: (page) => page.keyboard.press('Control+j'),
    surface: sid('chat-dock'),
    action: sid('chat-dock-open-full'),
  },
  {
    name: 'new graph modal',
    route: { path: '/graphs', loaded: 'graphs-view', label: 'graphs', scenario: graphs.ok },
    open: (page) => page.locator(sid('new-graph-card')).click(),
    surface: sid('new-graph-modal'),
    action: sid('new-graph-cancel'),
  },
]

for (const overlay of OVERLAYS) {
  test(`W5 ${overlay.name} fits a 1024 window`, async ({ page }) => {
    page.setDefaultTimeout(5000)
    await openRoute(page, overlay.route)
    await page.setViewportSize({ width: 1024, height: 700 })
    await overlay.open(page)
    const surface = page.locator(overlay.surface).first()
    await surface.waitFor({ state: 'visible' })
    const box = (await surface.boundingBox())!
    expect(box.x, 'left edge').toBeGreaterThanOrEqual(0)
    expect(box.x + box.width, 'right edge').toBeLessThanOrEqual(1025)
    const action = page.locator(overlay.action).first()
    await action.scrollIntoViewIfNeeded()
    await expect(action).toBeInViewport({ ratio: 0.99 })
  })
}
