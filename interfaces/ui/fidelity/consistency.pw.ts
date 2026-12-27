import { expect, test, type Page } from '@playwright/test'
import { expectToken, openScreen } from './harness'
import type { Scenario } from './fixtures'
import { automationsOk, automationsOkEmpty, automationsOkError } from './fixtures/automations'
import { artifacts, artifactsEmpty, artifactsError } from './fixtures/artifacts'
import { brainDocs } from './fixtures/brain-docs'
import { chat } from './fixtures/chat'
import { compareScreens, compareScreensError } from './fixtures/compare'
import { connectedAgentsEmpty, connectedAgentsError } from './fixtures/connected-agents'
import { factoryFrame } from './fixtures/factory-frame'
import { factoryAgentsError } from './fixtures/factory-agents'
import {
  factoryHarnesses,
  factoryHarnessesEmpty,
  factoryHarnessesError,
} from './fixtures/factory-harnesses'
import { factoryPipelineError } from './fixtures/factory-pipeline'
import { graphs, graphsError } from './fixtures/graphs'
import { home } from './fixtures/home'
import { inbox } from './fixtures/inbox'
import {
  labExperiments,
  labExperimentsEmpty,
  labExperimentsError,
} from './fixtures/lab-experiments'
import { metricsOk, metricsOkError } from './fixtures/metrics'
import { run } from './fixtures/run'
import { settingsOk, settingsOkError } from './fixtures/settings'
import { work } from './fixtures/work'

// T2202: the visual consistency sweep (v14 §0, §3; ladder T2202). C1 pins
// the PageHeader contract on every K2 route, C2 pins StateNote on every
// screen-, tab- and panel-level state line, C3 walks keyboard focus inside
// <main>, C4 pins the Brain tab colours. Both themes for C1 and C2; dark
// only for C3. Problems collect per test, named by route.

const sid = (testid: string) => `[data-testid="${testid}"]`

type Theme = 'dark' | 'light'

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

interface Route {
  path: string
  loaded: string
  scenario: Scenario
  label: string
  /** The offset row: 24px on these screens, 28px on the others. */
  offset?: 24 | 28
  subtitle?: boolean
  tab?: string
  waitUntil?: 'load'
}

const CHAIN_RUN = 'run_cards_01'
const RUNS_THREAD = 'thr_retry_linear'

const K2_ROUTES: Route[] = [
  {
    path: '/automations',
    loaded: 'automations-view',
    scenario: automationsOk.ok,
    label: 'automations',
    offset: 28,
    subtitle: true,
  },
  {
    path: '/settings/people',
    loaded: 'settings-view',
    scenario: settingsOk.ok,
    label: 'settings',
    offset: 28,
    subtitle: true,
  },
  {
    path: '/factory',
    loaded: 'factory-pipeline-tab',
    scenario: factoryFrame.draft,
    label: 'factory',
    offset: 24,
    subtitle: true,
  },
  {
    path: '/inbox',
    loaded: 'inbox-list-pane',
    scenario: inbox.ok,
    label: 'inbox',
    offset: 28,
    subtitle: true,
  },
  {
    path: '/compare',
    loaded: 'compare-view',
    scenario: compareScreens.ok,
    label: 'compare',
    offset: 28,
  },
  {
    path: '/graphs',
    loaded: 'graphs-view',
    scenario: graphs.ok,
    label: 'graphs',
    offset: 28,
    subtitle: true,
  },
  {
    path: '/artifacts',
    loaded: 'artifacts-list',
    scenario: artifacts.ok,
    label: 'artifacts',
    offset: 24,
    subtitle: true,
  },
  {
    path: '/work',
    loaded: 'p7-work-view',
    scenario: work.ok,
    label: 'work',
    offset: 28,
    subtitle: true,
  },
  {
    path: '/interfaces',
    loaded: 'if-view',
    scenario: compareScreens.ok,
    label: 'interfaces',
    offset: 28,
    subtitle: true,
  },
  {
    path: '/brain',
    loaded: 'brain-documents-tab',
    scenario: brainDocs.ok,
    label: 'brain',
    offset: 24,
    subtitle: true,
  },
  {
    path: '/lab',
    loaded: 'lab-experiments-tab',
    scenario: labExperiments.ok,
    label: 'lab',
    offset: 24,
    subtitle: true,
  },
  {
    path: '/metrics',
    loaded: 'metrics-lede',
    scenario: metricsOk.ok,
    label: 'metrics',
    offset: 28,
    subtitle: true,
  },
  {
    path: `/runs/${CHAIN_RUN}?tab=board`,
    loaded: 'p7-run-view',
    scenario: run.waiting,
    label: 'run board',
  },
]

const FOCUS_ROUTES: Route[] = [
  ...K2_ROUTES,
  { path: '/home', loaded: 'home-greeting', scenario: home.ok, label: 'home' },
  {
    path: '/settings/my-agents',
    loaded: 'settings-view',
    scenario: settingsOk.ok,
    label: 'settings my agents',
  },
  { path: `/chat/${RUNS_THREAD}`, loaded: 'p7-chat-view', scenario: chat.ok, label: 'chat' },
  { path: `/runs/${CHAIN_RUN}`, loaded: 'p7-run-view', scenario: run.waiting, label: 'run view' },
]

const sweepTimeout = () => test.setTimeout(240_000)

async function open(
  page: Page,
  route: Route,
  theme: Theme,
  scenarioOverride?: Scenario,
): Promise<Page> {
  await openScreen(page, `#${route.path}`, {
    app: 'dashboard',
    scenario: scenarioOverride ?? route.scenario,
    theme,
    waitUntil: route.waitUntil,
  })
  await page.locator(sid(route.loaded)).first().waitFor({ state: 'visible' })
  return page
}

// --- C1: the PageHeader contract -------------------------------------------

test.describe('C1 page headers', () => {
  for (const theme of ['dark', 'light'] as const) {
    // clause: CONSOLE-57
    test(`C1 the K2 titles ride PageHeader in the ${theme} theme`, async ({ page }) => {
      sweepTimeout()
      const { attempt, problems } = collector()
      for (const route of K2_ROUTES) {
        await attempt(`C1 ${route.label} (${route.path}, ${theme})`, async () => {
          await open(page, route, theme)
          const title = page.locator('.cmp-page-header h1').first()
          await expect(title, `C1 ${route.path}: the title is the PageHeader h1`).toBeVisible()
          const style = await title.evaluate((el) => {
            const s = getComputedStyle(el)
            const main = document.querySelector('main')
            const top = el.getBoundingClientRect().top - (main?.getBoundingClientRect().top ?? 0)
            return { size: s.fontSize, weight: s.fontWeight, top: Math.round(top) }
          })
          expect(style.size, `C1 ${route.path}: the title is 24px`).toBe('24px')
          expect(style.weight, `C1 ${route.path}: the title weighs 600`).toBe('600')
          await expectToken(title, 'color', '--ink-primary')
          if (route.offset) {
            expect(style.top, `C1 ${route.path}: the title sits ${route.offset}px under main`).toBe(
              route.offset,
            )
          }
          if (route.subtitle) {
            const subtitle = page.locator('.cmp-page-header .subtitle').first()
            await expect(subtitle, `C1 ${route.path}: the screen keeps its subtitle`).toBeVisible()
            const sub = await subtitle.evaluate((el) => {
              const s = getComputedStyle(el)
              return { size: s.fontSize }
            })
            expect(sub.size, `C1 ${route.path}: the subtitle is 13.5px`).toBe('13.5px')
            await expectToken(subtitle, 'color', '--ink-secondary')
          }
        })
      }
      expect(problems, `C1 gaps (${theme})`).toEqual([])
    })
  }
})

// --- C2: the StateNote contract ---------------------------------------------

interface StateProbe {
  label: string
  path: string
  loaded: string
  testid: string
  kind: 'loading' | 'empty' | 'error'
  scenario: Scenario
  waitUntil?: 'load'
}

function delayed(ok: Scenario, mainGet: string, ms = 1500): Scenario {
  // Holds the screen's main read so the loading line shows while the rest
  // of the page renders.
  const reads = ok as Record<string, { body?: unknown } | undefined>
  const entry = reads[mainGet]
  return { ...ok, [mainGet]: { status: 200, body: entry?.body, delayMs: ms } }
}

/** The screen's ok reads with one of them failing. */
function failing(ok: Scenario, read: keyof Scenario): Scenario {
  return { ...ok, [read]: { status: 500, body: { detail: 'down for the sweep' } } }
}

const PROBES: StateProbe[] = [
  {
    label: 'factory harnesses',
    path: '/factory?tab=harnesses',
    loaded: 'factory-harnesses-tab',
    testid: 'harnesses-loading',
    kind: 'loading',
    scenario: delayed(factoryHarnesses.ok, 'GET /harnesses', 20_000),
    waitUntil: 'load',
  },
  {
    label: 'factory harnesses',
    path: '/factory?tab=harnesses',
    loaded: 'factory-harnesses-tab',
    testid: 'harnesses-empty',
    kind: 'empty',
    scenario: factoryHarnessesEmpty,
  },
  {
    label: 'factory harnesses',
    path: '/factory?tab=harnesses',
    loaded: 'factory-harnesses-tab',
    testid: 'harnesses-error',
    kind: 'error',
    scenario: factoryHarnessesError,
  },
  {
    label: 'connected agents',
    path: '/factory?tab=connected-agents',
    loaded: 'connected-agents-view',
    testid: 'agents-empty',
    kind: 'empty',
    scenario: connectedAgentsEmpty,
  },
  {
    label: 'connected agents',
    path: '/factory?tab=connected-agents',
    loaded: 'connected-agents-view',
    testid: 'agents-error',
    kind: 'error',
    scenario: connectedAgentsError,
  },
  {
    label: 'factory agents',
    path: '/factory?tab=agents',
    loaded: 'factory-agents-tab',
    testid: 'factory-agents-error',
    kind: 'error',
    scenario: factoryAgentsError,
  },
  {
    label: 'factory pipeline',
    path: '/factory',
    loaded: 'factory-pipeline-tab',
    testid: 'pipelines-error',
    kind: 'error',
    scenario: factoryPipelineError,
  },
  {
    label: 'lab',
    path: '/lab',
    loaded: 'lab-experiments-tab',
    testid: 'lab-experiments-empty',
    kind: 'empty',
    scenario: labExperimentsEmpty,
  },
  {
    label: 'lab',
    path: '/lab',
    loaded: 'lab-experiments-tab',
    testid: 'lab-experiments-error',
    kind: 'error',
    scenario: labExperimentsError,
  },
  {
    label: 'automations',
    path: '/automations',
    loaded: 'automations-view',
    testid: 'automations-empty',
    kind: 'empty',
    scenario: automationsOkEmpty,
  },
  {
    label: 'automations',
    path: '/automations',
    loaded: 'automations-view',
    testid: 'automations-error',
    kind: 'error',
    scenario: automationsOkError,
  },
  {
    label: 'artifacts',
    path: '/artifacts',
    loaded: 'artifacts-lede',
    testid: 'artifacts-empty',
    kind: 'empty',
    scenario: artifactsEmpty,
  },
  {
    label: 'artifacts',
    path: '/artifacts',
    loaded: 'artifacts-lede',
    testid: 'artifacts-error',
    kind: 'error',
    scenario: artifactsError,
  },
  {
    label: 'compare',
    path: '/compare',
    loaded: 'compare-view',
    testid: 'cmp-error',
    kind: 'error',
    scenario: compareScreensError,
  },
  {
    label: 'metrics',
    path: '/metrics',
    loaded: 'metrics-lede',
    testid: 'kpi-error',
    kind: 'error',
    scenario: metricsOkError,
  },
  {
    label: 'graphs',
    path: '/graphs',
    loaded: 'graphs-view',
    testid: 'graphs-load-error',
    kind: 'error',
    scenario: graphsError,
  },
  {
    label: 'work',
    path: '/work',
    loaded: 'p7-work-view',
    testid: 'work-load-error',
    kind: 'error',
    scenario: failing(work.ok, 'GET /runs'),
  },
  {
    label: 'inbox',
    path: '/inbox',
    loaded: 'p7-inbox-view',
    testid: 'inbox-load-error',
    kind: 'error',
    scenario: failing(inbox.ok, 'GET /decisions'),
  },
  {
    label: 'settings members',
    path: '/settings/members',
    loaded: 'settings-view',
    testid: 'members-error',
    kind: 'error',
    scenario: settingsOkError,
  },
  {
    label: 'chat',
    path: '/chat/thr_retry_linear',
    loaded: 'p7-chat-view',
    testid: 'chat-error',
    kind: 'error',
    scenario: failing(chat.ok, 'GET /chat/threads/{thread_id}'),
  },
  {
    label: 'run view',
    path: `/runs/${CHAIN_RUN}`,
    loaded: 'p7-run-view',
    testid: 'run-error',
    kind: 'error',
    scenario: failing(run.waiting, 'GET /runs/{run_id}'),
  },
]

test.describe('C2 state notes', () => {
  for (const theme of ['dark', 'light'] as const) {
    for (const probe of PROBES) {
      test(`C2 ${probe.label} ${probe.kind} (${theme})`, async ({ page }) => {
        test.setTimeout(30_000)
        await open(
          page,
          {
            path: probe.path,
            loaded: probe.loaded,
            scenario: probe.scenario,
            label: probe.label,
            waitUntil: probe.waitUntil,
          },
          theme,
        )
        const note = page.locator(sid(probe.testid))
        await expect(note, `C2 ${probe.path}: the ${probe.kind} line renders`).toBeVisible({
          timeout: 8000,
        })
        expect(
          await note.getAttribute('data-state'),
          `C2 ${probe.path}: data-state is ${probe.kind}`,
        ).toBe(probe.kind)
        const wantedRole =
          probe.kind === 'loading' ? 'status' : probe.kind === 'error' ? 'alert' : null
        expect(
          await note.getAttribute('role'),
          `C2 ${probe.path}: the ${probe.kind} line's role`,
        ).toBe(wantedRole)
        const size = await note.evaluate((el) => getComputedStyle(el).fontSize)
        expect(size, `C2 ${probe.path}: the note is 13px`).toBe('13px')
        await expectToken(note, 'color', probe.kind === 'error' ? '--status-failed' : '--ink-muted')
      })
    }
  }
})

// --- C3: keyboard focus ------------------------------------------------------

test.describe('C3 focus visibility', () => {
  test('C3 every focusable control inside main shows focus (dark)', async ({ page }) => {
    sweepTimeout()
    const { attempt, problems } = collector()
    for (const route of FOCUS_ROUTES) {
      await attempt(`C3 ${route.label} (${route.path})`, async () => {
        await open(page, route, 'dark')
        await page.evaluate(() => (document.querySelector('main') as HTMLElement).focus())
        const seen = await page.evaluate(async () => {
          const main = document.querySelector('main')
          if (!main) return ['no <main> in the shell']
          const controls = Array.from(
            main.querySelectorAll(
              'a[href], button, input, select, textarea, [tabindex]:not([tabindex="-1"])',
            ),
          ).filter((el) => {
            const html = el as HTMLElement
            if (html.getAttribute('disabled') !== null) return false
            if (html.getAttribute('aria-hidden') === 'true') return false
            return html.getClientRects().length > 0
          })
          const problems: string[] = []
          let stops = 0
          const focused = (el: Element) => document.activeElement === el
          for (const el of controls) {
            if (stops >= 40) break
            const chain = [el, el.parentElement, el.parentElement?.parentElement].filter(
              (node): node is Element => Boolean(node),
            )
            const borders = () => chain.map((node) => getComputedStyle(node).borderTopColor)
            // a graph edge is an SVG line: its focus shows on the stroke
            const line = el.querySelector('.vue-flow__edge-path')
            const stroke = () =>
              line ? `${getComputedStyle(line).stroke} ${getComputedStyle(line).strokeWidth}` : ''
            ;(el as HTMLElement).blur()
            const before = borders()
            const strokeBefore = stroke()
            ;(el as HTMLElement).focus()
            if (!focused(el)) continue
            stops += 1
            const showsOutline = chain.slice(0, 2).some((node) => {
              const s = getComputedStyle(node)
              return s.outlineStyle !== 'none' && parseFloat(s.outlineWidth) > 0
            })
            const borderChanged = borders().some((colour, i) => colour !== before[i])
            if (!showsOutline && !borderChanged && stroke() === strokeBefore) {
              const name = (el.getAttribute('aria-label') ?? el.textContent ?? el.tagName).trim()
              problems.push(`${name || el.tagName} (${el.tagName.toLowerCase()})`)
            }
            ;(el as HTMLElement).blur()
          }
          return problems
        })
        expect(seen, `C3 ${route.path}: controls with no visible focus`).toEqual([])
      })
    }
    expect(problems, 'C3 gaps').toEqual([])
  })
})

// --- C4: the Brain tab colours ----------------------------------------------

test.describe('C4 brain tabs', () => {
  for (const theme of ['dark', 'light'] as const) {
    test(`C4 brain idle tabs read ink-secondary, selected ink-primary (${theme})`, async ({
      page,
    }) => {
      sweepTimeout()
      const { attempt, problems } = collector()
      await attempt(`C4 brain tabs (${theme})`, async () => {
        await open(
          page,
          { path: '/brain', loaded: 'brain-documents-tab', scenario: brainDocs.ok, label: 'brain' },
          theme,
        )
        const selected = page.locator(sid('brain-tab-documents'))
        const idle = page.locator(sid('brain-tab-edits'))
        await expect(selected).toBeVisible()
        await expect(idle).toBeVisible()
        await expectToken(selected, 'color', '--ink-primary')
        await expectToken(idle, 'color', '--ink-secondary')
      })
      expect(problems, `C4 gaps (${theme})`).toEqual([])
    })
  }
})
