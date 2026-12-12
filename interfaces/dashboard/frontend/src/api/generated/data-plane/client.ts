// generated — do not edit
// source: api/data-plane — regenerate with `python -m scripts.contracts.codegen ts`
/// <reference path="../client.test.ts" />
import createClient, { type Client, type ClientOptions } from 'openapi-fetch'
import type { paths } from './schema'

/** Where the contract serves the data-plane. */
export const DATA_PLANE_BASE_URL = '/data/v1'

/** A client of the data-plane: the type checker refuses a call the contract does not define. */
export function createDataPlaneClient(options: ClientOptions = {}): Client<paths> {
  return createClient<paths>({ baseUrl: DATA_PLANE_BASE_URL, ...options })
}
