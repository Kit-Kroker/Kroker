import { describe, expect, it } from 'vitest'
import { mount } from '@vue/test-utils'
import type { components } from '../../api/generated/data-plane/schema'
import DesignInspector from './DesignInspector.vue'
import type { CatalogInfo, InspectorPort } from './graphEditor.adapter'

// T2204 K7 (NFR-P7-12): connecting by keyboard. For each OUT port with at
// least one compatible target the inspector offers a select named
// "Connect <port> to" whose options carry "<node>/<port>" values; choosing
// one emits the connection and the select resets. A port with no compatible
// target shows no select.

type GraphNode = components['schemas']['GraphDocument']['nodes'][number]

const node = (over: Partial<GraphNode> & { id: string }): GraphNode =>
  ({
    type: 'step',
    stage: 'build',
    ports: [],
    ...over,
  }) as GraphNode

const port = (
  over: Partial<InspectorPort> & { name: string; direction: 'in' | 'out' },
): InspectorPort => ({ key: `${over.direction}:${over.name}`, payload: '', edges: 0, ...over })

const info: CatalogInfo | null = null

const NODE = node({ id: 'review_pack', type: 'reviewer', stage: 'build' })

const PORTS: InspectorPort[] = [
  port({ name: 'brief', direction: 'in' }),
  port({ name: 'result', direction: 'out' }),
]

const TARGETS = { result: ['gate_check/result', 'verify/result'] }

function mountInspector(
  props: {
    ports?: InspectorPort[]
    connectTargets?: Record<string, string[]>
  } = {},
) {
  const w = mount(DesignInspector, {
    props: {
      node: NODE,
      ports: props.ports ?? PORTS,
      info,
      connectTargets: props.connectTargets ?? {},
    },
  })
  return w
}

describe('DesignInspector connect (T2204 K7)', () => {
  it('each OUT port with compatible targets offers a labelled select', async () => {
    const w = mountInspector({ connectTargets: TARGETS })
    const select = w.get('[data-testid="inspector-connect-result"]')
    expect(select.attributes('aria-label')).toBe('Connect result to')
    const options = select.findAll('option').map((o) => ({
      value: o.attributes('value'),
      text: o.text(),
    }))
    expect(options[0]).toMatchObject({ value: '' })
    expect(options.slice(1).map((o) => o.value)).toEqual(['gate_check/result', 'verify/result'])
  })

  it('a port with no compatible target shows no select', () => {
    const w = mountInspector({ connectTargets: {} })
    expect(w.find('[data-testid="inspector-connect-result"]').exists()).toBe(false)
    expect(w.find('[data-testid="inspector-connect-brief"]').exists()).toBe(false)
  })

  it('choosing a target emits the connection and resets the select', async () => {
    const w = mountInspector({ connectTargets: TARGETS })
    const select = w.get('[data-testid="inspector-connect-result"]')
    await select.setValue('gate_check/result')
    expect(w.emitted('connect')).toEqual([
      [{ node: 'review_pack', port: 'result', target: 'gate_check/result' }],
    ])
    expect((select.element as HTMLSelectElement).value).toBe('')
  })
})
