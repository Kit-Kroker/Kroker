/**
 * Per-test overrides of the generated MSW handlers, for the fidelity specs
 * (027 T1110). Only the MSW worker imports this module, so it is in no
 * production build.
 */
import { delay, getResponse, http, HttpResponse, type HttpHandler } from 'msw'
import { CONTROL_PLANE_BASE_URL } from './generated/control-plane/client'
import { DATA_PLANE_BASE_URL } from './generated/data-plane/client'

type Method = 'GET' | 'POST' | 'PUT' | 'PATCH' | 'DELETE'

/** Replay a named `x-kroker-example` case, or answer with a body. */
/** Replay a named `x-kroker-example` case, or answer with a body (delayMs holds the response, for a busy line). */
export type Override = { case: string } | { status?: number; body: unknown; delayMs?: number }

/** Keyed by method and contract path, e.g. `GET /runs/{run_id}`. */
export type Scenario = Partial<Record<`${Method} /${string}`, Override>>

/** The generated handlers, with the scenario's overrides ahead of them. */
export function scenarioHandlers(
  scenario: Scenario | undefined,
  generated: HttpHandler[],
): HttpHandler[] {
  const entries = Object.entries(scenario ?? {}) as [string, Override][]
  const overrides = entries.flatMap(([key, override]) => {
    const [method, path] = key.split(' ')
    const verb = method.toLowerCase() as Lowercase<Method>
    const pattern = path.replace(/\{([^}]+)\}/g, ':$1')
    return [CONTROL_PLANE_BASE_URL, DATA_PLANE_BASE_URL].map((base) =>
      http[verb](`*${base}${pattern}`, async ({ request }) => {
        if ('case' in override) {
          const headers = new Headers(request.headers)
          headers.set('x-kroker-example', override.case)
          // The generated handler answers 501 to a case it does not have.
          return getResponse(generated, new Request(request, { headers }))
        }
        if (override.delayMs) await delay(override.delayMs)
        const status = override.status ?? 200
        return HttpResponse.json(override.body as never, {
          status,
          headers: status >= 400 ? { 'content-type': 'application/problem+json' } : undefined,
        })
      }),
    )
  })
  return [...overrides, ...generated]
}
