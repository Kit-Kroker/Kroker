import { expect, test, type Page } from '@playwright/test'
import { openScreen } from './harness'
import { automationsOk } from './fixtures/automations'
import { brainDocs } from './fixtures/brain-docs'
import { chat } from './fixtures/chat'
import { compareScreens } from './fixtures/compare'
import { connectedAgents } from './fixtures/connected-agents'
import { design } from './fixtures/design'
import { factoryAgents } from './fixtures/factory-agents'
import { factoryFrame } from './fixtures/factory-frame'
import { factoryHarnesses } from './fixtures/factory-harnesses'
import { factoryPipeline } from './fixtures/factory-pipeline'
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

// T2204: the keyboard and names sweep (NFR-P7-12). K1/K2 walk every route's
// tab order on a fresh document; K3 traps each overlay; K4 the project
// switcher; K5 the chat dock; K6 the graph by keyboard. Dark only. Problems
// collect per test, named by route.

const sid = (testid: string) => `[data-testid="${testid}"]`
const CHAIN_RUN = 'feature-billing-rate-limit'
const CHAT_THREAD = 'thr_retry_linear'
const DESIGN_SHA = 'sha256:d51af19e7c0b4a2e9f63b8d15c07e4a2b91f6c8d3e7a504b9c2d1e0f8a7b6c5d'

import type { Scenario as FixturesScenario } from './fixtures'

type Scenario = FixturesScenario

const OWNER_ME = {
  status: 200,
  body: {
    principal: { id: 'usr_dana_01', kind: 'person', display_name: 'Dana' },
    projects: [
      {
        project: { id: 'prj_billing_01', name: 'Billing', colour: '#4f7cff' },
        description: 'Billing',
        role: 'owner',
      },
    ],
    preferences: { theme: 'dark', pinned_threads: [] },
  },
}

const swarmScenario = { ...swarmLeft.ok, ...swarmBoard.ok, 'GET /me': OWNER_ME }

interface Route {
  path: string
  loaded: string
  label: string
  scenario: Scenario
  tab?: string
}

const ROUTES: Route[] = [
  { path: '/home', loaded: 'home-greeting', label: 'home', scenario: { 'GET /me': OWNER_ME } },
  {
    path: '/inbox',
    loaded: 'inbox-list-pane',
    label: 'inbox',
    scenario: { ...inbox.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/work',
    loaded: 'p7-work-view',
    label: 'work',
    scenario: { ...work.ok, 'GET /me': OWNER_ME },
  },
  {
    path: `/chat/${CHAT_THREAD}`,
    loaded: 'p7-chat-view',
    label: 'chat',
    scenario: { ...chat.ok, 'GET /me': OWNER_ME },
  },
  {
    path: `/runs/${CHAIN_RUN}`,
    loaded: 'p7-run-view',
    label: 'run view',
    scenario: { ...run.waiting, 'GET /me': OWNER_ME },
  },
  {
    path: `/runs/${CHAIN_RUN}?tab=board`,
    loaded: 'run-board-columns',
    label: 'run board',
    scenario: { ...run.waiting, 'GET /me': OWNER_ME },
  },
  {
    path: '/runs/feature-search-dark-launch',
    loaded: 'swarm-run-view',
    label: 'swarm view',
    scenario: swarmScenario,
  },
  {
    path: '/artifacts',
    loaded: 'artifacts-list',
    label: 'artifacts',
    scenario: { ...artifacts.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/brain',
    loaded: 'brain-documents-tab',
    label: 'brain',
    scenario: { ...brainDocs.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/factory',
    loaded: 'factory-pipeline-tab',
    label: 'factory pipeline',
    scenario: { ...factoryFrame.draft, ...factoryPipeline.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/factory?tab=agents',
    loaded: 'factory-agents-tab',
    label: 'factory agents',
    scenario: { ...factoryFrame.draft, ...factoryAgents.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/factory?tab=harnesses',
    loaded: 'factory-harnesses-tab',
    label: 'factory harnesses',
    scenario: { ...factoryFrame.draft, ...factoryHarnesses.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/factory?tab=connected-agents',
    loaded: 'connected-agents-view',
    label: 'factory connected agents',
    scenario: { ...connectedAgents.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/lab',
    loaded: 'lab-experiments-tab',
    label: 'lab',
    scenario: { ...labExperiments.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/automations',
    loaded: 'automations-view',
    label: 'automations',
    scenario: { ...automationsOk.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/metrics',
    loaded: 'metrics-lede',
    label: 'metrics',
    scenario: { ...metricsOk.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/compare',
    loaded: 'compare-view',
    label: 'compare',
    scenario: { ...compareScreens.ok, 'GET /me': OWNER_ME },
  },
  {
    path: '/interfaces',
    loaded: 'if-view',
    label: 'interfaces',
    scenario: { 'GET /me': OWNER_ME },
  },
  {
    path: '/graphs',
    loaded: 'graphs-view',
    label: 'graphs',
    scenario: { ...graphs.ok, 'GET /me': OWNER_ME },
  },
  {
    path: `/graphs/${DESIGN_SHA}`,
    loaded: 'design-canvas',
    label: 'graph editor',
    scenario: { ...design.ok, 'GET /me': OWNER_ME },
  },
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
for (const section of SETTINGS_SECTIONS) {
  ROUTES.push({
    path: `/settings/${section}`,
    loaded: 'settings-view',
    label: `settings ${section}`,
    scenario: { ...settingsOk.ok, 'GET /me': OWNER_ME },
  })
}

test.describe.configure({ timeout: 180_000 })

async function freshVisit(page: Page, route: Route): Promise<void> {
  // A hash change keeps the previous route's mock data — every route starts
  // from a fresh document.
  await page.goto('about:blank')
  await openScreen(page, `/#${route.path}`, {
    app: 'dashboard',
    scenario: route.scenario,
    theme: 'dark',
  })
  await page
    .locator(sid(route.loaded))
    .first()
    .waitFor({ state: 'visible', timeout: 8000 })
    .catch(() => {
      throw new Error(`the content never loaded (no ${route.loaded} within 8 s)`)
    })
  if (route.tab) await page.locator(sid(route.tab)).click()
}

// --- K1+K2: reachability, names, cursor pointer, focus visibility -----------

const CONTROLS =
  'a[href],button,input,select,textarea,summary,[tabindex],[role="button"],[role="tab"],[role="radio"],[role="switch"]'

test.describe('K1+K2 route walks', () => {
  for (const route of ROUTES) {
    // clause: CONSOLE-59
    test(`K1+K2 ${route.label} (${route.path})`, async ({ page }) => {
      await freshVisit(page, route)
      await page.waitForLoadState('networkidle')

      const audit = await page.evaluate((selector) => {
        const w = window as unknown as Record<string, unknown>
        const desc = (e: Element) =>
          `${e.tagName.toLowerCase()} ${e.getAttribute('data-testid') ?? e.getAttribute('class') ?? ''}`
        const look = (e: Element) => {
          const out: string[] = []
          for (let a: Element | null = e, i = 0; a && i < 3; a = a.parentElement, i++) {
            const c = getComputedStyle(a)
            const ring = c.outlineStyle === 'none' ? '' : c.outlineStyle + c.outlineWidth
            out.push([ring, c.boxShadow, c.borderColor, c.backgroundColor, c.stroke].join('|'))
          }
          return out.join('/')
        }
        const base = new Map<Element, string>()
        w.__desc = desc
        w.__look = look
        w.__base = base
        const shown = (e: Element) => {
          const r = e.getBoundingClientRect()
          return r.width > 0 && r.height > 0 && getComputedStyle(e).visibility !== 'hidden'
        }
        const all = [...document.querySelectorAll(selector)].filter(
          (e) => shown(e) && !(e as HTMLButtonElement).disabled && !e.closest('[inert], .vue-flow'),
        )
        for (const e of all) base.set(e, look(e))
        const name = (e: Element) => {
          const by = (e.getAttribute('aria-labelledby') ?? '')
            .split(' ')
            .map((id) => document.getElementById(id)?.textContent ?? '')
            .join('')
          const labels = [...((e as HTMLInputElement).labels ?? [])]
            .map((l) => l.textContent)
            .join('')
          const text = /^(INPUT|SELECT|TEXTAREA)$/.test(e.tagName)
            ? ''
            : [...e.childNodes]
                .filter((n) => !(n instanceof Element && n.getAttribute('aria-hidden') === 'true'))
                .map((n) => n.textContent)
                .join('')
          const title = e.getAttribute('title')
          return (e.getAttribute('aria-label') || by || labels || text || title || '').trim()
        }
        const problems: string[] = []
        for (const e of all) {
          const n = name(e)
          if (!n || /^[^\p{L}\p{N}]+$/u.test(n))
            problems.push(`no accessible name: ${desc(e)} ${n}`)
        }
        for (const e of document.querySelectorAll('body *')) {
          if (!shown(e) || getComputedStyle(e).cursor !== 'pointer') continue
          if (e.parentElement && getComputedStyle(e.parentElement).cursor === 'pointer') continue
          if (e.closest(`${selector},label,.vue-flow`) || e.querySelector(selector)) continue
          problems.push(`pointer cursor outside any control: ${desc(e)}`)
        }
        return { problems, count: all.length }
      }, CONTROLS)
      const problems = audit.problems
      expect(audit.count, 'the screen has controls to walk').toBeGreaterThan(0)

      const invisible = new Set<string>()
      for (let i = 0; i < 260; i += 1) {
        await page.keyboard.press('Tab')
        const at = await page.evaluate(() => {
          const w = window as unknown as {
            __base: Map<Element, string>
            __look: (e: Element) => string
            __desc: (e: Element) => string
          }
          const e = document.activeElement
          if (!e || e === document.body) return null
          // a date field holds several stops in one element; only the first
          // control seen again means the walk has come round
          const seen = e.getAttribute('data-kb')
          if (seen !== null) return { again: seen === 'first', what: '', same: false }
          e.setAttribute('data-kb', document.querySelector('[data-kb]') ? '' : 'first')
          const before = w.__base.get(e)
          return { again: false, what: w.__desc(e), same: before === w.__look(e) }
        })
        if (!at || at.again) break
        if (at.same) invisible.add(at.what)
      }
      for (const what of invisible) problems.push(`focus looks like no focus: ${what}`)

      const unreached = await page.evaluate(() => {
        const w = window as unknown as {
          __base: Map<Element, string>
          __desc: (e: Element) => string
        }
        // a radio group is one tab stop
        const roving = (e: Element) =>
          e.matches('[type="radio"], [role="radio"]') &&
          !!e.closest('[role="radiogroup"], fieldset')?.querySelector('[data-kb]')
        return (
          [...w.__base.keys()]
            .filter((e) => !e.hasAttribute('data-kb') && !roving(e))
            // tabindex -1 on a plain box is a place to send focus, not a control
            .filter((e) => e.getAttribute('tabindex') !== '-1' || e.matches('button, a, input'))
            .map((e) => w.__desc(e))
        )
      })
      for (const what of unreached) problems.push(`unreachable by Tab: ${what}`)
      expect(problems, `K1/K2 ${route.label}`).toEqual([])
    })
  }
})

// --- K3: overlay traps -------------------------------------------------------

async function trap(
  page: Page,
  dialog: string,
  label: string,
  open: () => Promise<void>,
): Promise<string[]> {
  const problems: string[] = []
  await page.evaluate(() =>
    document.addEventListener('focusin', (e) => {
      const el = e.target as Element
      if (!el.closest('[role="dialog"], .cmp-command-palette')) {
        ;(window as unknown as { __opener: Element }).__opener = el
      }
    }),
  )
  await open()
  await expect(page.locator(sid(dialog)), `${label}: the overlay opens`).toBeVisible()
  const inside = () =>
    page.evaluate((id) => !!document.activeElement?.closest(`[data-testid="${id}"]`), dialog)
  if (!(await inside())) problems.push(`${label}: focus did not move inside on open`)
  for (const [key, presses] of [
    ['Tab', 30],
    ['Shift+Tab', 10],
  ] as const) {
    for (let i = 1; i <= presses; i += 1) {
      await page.keyboard.press(key)
      if (!(await inside())) {
        problems.push(`${label}: ${key} escapes the overlay (press ${i})`)
        break
      }
    }
  }
  await page.keyboard.press('Escape')
  await expect(page.locator(sid(dialog)), `${label}: Escape closes`).toBeHidden()
  const back = await page.evaluate(
    () => (window as unknown as { __opener?: Element }).__opener === document.activeElement,
  )
  if (!back) problems.push(`${label}: focus did not return to the opener`)
  return problems
}

test.describe('K3 overlay traps', () => {
  test('K3 command palette', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'work')!,
    )
    const problems = await trap(page, 'palette-backdrop', 'command palette', async () => {
      await page.locator(sid('work-new-btn')).focus()
      await page.keyboard.press('Control+k')
    })
    expect(problems).toEqual([])
  })

  test('K3 new work', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'work')!,
    )
    const problems = await trap(page, 'new-work-modal', 'new work', async () => {
      await page.locator(sid('work-new-btn')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 new swarm', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'work')!,
    )
    const problems = await trap(page, 'new-work-modal', 'new swarm', async () => {
      await page.locator(sid('work-new-btn')).click()
      await page.locator(sid('new-work-mode-swarm')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 new agent', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'factory agents')!,
    )
    const problems = await trap(page, 'new-agent-modal', 'new agent', async () => {
      await page.locator(sid('new-agent-btn')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 new pipeline', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'factory pipeline')!,
    )
    const problems = await trap(page, 'new-pipeline-modal', 'new pipeline', async () => {
      await page.locator(sid('new-pipeline-btn')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 new graph', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'graphs')!,
    )
    const problems = await trap(page, 'new-graph-modal', 'new graph', async () => {
      await page.locator(sid('new-graph-card')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 agent builder', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'factory agents')!,
    )
    const problems = await trap(page, 'agent-builder-modal', 'agent builder', async () => {
      await page.locator(sid('agent-duplicate')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 add harness', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'factory harnesses')!,
    )
    const problems = await trap(page, 'add-harness-dialog', 'add harness', async () => {
      await page.locator(sid('add-harness')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 add provider', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'settings models-keys')!,
    )
    const problems = await trap(page, 'add-provider-modal', 'add provider', async () => {
      await page.locator(sid('add-provider-btn')).click()
    })
    expect(problems).toEqual([])
  })

  test('K3 connect integration', async ({ page }) => {
    await freshVisit(
      page,
      ROUTES.find((r) => r.label === 'settings integrations')!,
    )
    const problems = await trap(page, 'connect-modal', 'connect integration', async () => {
      await page.locator('[data-testid^="card-action-"]').first().click()
    })
    expect(problems).toEqual([])
  })

  test('K3 the narrow drawer at 1024 cycles only through itself and the toggle', async ({
    page,
  }) => {
    const problems: string[] = []
    await freshVisit(page, ROUTES[0])
    await page.setViewportSize({ width: 1024, height: 900 })
    await page.locator(sid('shell-nav-toggle')).click()
    await expect(page.locator(sid('shell-nav-backdrop'))).toBeVisible({ timeout: 8000 })
    for (let i = 0; i < 40; i += 1) {
      await page.keyboard.press('Tab')
      const inside = await page.evaluate(
        () =>
          !!document.activeElement?.closest(
            'aside.cmp-console-sidebar, [data-testid="shell-nav-toggle"]',
          ),
      )
      if (!inside) problems.push(`K3 drawer: Tab leaves the drawer (press ${i + 1})`)
    }
    expect(problems, 'K3 narrow drawer').toEqual([])
  })
})

// --- K4: the project switcher ------------------------------------------------

test('K4 the project switcher closes on Escape and returns focus', async ({ page }) => {
  await freshVisit(page, ROUTES[0])
  const switcher = page.locator(sid('project-switcher'))
  await switcher.click()
  await expect(page.locator(sid('project-menu'))).toBeVisible({ timeout: 8000 })
  await page.keyboard.press('Escape')
  await expect(page.locator(sid('project-menu'))).toBeHidden({ timeout: 8000 })
  expect(
    await page.evaluate(() => document.activeElement?.getAttribute('data-testid')),
    'K4 focus returns to the switcher',
  ).toBe('project-switcher')
})

// --- K5: the chat dock --------------------------------------------------------

test.describe('K5 chat dock', () => {
  for (const via of ['ctrl-j', 'run chat button'] as const) {
    test(`K5 the dock opened by ${via} moves focus to the message input; Escape returns it`, async ({
      page,
    }) => {
      await freshVisit(
        page,
        ROUTES.find((r) => r.label === 'run view')!,
      )
      const opener = page.locator(sid('run-chat'))
      if (via === 'run chat button') {
        await opener.click()
      } else {
        await opener.focus()
        await page.keyboard.press('Control+J')
      }
      await expect(page.locator(sid('chat-dock'))).toBeVisible({ timeout: 8000 })
      await expect(
        page.locator(sid('chat-composer-input')),
        'K5 the dock focuses its message input',
      ).toBeFocused({ timeout: 8000 })
      await page.keyboard.press('Escape')
      await expect(page.locator(sid('chat-dock'))).toBeHidden({ timeout: 8000 })
      await expect(opener, 'K5 focus returns to the opener').toBeFocused()
    })
  }
})

/**
 * The harness freezes Date.now. Vue skips a parent's listener when the event
 * was stamped by a child's at the time the parent attached, so a key bubbling
 * out of a vue-flow node would be lost. Let the clock run for these tests.
 */
async function graphVisit(page: Page, label: string): Promise<void> {
  await freshVisit(
    page,
    ROUTES.find((r) => r.label === label)!,
  )
  await page.locator('.vue-flow__node').first().waitFor()
  await page.evaluate(() => {
    const start = Date.now()
    Date.now = () => start + Math.ceil(performance.now())
  })
}

// --- K6: the graph by keyboard ------------------------------------------------

test.describe('K6 graph by keyboard', () => {
  test('K6 design editor: Enter selects a focused node, Delete removes it', async ({ page }) => {
    await graphVisit(page, 'graph editor')
    const node = page.locator('.vue-flow__node').first()
    await node.focus()
    await page.keyboard.press('Enter')
    await expect(
      page.locator(sid('node-inspector')),
      'K6 Enter on a focused node shows the node inspector',
    ).toBeVisible({ timeout: 8000 })
    const before = await page.locator('.vue-flow__node').count()
    await node.focus()
    await page.keyboard.press('Delete')
    await expect(page.locator('.vue-flow__node')).toHaveCount(before - 1, { timeout: 8000 })
  })

  test('K6 design editor: Enter on a focused edge shows the edge editor', async ({ page }) => {
    await graphVisit(page, 'graph editor')
    const edge = page.locator('.vue-flow__edge').first()
    await edge.focus()
    await page.keyboard.press('Enter')
    await expect(
      page.locator('[data-testid="design-edge-editor"]').first(),
      'K6 Enter on a focused edge shows the edge editor',
    ).toBeVisible({ timeout: 8000 })
  })

  test('K6 run view: Enter on a focused node shows it in the inspector', async ({ page }) => {
    await graphVisit(page, 'run view')
    // the inspector opens on the running node, so pick another one
    const node = page.locator('.vue-flow__node[data-id="intake"]')
    await node.focus()
    await expect(page.locator(sid('run-node-inspector'))).not.toContainText('intake')
    await page.keyboard.press('Enter')
    await expect(
      page.locator(sid('run-node-inspector')),
      'K6 the run inspector shows the focused node',
    ).toContainText('intake')
  })
})

test('K7 an edge is made from the inspector by keyboard', async ({ page }) => {
  await graphVisit(page, 'graph editor')
  const nodes = page.locator('.vue-flow__node')
  const picker = page.locator('[data-testid^="inspector-connect-"]')
  const total = await nodes.count()
  for (let i = 0; i < total; i += 1) {
    await nodes.nth(i).focus()
    await page.keyboard.press('Enter')
    await expect(page.locator(sid('node-inspector'))).toBeVisible()
    if (await picker.count()) break
  }
  await expect(picker.first(), 'some node has a port to connect').toBeVisible()
  await expect(picker.first()).toHaveAccessibleName(/^Connect .+ to$/)
  const edges = await page.locator('.vue-flow__edge').count()
  const value = await picker.first().locator('option').nth(1).getAttribute('value')
  await picker.first().selectOption(value!)
  await expect(page.locator('.vue-flow__edge')).toHaveCount(edges + 1)
})

test('K2 a focused graph node and edge show it', async ({ page }) => {
  await graphVisit(page, 'graph editor')
  const look = (selector: string) =>
    page
      .locator(selector)
      .first()
      .evaluate((el) => {
        const c = getComputedStyle(el)
        return [c.outlineStyle, c.outlineWidth, c.stroke, c.strokeWidth].join('|')
      })
  // edges come first in the tab order
  for (const [kind, shows] of [
    ['.vue-flow__edge', '.vue-flow__edge .vue-flow__edge-path'],
    ['.vue-flow__node', '.vue-flow__node'],
  ]) {
    const before = await look(shows!)
    // Tab there, so the browser counts it as keyboard focus
    for (let i = 0; i < 80; i += 1) {
      await page.keyboard.press('Tab')
      const there = await page.evaluate(
        (s) => document.activeElement === document.querySelector(s),
        kind!,
      )
      if (there) break
    }
    await expect(page.locator(kind!).first(), `${kind} is reachable by Tab`).toBeFocused()
    expect(await look(shows!), `${kind} looks focused`).not.toBe(before)
  }
})
