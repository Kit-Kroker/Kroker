import { setupWorker } from 'msw/browser'
import { handlers } from './generated/msw/handlers'

export async function startMswBrowser(): Promise<void> {
  const worker = setupWorker(...handlers)
  await worker.start({ onUnhandledRequest: 'bypass' })
}
