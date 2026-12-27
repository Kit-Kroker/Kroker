import { expect, test, type BrowserContext, type Page } from '@playwright/test'
import { openScreen } from './harness'
import {
  artifacts,
  asAgent,
  asCommunity,
  automationsOk,
  brainDocs,
  brainTabs,
  chatCards,
  compareScreens,
  connectedAgents,
  design,
  DESIGN_SHA,
  factoryAgents,
  factoryFrame,
  factoryHarnesses,
  factoryPipeline,
  graphs,
  home,
  inbox,
  labExperiments,
  labTabs,
  metricsOk,
  run,
  settingsAccess,
  settingsCompany,
  settingsOk,
  settingsYou,
  sidebar,
  swarmBoard,
  swarmLeft,
  withKnownRuns,
  withRunsAndUnknowns,
  work,
  type Scenario,
} from './fixtures'

// T2201: the rules sweep (v14 §0, §14, §16; FR-X-007..011, 013, 014, 016).
// One dark pass over every route, collecting the violations of each rule. No
// pixel assertions: this is behaviour. Every visit first waits for a testid
// that proves the content loaded, so no rule passes on an empty screen.

const sid = (testid: string) => `[data-testid="${testid}"]`

function collector() {
  const problems: string[] = []
  return {
    problems,
    async attempt(what: string, body: () => Promise<void>): Promise<void> {
      try {
        await body()
      } catch (e) {
        problems.push(`${what}: ${(e as Error).message}`)
      }
    },
  }
}

interface Route {
  label: string
  path: string
  loaded: string
  state: Scenario
  /** A tab or row to click before the content shows. */
  click?: string
}

const CHAT = '/chat/thr_cards'
const CHAIN_RUN = '/runs/run_cards_01'
const SWARM_RUN = '/runs/feature-search-dark-launch'

/** The runs the artifacts fixture names, as the shell knows them. */
const artifactRuns = (
  artifacts.ok['GET /artifacts'] as { body: { items: { run: string | null }[] } }
).body.items.flatMap((a) => (a.run ? [{ id: a.run, mode: 'chain' }] : []))

const R = {
  home: { label: 'home', path: '/home', loaded: 'home-greeting', state: home.ok },
  inbox: {
    label: 'inbox',
    path: '/inbox',
    loaded: 'inbox-list-pane',
    state: withKnownRuns(inbox.ok, [{ id: 'run_billing_01', mode: 'chain' }]),
  },
  work: { label: 'work', path: '/work', loaded: 'p7-work-view', state: work.ok },
  chat: {
    label: 'chat',
    path: CHAT,
    loaded: 'p7-chat-view',
    state: withKnownRuns(chatCards.ok, [{ id: 'run_cards_01', mode: 'chain' }]),
  },
  runView: { label: 'run view', path: CHAIN_RUN, loaded: 'p7-run-view', state: run.waiting },
  runBoard: {
    label: 'run board',
    path: `${CHAIN_RUN}?tab=board`,
    loaded: 'p7-run-view',
    state: run.waiting,
  },
  swarm: { label: 'swarm view', path: SWARM_RUN, loaded: 'swarm-run-view', state: swarmBoard.ok },
  swarmLeft: {
    label: 'swarm claims',
    path: SWARM_RUN,
    loaded: 'swarm-run-view',
    state: swarmLeft.ok,
  },
  artifacts: {
    label: 'artifacts',
    path: '/artifacts',
    loaded: 'artifacts-list',
    state: withKnownRuns(artifacts.ok, artifactRuns),
  },
  brain: { label: 'brain', path: '/brain', loaded: 'brain-view', state: brainDocs.ok },
  brainEdits: {
    label: 'brain edits',
    path: '/brain?tab=edits',
    loaded: 'brain-view',
    state: brainTabs.ok,
  },
  brainQuarantine: {
    label: 'brain quarantine',
    path: '/brain?tab=quarantine',
    loaded: 'brain-view',
    state: brainTabs.ok,
  },
  brainRecall: {
    label: 'brain recall',
    path: '/brain?tab=recall',
    loaded: 'brain-view',
    state: brainTabs.ok,
  },
  pipeline: {
    label: 'factory pipeline',
    path: '/factory',
    loaded: 'factory-pipeline-tab',
    state: factoryPipeline.ok,
  },
  factoryDraft: {
    label: 'factory draft',
    path: '/factory',
    loaded: 'factory-pipeline-tab',
    state: factoryFrame.draft,
  },
  agents: {
    label: 'factory agents',
    path: '/factory?tab=agents',
    loaded: 'factory-agents-tab',
    state: factoryAgents.ok,
  },
  harnesses: {
    label: 'factory harnesses',
    path: '/factory?tab=harnesses',
    loaded: 'factory-harnesses-tab',
    state: factoryHarnesses.ok,
  },
  connected: {
    label: 'factory connected agents',
    path: '/factory?tab=connected-agents',
    loaded: 'connected-agents-view',
    state: connectedAgents.ok,
  },
  lab: {
    label: 'lab experiments',
    path: '/lab',
    loaded: 'lab-experiments-tab',
    state: labExperiments.ok,
  },
  automations: {
    label: 'automations',
    path: '/automations',
    loaded: 'automations-view',
    state: automationsOk.ok,
  },
  metrics: { label: 'metrics', path: '/metrics', loaded: 'metrics-lede', state: metricsOk.ok },
  compare: { label: 'compare', path: '/compare', loaded: 'compare-view', state: compareScreens.ok },
  interfaces: {
    label: 'interfaces',
    path: '/interfaces',
    loaded: 'if-view',
    state: compareScreens.ok,
  },
  graphs: { label: 'graphs', path: '/graphs', loaded: 'graphs-view', state: graphs.ok },
  editor: {
    label: 'graphs editor',
    path: `/graphs/${DESIGN_SHA}`,
    loaded: 'design-view',
    state: design.ok,
  },
} satisfies Record<string, Route>

const settings = (section: string, state: Scenario): Route => ({
  label: `settings ${section}`,
  path: `/settings/${section}`,
  loaded: 'settings-view',
  state,
})

const ROUTES: Route[] = [
  ...Object.values(R),
  ...(['islands', 'case-sets', 'rules', 'health'] as const).map((tab) => ({
    label: `lab ${tab}`,
    path: '/lab',
    loaded: `lab-${tab}-tab`,
    state: labTabs.ok,
    click: `lab-tab-${tab}`,
  })),
  ...['members', 'deciders'].map((s) => settings(s, settingsOk.ok)),
  ...['connected-resources', 'quotas', 'tool-access', 'brain-spaces'].map((s) =>
    settings(s, settingsAccess.ok),
  ),
  ...['people', 'integrations', 'models-keys', 'data'].map((s) => settings(s, settingsCompany.ok)),
  ...['organization', 'my-agents', 'preferences'].map((s) => settings(s, settingsYou.ok)),
]

type Variant = 'person' | 'agent' | 'community'

const VARIANT: Record<Variant, (s: Scenario) => Scenario> = {
  person: (s) => s,
  agent: asAgent,
  community: asCommunity,
}

/** Uncaught errors of every page a visit opened, per test. */
const pageErrors = new WeakMap<Page, string[]>()
const lastContext = new WeakMap<Page, BrowserContext>()

/**
 * A fresh browser context per visit: each route's scenario is set before its
 * first load, and the one before is closed (Firefox stalls a load while many
 * pages of one context stay open).
 */
async function visit(
  page: Page,
  route: Route,
  variant: Variant = 'person',
  platform?: string,
): Promise<Page> {
  await lastContext.get(page)?.close()
  const context = await page.context().browser()!.newContext()
  lastContext.set(page, context)
  const fresh = await context.newPage()
  fresh.on('pageerror', (e) => pageErrors.get(page)?.push(e.message))
  await openScreen(fresh, `/#${route.path}`, {
    app: 'dashboard',
    scenario: VARIANT[variant](route.state),
    theme: 'dark',
    platform,
  })
  if (route.click) await fresh.locator(sid(route.click)).click()
  // A route whose proof testid never shows is itself a finding.
  await fresh
    .locator(sid(route.loaded))
    .first()
    .waitFor({ state: 'visible', timeout: 8000 })
    .catch(() => {
      throw new Error(`the content never loaded (no ${route.loaded} within 8 s)`)
    })
  return fresh
}

const text = (page: Page) => page.evaluate(() => document.body.textContent ?? '')

const sweepTimeout = () => test.setTimeout(300_000)

const CONTROL_SELECTOR =
  'button, [role="button"], [role="checkbox"], [type="submit"], input[type="checkbox"]'

async function judgingControls(
  page: Page,
  opts: { requireEnabled?: boolean } = {},
): Promise<string[]> {
  return page.evaluate(
    ({ selector, requireEnabled }) => {
      const re =
        /\b(approve|publish|verify|verified|score|deny|allow once|make (it )?live|go live|revert|send answer|merge)\b/i
      const visible = (el: Element) => {
        const rects = el.getClientRects()
        return rects.length > 0
      }
      // A list row only opens its decision; its title may well say "Approve".
      const opensOnly = '[data-testid^="inbox-decision-row-"], [data-testid^="inbox-proposal-row-"]'
      const found: string[] = []
      for (const el of Array.from(document.querySelectorAll(selector))) {
        const html = el as HTMLElement
        if (!visible(html) || html.matches(opensOnly)) continue
        if (
          requireEnabled &&
          (html.getAttribute('disabled') !== null || html.getAttribute('aria-disabled') === 'true')
        ) {
          continue
        }
        const name = (html.getAttribute('aria-label') ?? html.textContent ?? '').trim()
        if (name && re.test(name)) found.push(name)
      }
      return found
    },
    { selector: CONTROL_SELECTOR, requireEnabled: opts.requireEnabled ?? true },
  )
}

// clause: CONSOLE-56
test('R1 an agent principal finds no judging control on any route', async ({ page }) => {
  sweepTimeout()
  const { attempt, problems } = collector()
  for (const route of ROUTES) {
    await attempt(`R1 ${route.label} (${route.path})`, async () => {
      const shown = await visit(page, route, 'agent')
      expect(await judgingControls(shown), 'judging controls reachable').toEqual([])
    })
  }
  // Not vacuous: the same states show these controls to a person.
  for (const route of [R.inbox, R.runView, R.swarm, R.factoryDraft, R.automations]) {
    await attempt(`R1 proof ${route.label}`, async () => {
      const shown = await visit(page, route)
      const names = await judgingControls(shown, { requireEnabled: false })
      expect(names.length, 'a person sees a judging control here').toBeGreaterThan(0)
    })
  }
  expect(problems, 'R1 gaps').toEqual([])
})

test('R2 every known run names its mode where it appears', async ({ page }) => {
  sweepTimeout()
  const { attempt, problems } = collector()
  const chip = async (route: Route, locator: string, mode: string, click?: string) => {
    await attempt(`R2 ${route.label}`, async () => {
      const shown = await visit(page, route)
      if (click) await shown.locator(click).first().click()
      await expect(shown.locator(locator).first()).toContainText(mode)
    })
  }
  const mode = '.cmp-mode-chip'
  await chip(R.home, `${sid('home-waiting-section')} ${mode}`, 'Chain')
  await chip(R.work, `${sid('p7-work-view')} ${mode}`, 'Swarm')
  await chip(R.runView, sid('run-mode-chip'), 'Chain')
  await chip(R.swarm, sid('run-mode-chip'), 'Swarm')
  await chip(R.chat, sid('chat-mode-chip'), 'Chain')
  await chip(R.inbox, sid('inbox-mode-chip'), 'Chain')
  await chip(R.artifacts, '[data-testid^="artifact-mode-chip-"]', 'Chain')
  await chip(
    R.automations,
    '[data-testid^="history-mode-chip-"]',
    'Chain',
    '[data-testid^="automation-row-"] [aria-expanded]',
  )
  expect(problems, 'R2 gaps').toEqual([])
})

test('R3 the principal marks keep their shapes', async ({ page }) => {
  const { attempt, problems } = collector()
  const seen = new Set<string>()
  for (const route of [R.brainEdits, R.connected, R.swarm]) {
    await attempt(`R3 ${route.label}`, async () => {
      const shown = await visit(page, route)
      await shown.locator('.cmp-principal-avatar .mark').first().waitFor({ state: 'visible' })
      const marks = await shown.locator('.cmp-principal-avatar').evaluateAll((els) =>
        els.map((el) => {
          const s = getComputedStyle(el.querySelector('.mark')!)
          return {
            kind: /cmp-principal-avatar-(person|agent|kroker)/.exec(el.className)?.[1] ?? 'unknown',
            radius: s.borderTopLeftRadius,
            border: s.borderTopStyle,
          }
        }),
      )
      const round = (radius: string) => radius === '50%' || parseFloat(radius) >= 10
      for (const mark of marks) {
        seen.add(mark.kind)
        if (mark.kind === 'person') expect(round(mark.radius), 'person is round').toBe(true)
        if (mark.kind === 'agent') {
          expect(mark.border, 'agent is dashed').toBe('dashed')
          expect(round(mark.radius), 'agent is square').toBe(false)
        }
        if (mark.kind === 'kroker') {
          expect(round(mark.radius), 'kroker is square').toBe(false)
          expect(mark.border, 'kroker is not dashed').not.toBe('dashed')
        }
      }
    })
  }
  expect([...seen], 'R3 saw a person and an agent').toEqual(
    expect.arrayContaining(['person', 'agent']),
  )
  expect(problems, 'R3 gaps').toEqual([])
})

test('R4 agent-zone and system-zone labels show together', async ({ page }) => {
  const shown = await visit(page, R.swarm)
  await expect(shown.locator(sid('criterion-agent-zone')).first()).toBeVisible()
  await expect(shown.locator(sid('criterion-system-zone')).first()).toBeVisible()
  const body = await text(shown)
  expect(body, 'the agent zone is named').toMatch(/agent zone/i)
  expect(body, 'the system zone is named').toMatch(/system zone/i)
})

test('R5 shadow marks are visible where the contract has shadow', async ({ page }) => {
  const pipeline = await visit(page, R.pipeline)
  await expect(pipeline.locator('.card.is-shadow').first()).toContainText('shadow')
  const automations = await visit(page, R.automations)
  await expect(automations.locator('[data-testid^="mode-"]').first()).toContainText('shadow')
})

test('R6 waiting items name who they wait on', async ({ page }) => {
  sweepTimeout()
  const { attempt, problems } = collector()
  await attempt('R6 home titles the waiting list', async () => {
    const shown = await visit(page, R.home)
    await expect(shown.locator(sid('home-waiting-section'))).toContainText('Waiting on you')
  })
  await attempt('R6 work cards name the colleague waited on', async () => {
    const shown = await visit(page, { ...R.work, state: withRunsAndUnknowns(work.ok) })
    await expect(shown.locator(sid('p7-work-view'))).toContainText('waiting on Tess')
  })
  await attempt('R6 the sidebar marks the thread that waits on you', async () => {
    const shown = await visit(page, { ...R.home, state: sidebar })
    await expect(shown.locator('.you-badge').first()).toHaveText('you')
  })
  expect(problems, 'R6 gaps').toEqual([])
})

test('R7 the platform decides the mod label', async ({ page }) => {
  sweepTimeout()
  const { attempt, problems } = collector()
  const platforms = [
    { platform: 'Win32', key: 'Control+k', shows: 'Ctrl+', never: '⌘' },
    { platform: 'MacIntel', key: 'Meta+k', shows: '⌘', never: 'Ctrl+' },
  ]
  for (const { platform, key, shows, never } of platforms) {
    for (const route of [R.home, R.chat, R.runView]) {
      await attempt(`R7 ${platform} ${route.label}`, async () => {
        const shown = await visit(page, route, 'person', platform)
        await shown.keyboard.press(key)
        await expect.poll(() => text(shown), 'the palette shows its shortcut').toContain(shows)
        expect(await text(shown)).not.toContain(never)
      })
    }
  }
  expect(problems, 'R7 gaps').toEqual([])
})

test('R8 unknown enum values render without page errors', async ({ page }) => {
  sweepTimeout()
  const { attempt, problems } = collector()
  const errors: string[] = []
  pageErrors.set(page, errors)

  await attempt('R8 home shows the unknown mode', async () => {
    const shown = await visit(page, { ...R.home, state: withRunsAndUnknowns(home.ok) })
    await expect(shown.locator(sid('home-progress-section'))).toContainText('mesh')
  })
  await attempt('R8 work shows the unknown mode and outcome', async () => {
    const shown = await visit(page, { ...R.work, state: withRunsAndUnknowns(work.ok) })
    await expect(shown.locator(sid('p7-work-view'))).toContainText('mesh')
    await expect(shown.locator(sid('p7-work-view'))).toContainText('paused_by_policy')
  })
  await attempt('R8 the run view shows the unknown mode and outcome', async () => {
    const detail = run.waiting['GET /runs/{run_id}'] as { status: number; body: object }
    const shown = await visit(page, {
      ...R.runView,
      state: {
        ...run.waiting,
        'GET /runs/{run_id}': {
          status: 200,
          body: {
            ...detail.body,
            mode: 'mesh',
            outcome: 'paused_by_policy',
            state: 'paused_by_policy',
            needs_me: false,
            waiting_on: null,
          },
        },
      },
    })
    await expect(shown.locator(sid('p7-run-view'))).toContainText('paused_by_policy')
    await expect(shown.locator(sid('run-mode-chip'))).toContainText('mesh')
  })
  await attempt('R8 inbox opens the unknown decision kind', async () => {
    const shown = await visit(page, R.inbox)
    await shown.locator(sid('inbox-decision-row-dec_unknown_01')).click()
    await expect(shown.locator(sid('inbox-detail-pane'))).toContainText('x.future')
    expect(await text(shown)).not.toContain('undefined')
  })

  expect(errors, 'R8 page errors').toEqual([])
  expect(problems, 'R8 gaps').toEqual([])
})

test('R9 community hides the enterprise controls everywhere but organization', async ({ page }) => {
  sweepTimeout()
  const { attempt, problems } = collector()
  for (const route of ROUTES) {
    if (route.path === '/settings/organization') continue
    await attempt(`R9 ${route.label} (${route.path})`, async () => {
      const shown = await visit(page, route, 'community')
      expect(await text(shown)).not.toMatch(/\b(SSO|SAML|SCIM)\b/)
    })
  }
  await attempt('R9 factory reads Instance', async () => {
    const shown = await visit(page, R.pipeline, 'community')
    await expect(shown.locator(sid('factory-view'))).toContainText(/instance/i)
  })
  await attempt('R9 settings reads Instance', async () => {
    const shown = await visit(page, settings('people', settingsCompany.ok), 'community')
    await expect(shown.locator(sid('settings-view'))).toContainText(/instance/i)
  })
  expect(problems, 'R9 gaps').toEqual([])
})
