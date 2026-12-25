import { setupWorker } from 'msw/browser'
import { handlers } from './generated/msw/handlers'
import { scenarioHandlers, type Scenario } from './msw.scenario'

declare global {
  interface Window {
    /** Set by a test before the app boots (ui/fidelity/harness.ts). */
    __krokerScenario?: Scenario
  }
}

export async function startMswBrowser(): Promise<void> {
  // `?demo` walks v14 §0.1's path over state held in memory (msw.demo.ts).
  const demo = new URLSearchParams(window.location.search).has('demo')
    ? (await import('./msw.demo')).demoHandlers()
    : []
  const worker = setupWorker(...demo, ...scenarioHandlers(window.__krokerScenario, handlers))
  await worker.start({ onUnhandledRequest: 'bypass' })
}
