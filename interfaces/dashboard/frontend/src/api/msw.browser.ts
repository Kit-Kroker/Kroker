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
  const worker = setupWorker(...scenarioHandlers(window.__krokerScenario, handlers))
  await worker.start({ onUnhandledRequest: 'bypass' })
}
