// generated — do not edit
// source: api/control-plane — regenerate with `python -m scripts.contracts.codegen ts`
/// <reference path="../client.test.ts" />
import createClient, { type Client, type ClientOptions } from 'openapi-fetch'
import type { paths } from './schema'

/** Where the contract serves the control-plane. */
export const CONTROL_PLANE_BASE_URL = '/api/v1'

/** A client of the control-plane: the type checker refuses a call the contract does not define. */
export function createControlPlaneClient(options: ClientOptions = {}): Client<paths> {
  return createClient<paths>({ baseUrl: CONTROL_PLANE_BASE_URL, ...options })
}
