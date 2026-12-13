import { describe, expect, it, vi } from 'vitest'
import { flushPromises, mount } from '@vue/test-utils'
import { http, HttpResponse } from 'msw'
import { useMswServer } from '../api/msw.node'
import RecallPanel from './RecallPanel.vue'

const server = useMswServer()

describe('RecallPanel', () => {
  it('renders advisory banner and step/session recall rows from data-plane MSW', async () => {
    const ensureToken = vi.fn(async () => 'gw_test')
    const wrapper = mount(RecallPanel, {
      props: {
        projectId: 'prj_billing_01',
        runId: 'run-7',
        ensureToken,
      },
    })

    await flushPromises()

    expect(ensureToken).toHaveBeenCalledTimes(1)
    expect(wrapper.get('[data-testid="recall-advisory"]').text()).toContain(
      'Advisory only — validators, contracts and deterministic checks outrank recalled memory.',
    )

    const entries = wrapper.findAll('[data-testid="recall-entry"]')
    expect(entries).toHaveLength(2)
    expect(entries[0].text()).toContain('Step: architecture')
    expect(entries[0].text()).toContain('2 documents · 1 gotcha')
    expect(entries[0].text()).toContain('doc_01h9arch')
    expect(entries[0].text()).toContain('The export job reads the ledger in UTC')

    expect(entries[1].text()).toContain('Session: ses_01h9k5q2')
    expect(entries[1].text()).toContain('1 document · 1 gotcha')
  })

  it('renders empty state when recall list is empty', async () => {
    server.use(
      http.get('*/data/v1/recall', () =>
        HttpResponse.json({
          items: [],
          page: { next_cursor: null },
        }),
      ),
    )

    const wrapper = mount(RecallPanel, {
      props: {
        projectId: 'prj_billing_01',
        runId: 'run-empty',
      },
    })

    await flushPromises()

    expect(wrapper.get('[data-testid="recall-empty"]').text()).toContain(
      'No documents or gotchas recalled for this run.',
    )
  })
})
