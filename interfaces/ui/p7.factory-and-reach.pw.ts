import { expect, test } from '@playwright/test'

const BASE = 'http://localhost:4175'

test.describe('P7 v14 Factory and reach (MSW)', () => {
  test('renders Factory, Lab, Automations, Settings connections/budgets, and Metrics', async ({
    page,
  }) => {
    // 1. Factory tabs
    await page.goto(`${BASE}/#/factory`)
    await expect(page.getByTestId('factory-view')).toBeVisible()
    await expect(page.getByTestId('factory-pipeline-tab')).toBeVisible()
    await expect(page.getByTestId('phase-understand')).toBeVisible()

    await page.getByTestId('factory-tab-agents').click()
    await expect(page.getByTestId('factory-agents-tab')).toBeVisible()
    await expect(page.getByTestId('agent-fields')).toBeVisible()
    await expect(page.getByTestId('agent-item-def_reviewer')).toBeVisible()

    await page.getByTestId('factory-tab-harnesses').click()
    await expect(page.getByTestId('harnesses-table')).toContainText(
      'Refused under strict containment',
    )

    await page.getByTestId('factory-tab-connected-agents').click()
    await expect(page.getByTestId('connected-agents-view')).toBeVisible()

    // 2. Lab
    await page.goto(`${BASE}/#/lab`)
    await expect(page.getByTestId('lab-view')).toBeVisible()
    await expect(page.getByTestId('lab-finalist-banner')).toBeVisible()
    await expect(page.getByTestId('lab-experiments-table')).toBeVisible()

    await page.getByTestId('lab-view-as-agent').click()
    await expect(page.getByTestId('lab-finalist-banner')).toHaveCount(0)
    await expect(page.getByTestId('lab-hidden-exp_01h9x118')).toHaveText('hidden')
    await expect(page.getByTestId('lab-gap-exp_01h9x118')).toHaveText('—')

    await page.getByTestId('lab-tab-case-sets').click()
    await expect(page.getByTestId('hidden-case-set-notice')).toHaveText('Not visible to agents.')

    await page.getByTestId('lab-tab-islands').click()
    await expect(page.getByTestId('island-col-planning')).toBeVisible()

    await page.getByTestId('lab-tab-rules').click()
    await expect(page.getByTestId('lab-rules-tab')).toBeVisible()

    await page.getByTestId('lab-tab-health').click()
    await expect(page.getByTestId('lab-health-tab')).toBeVisible()

    // 3. Automations
    await page.goto(`${BASE}/#/automations`)
    await expect(page.getByTestId('automations-view')).toBeVisible()
    await expect(page.getByTestId('automation-templates')).toBeVisible()
    await expect(page.getByTestId('automations-yours')).toBeVisible()
    await expect(page.getByTestId('automations-from-kroker')).toBeVisible()

    // 4. Settings: Connected resources, Tool access, Integrations, Models & keys, Budgets
    await page.goto(`${BASE}/#/settings/connected-resources`)
    await expect(page.getByTestId('settings-connected-resources')).toBeVisible()

    await page.goto(`${BASE}/#/settings/tool-access`)
    await expect(page.getByTestId('settings-tool-access')).toBeVisible()

    await page.goto(`${BASE}/#/settings/integrations`)
    await expect(page.getByTestId('settings-integrations')).toBeVisible()

    await page.goto(`${BASE}/#/settings/models-keys`)
    await expect(page.getByTestId('settings-models-keys')).toBeVisible()

    await page.goto(`${BASE}/#/settings/budgets`)
    await expect(page.getByTestId('settings-budgets')).toBeVisible()

    // 5. Metrics
    await page.goto(`${BASE}/#/metrics`)
    await expect(page.getByTestId('metrics-view')).toBeVisible()
    await expect(page.getByTestId('kpi-median_wait_on_you')).toContainText('not measured')
    await expect(page.getByTestId('chain-vs-swarm-card')).toBeVisible()
    await expect(page.getByTestId('return-on-spend-card')).toContainText(
      'a model, not a measurement',
    )
    await page.getByTestId('period-7d').click()
    await expect(page.getByTestId('period-7d')).toHaveAttribute('aria-pressed', 'true')
  })

  test('renders secondary views (/graphs, /graphs/:sha, /compare, /interfaces) with zero page errors', async ({
    page,
  }) => {
    const errors: string[] = []
    page.on('pageerror', (err) => errors.push(err.message))

    await page.goto(`${BASE}/#/graphs`)
    await expect(page.getByTestId('graphs-view')).toBeVisible()
    await expect(page.getByTestId('catalog-name')).toContainText('standard')

    await page.goto(
      `${BASE}/#/graphs/sha256:497efd86fd91928395e879ff72f3d9f4d6228eacbc6a8040168d2d2d58ab8360`,
    )
    await expect(page.getByTestId('design-view')).toBeVisible()
    await expect(page.getByTestId('design-palette')).toContainText('Planned · not shipped')
    await expect(page.getByTestId('validation-panel')).toBeVisible()

    await page.goto(`${BASE}/#/compare`)
    await expect(page.getByTestId('compare-view')).toBeVisible()
    await expect(page.getByTestId('cmp-arms-table')).toContainText('standard')

    await page.goto(`${BASE}/#/interfaces`)
    await expect(page.getByTestId('if-view')).toBeVisible()
    await expect(page.getByTestId('if-superseded-notice')).toContainText('harnesses')

    expect(errors).toEqual([])
  })
})
