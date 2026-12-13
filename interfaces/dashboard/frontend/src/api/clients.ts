import type { Client, ClientOptions, Middleware } from 'openapi-fetch'
import { CONTROL_PLANE_BASE_URL, createControlPlaneClient } from './generated/control-plane/client'
import type { paths as ControlPlanePaths } from './generated/control-plane/schema'
import { DATA_PLANE_BASE_URL, createDataPlaneClient } from './generated/data-plane/client'
import type { paths as DataPlanePaths } from './generated/data-plane/schema'

const UNSAFE_METHODS = new Set(['POST', 'PUT', 'PATCH', 'DELETE'])
const CSRF_COOKIE_NAME = 'kroker_csrf'

let inMemoryGatewayToken: string | null = null

export function setGatewayToken(token: string | null): void {
  inMemoryGatewayToken = token && token.length > 0 ? token : null
}

export function getGatewayToken(): string | null {
  return inMemoryGatewayToken
}

export function readCookie(name: string, cookieString?: string): string | null {
  const source =
    cookieString !== undefined
      ? cookieString
      : typeof document !== 'undefined'
        ? document.cookie
        : ''
  if (!source) return null
  for (const part of source.split(';')) {
    const eq = part.indexOf('=')
    if (eq === -1) continue
    const key = part.slice(0, eq).trim()
    if (key === name) {
      const raw = part.slice(eq + 1).trim()
      try {
        return decodeURIComponent(raw)
      } catch {
        return raw
      }
    }
  }
  return null
}

export function getCsrfTokenFromCookie(): string | null {
  return readCookie(CSRF_COOKIE_NAME)
}

export interface KrokerClientsOptions {
  controlBaseUrl?: string
  dataBaseUrl?: string
  fetch?: ClientOptions['fetch']
  getCsrfToken?: () => string | null
  getGatewayToken?: () => string | null
  exampleHeader?: () => string | null
}

export interface KrokerClients {
  controlPlane: Client<ControlPlanePaths>
  dataPlane: Client<DataPlanePaths>
}

function resolveBaseUrl(basePath: string): string {
  if (
    typeof window !== 'undefined' &&
    window.location?.origin &&
    window.location.origin !== 'null' &&
    basePath.startsWith('/')
  ) {
    return `${window.location.origin}${basePath}`
  }
  return basePath
}

export function createKrokerClients(options: KrokerClientsOptions = {}): KrokerClients {
  const getCsrf = options.getCsrfToken ?? getCsrfTokenFromCookie
  const getGateway = options.getGatewayToken ?? getGatewayToken
  const getExample = options.exampleHeader

  const resolvedFetch: ClientOptions['fetch'] =
    options.fetch ?? ((input) => globalThis.fetch(input))

  const controlPlane = createControlPlaneClient({
    baseUrl: options.controlBaseUrl ?? resolveBaseUrl(CONTROL_PLANE_BASE_URL),
    fetch: resolvedFetch,
  })

  const dataPlane = createDataPlaneClient({
    baseUrl: options.dataBaseUrl ?? resolveBaseUrl(DATA_PLANE_BASE_URL),
    fetch: resolvedFetch,
  })

  const controlMiddleware: Middleware = {
    onRequest({ request }) {
      if (UNSAFE_METHODS.has(request.method.toUpperCase())) {
        const csrf = getCsrf()
        if (csrf) {
          request.headers.set('X-CSRF-Token', csrf)
        }
      }
      const example = getExample?.()
      if (example) {
        request.headers.set('x-kroker-example', example)
      }
      return request
    },
  }

  const dataMiddleware: Middleware = {
    onRequest({ request }) {
      const token = getGateway()
      if (token) {
        request.headers.set('Authorization', `Bearer ${token}`)
      }
      const example = getExample?.()
      if (example) {
        request.headers.set('x-kroker-example', example)
      }
      return request
    },
  }

  controlPlane.use(controlMiddleware)
  dataPlane.use(dataMiddleware)

  return { controlPlane, dataPlane }
}

export const { controlPlane, dataPlane } = createKrokerClients()
