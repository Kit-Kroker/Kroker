import { beforeEach, describe, expect, it } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../../api/msw.node'
import { useAuthStore } from '../../app/auth.store'
import SettingsBudgets from './SettingsBudgets.vue'

// T1908 RED: Settings → Budgets (v14 §13.2; FR-CON-013; P:1065-1071). One
// card per month budget — name, used of cap in money, a bar at its percent —
// and a manager's cap input that saves the whole set on change.

const server = useMswServer()

function seed(role: 'owner' | 'developer' = 'owner') {
  server.use(
    http.get('*/me', () =>
      HttpResponse.json({
        principal: { id: 'usr_dana', kind: 'person', display_name: 'Dana' },
        projects: [
          { project: { id: 'prj_billing', name: 'Billing' }, description: 'Billing', role },
        ],
        preferences: { theme: 'dark', pinned_threads: [] },
      }),
    ),
  )
}

const BUDGETS = {
  items: [
    {
      scope: 'company',
      month: '2026-01',
      cap: { amount: 2000, currency: 'USD' },
      used: { amount: 500, currency: 'USD' },
    },
    {
      scope: 'project',
      project: { id: 'prj_billing', name: 'Billing' },
      month: '2026-01',
      cap: { amount: 800, currency: 'USD' },
      used: { amount: 800, currency: 'USD' },
    },
  ],
  etag: '"budgets-1"',
}

beforeEach(() => {
  setActivePinia(createPinia())
})

describe('SettingsBudgets', () => {
  it('the heading reads the month; a card reads name, used of cap, and the bar', async () => {
    seed('owner')
    server.use(http.get('*/api/v1/budgets', () => HttpResponse.json(BUDGETS as never)))
    const w = mount(SettingsBudgets, { props: { canManage: true } })
    await flushPromises()

    expect(w.text()).toContain('Budgets · this month')
    const company = w.get('[data-testid="budget-company-company"]')
    expect(company.text()).toContain('Company')
    expect(company.text()).toContain('$500 / $2,000')
    const bar = company.get('[data-testid="budget-bar"]')
    expect(bar.attributes('data-pct')).toBe('25')

    const project = w.get('[data-testid="budget-project-prj_billing"]')
    expect(project.text()).toContain('Billing')
    expect(project.text()).toContain('$800 / $800')
    expect(project.get('[data-testid="budget-bar"]').attributes('data-pct')).toBe('100')
  })

  it('a manager edits the cap and the whole set saves under If-Match', async () => {
    seed('owner')
    const puts: Array<{ ifMatch: string | null; body: unknown }> = []
    server.use(
      http.get('*/api/v1/budgets', () => HttpResponse.json(BUDGETS as never)),
      http.put('*/api/v1/budgets', async ({ request }) => {
        puts.push({ ifMatch: request.headers.get('If-Match'), body: await request.json() })
        const [company, project] = BUDGETS.items
        return HttpResponse.json({
          items: [{ ...company, cap: { amount: 2500, currency: 'USD' } }, project],
          etag: '"budgets-2"',
        })
      }),
    )
    const w = mount(SettingsBudgets, { props: { canManage: true } })
    await flushPromises()

    const cap = w.get('[data-testid="budget-cap-company-company"]')
    await cap.setValue('2500')
    await flushPromises()

    expect(puts).toHaveLength(1)
    expect(puts[0].ifMatch).toBe('"budgets-1"')
    expect(puts[0].body).toEqual({
      items: [
        {
          scope: 'company',
          month: '2026-01',
          cap: { amount: 2500, currency: 'USD' },
        },
        {
          scope: 'project',
          project: { id: 'prj_billing', name: 'Billing' },
          month: '2026-01',
          cap: { amount: 800, currency: 'USD' },
        },
      ],
    })
    expect(w.get('[data-testid="budget-company-company"]').text()).toContain('$500 / $2,500')
  })

  it('a non-manager reads no inputs; a failed read errors', async () => {
    seed('developer')
    server.use(http.get('*/api/v1/budgets', () => HttpResponse.json(BUDGETS as never)))
    const w = mount(SettingsBudgets, { props: { canManage: false } })
    await flushPromises()
    expect(w.find('[data-testid="budget-cap-company-company"]').exists()).toBe(false)
    w.unmount()

    server.use(
      http.get('*/api/v1/budgets', () => HttpResponse.json({ detail: 'down' }, { status: 500 })),
    )
    const failed = mount(SettingsBudgets, { props: { canManage: true } })
    await flushPromises()
    expect(failed.get('[data-testid="budgets-error"]').text()).toBe(
      'The budgets could not be loaded.',
    )
    failed.unmount()
  })
})
