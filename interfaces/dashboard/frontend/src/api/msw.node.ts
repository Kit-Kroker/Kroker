import { setupServer } from 'msw/node'
import type { HttpHandler } from 'msw'
import { afterAll, afterEach, beforeAll } from 'vitest'
import { handlers } from './generated/msw/handlers'

export type MswNodeServer = ReturnType<typeof setupServer>

export function createMswServer(...extraHandlers: HttpHandler[]): MswNodeServer {
  return setupServer(...extraHandlers, ...handlers)
}

export function useMswServer(...extraHandlers: HttpHandler[]): MswNodeServer {
  const server = createMswServer(...extraHandlers)
  beforeAll(() => {
    server.listen({ onUnhandledRequest: 'error' })
  })
  afterEach(() => {
    server.resetHandlers()
  })
  afterAll(() => {
    server.close()
  })
  return server
}
