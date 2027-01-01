// generated — do not edit
// source: api/control-plane, api/data-plane — regenerate with `python -m scripts.contracts.codegen msw`
import { setupServer } from 'msw/node'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { handlers } from './handlers'
import { CONTROL_PLANE_BASE_URL, createControlPlaneClient } from '../control-plane/client'
import { DATA_PLANE_BASE_URL, createDataPlaneClient } from '../data-plane/client'

const server = setupServer(...handlers)
beforeAll(() => server.listen({ onUnhandledRequest: 'error' }))
afterAll(() => server.close())

const liveFetch: typeof fetch = (input, init) => globalThis.fetch(input, init)
const control_plane = createControlPlaneClient({ baseUrl: `https://kroker.test${CONTROL_PLANE_BASE_URL}`, fetch: liveFetch })
const data_plane = createDataPlaneClient({ baseUrl: `https://kroker.test${DATA_PLANE_BASE_URL}`, fetch: liveFetch })

const operations: Array<[string, () => Promise<Response>]> = [
  ['control-plane GET /me', () => control_plane.GET('/me').then((r) => r.response)],
  ['control-plane PATCH /me/preferences', () => control_plane.PATCH('/me/preferences', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /me/pats', () => control_plane.GET('/me/pats').then((r) => r.response)],
  ['control-plane POST /me/pats', () => control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /me/pats/{pat_id}', () => control_plane.DELETE('/me/pats/{pat_id}', { params: { path: { 'pat_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /auth/logout', () => control_plane.POST('/auth/logout').then((r) => r.response)],
  ['control-plane POST /bootstrap/owner', () => control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /gateway-tokens', () => control_plane.POST('/gateway-tokens').then((r) => r.response)],
  ['control-plane GET /company', () => control_plane.GET('/company').then((r) => r.response)],
  ['control-plane PATCH /company', () => control_plane.PATCH('/company', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /people', () => control_plane.GET('/people').then((r) => r.response)],
  ['control-plane GET /projects', () => control_plane.GET('/projects').then((r) => r.response)],
  ['control-plane POST /projects', () => control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /projects/{project_id}', () => control_plane.GET('/projects/{project_id}', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /projects/{project_id}', () => control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /projects/{project_id}/members', () => control_plane.GET('/projects/{project_id}/members', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /projects/{project_id}/members', () => control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /projects/{project_id}/members/{member_id}', () => control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /projects/{project_id}/members/{member_id}', () => control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /projects/{project_id}/deciders', () => control_plane.GET('/projects/{project_id}/deciders', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /projects/{project_id}/deciders', () => control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /capabilities', () => control_plane.GET('/capabilities').then((r) => r.response)],
  ['control-plane PUT /license', () => control_plane.PUT('/license', { body: {} as never }).then((r) => r.response)],
  ['control-plane GET /health/planes', () => control_plane.GET('/health/planes').then((r) => r.response)],
  ['control-plane GET /audit', () => control_plane.GET('/audit').then((r) => r.response)],
  ['control-plane GET /decisions', () => control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /decisions/{decision_id}', () => control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /decisions/{decision_id}/answer', () => control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /proposals', () => control_plane.GET('/proposals').then((r) => r.response)],
  ['control-plane GET /proposals/{proposal_id}', () => control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /proposals/{proposal_id}/measure', () => control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /proposals/{proposal_id}/apply', () => control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /proposals/{proposal_id}/dismiss', () => control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /runs', () => control_plane.GET('/runs').then((r) => r.response)],
  ['control-plane POST /runs', () => control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /runs/counters', () => control_plane.GET('/runs/counters').then((r) => r.response)],
  ['control-plane GET /runs/{run_id}', () => control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /runs/{run_id}/graph', () => control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /runs/{run_id}/decisions', () => control_plane.GET('/runs/{run_id}/decisions', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /runs/{run_id}/steer', () => control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /runs/{run_id}/cancel', () => control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /runs/{run_id}/tasks/{task_id}/pull', () => control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /runs/{run_id}/tasks/{task_id}/push', () => control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /runs/{run_id}/tasks/{task_id}/release', () => control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /chat/threads', () => control_plane.GET('/chat/threads', { params: { query: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /chat/threads', () => control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /chat/threads/{thread_id}', () => control_plane.GET('/chat/threads/{thread_id}', { params: { path: { 'thread_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /chat/threads/{thread_id}', () => control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /chat/threads/{thread_id}/messages', () => control_plane.GET('/chat/threads/{thread_id}/messages', { params: { path: { 'thread_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /chat/threads/{thread_id}/messages', () => control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /chat/threads/{thread_id}/cards/{card_id}/confirm', () => control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /chat/threads/{thread_id}/cards/{card_id}/cancel', () => control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /chat/threads/{thread_id}/participants/{user_id}', () => control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /chat/threads/{thread_id}/participants/{user_id}', () => control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /events', () => control_plane.GET('/events').then((r) => r.response)],
  ['control-plane GET /pipelines', () => control_plane.GET('/pipelines').then((r) => r.response)],
  ['control-plane POST /pipelines', () => control_plane.POST('/pipelines', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /pipelines/{pipeline_id}', () => control_plane.GET('/pipelines/{pipeline_id}', { params: { path: { 'pipeline_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /pipelines/{pipeline_id}/draft', () => control_plane.GET('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /pipelines/{pipeline_id}/draft', () => control_plane.DELETE('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /pipelines/{pipeline_id}/draft', () => control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /pipelines/{pipeline_id}/draft/measure', () => control_plane.POST('/pipelines/{pipeline_id}/draft/measure', { params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /measurements/{run_id}', () => control_plane.GET('/measurements/{run_id}', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /pipelines/{pipeline_id}/publish', () => control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /pipelines/{pipeline_id}/versions', () => control_plane.GET('/pipelines/{pipeline_id}/versions', { params: { path: { 'pipeline_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /pipelines/{pipeline_id}/versions/{version_id}', () => control_plane.GET('/pipelines/{pipeline_id}/versions/{version_id}', { params: { path: { 'pipeline_id': 'x', 'version_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /pipelines/{pipeline_id}/live', () => control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /graphs/catalog', () => control_plane.GET('/graphs/catalog').then((r) => r.response)],
  ['control-plane GET /graphs/shipped', () => control_plane.GET('/graphs/shipped').then((r) => r.response)],
  ['control-plane POST /graphs/parse', () => control_plane.POST('/graphs/parse', { body: {} as never }).then((r) => r.response)],
  ['control-plane POST /graphs/serialize', () => control_plane.POST('/graphs/serialize', { body: {} as never }).then((r) => r.response)],
  ['control-plane POST /graphs/validate', () => control_plane.POST('/graphs/validate', { body: {} as never }).then((r) => r.response)],
  ['control-plane POST /graphs', () => control_plane.POST('/graphs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /graphs/{sha}', () => control_plane.GET('/graphs/{sha}', { params: { path: { 'sha': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /compare', () => control_plane.GET('/compare').then((r) => r.response)],
  ['control-plane GET /interfaces', () => control_plane.GET('/interfaces').then((r) => r.response)],
  ['control-plane POST /benchmarks', () => control_plane.POST('/benchmarks', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /benchmarks/{run_id}/score', () => control_plane.POST('/benchmarks/{run_id}/score', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agents', () => control_plane.GET('/agents').then((r) => r.response)],
  ['control-plane POST /agents', () => control_plane.POST('/agents', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agents/{agent_id}', () => control_plane.GET('/agents/{agent_id}', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agents/{agent_id}/config', () => control_plane.GET('/agents/{agent_id}/config', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agents/{agent_id}/draft', () => control_plane.GET('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /agents/{agent_id}/draft', () => control_plane.DELETE('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /agents/{agent_id}/draft', () => control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /agents/{agent_id}/draft/measure', () => control_plane.POST('/agents/{agent_id}/draft/measure', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agents/{agent_id}/versions', () => control_plane.GET('/agents/{agent_id}/versions', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /agents/{agent_id}/live', () => control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /agents/{agent_id}/publish', () => control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /agents/{agent_id}/dry-run', () => control_plane.POST('/agents/{agent_id}/dry-run', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /harnesses', () => control_plane.GET('/harnesses').then((r) => r.response)],
  ['control-plane POST /harnesses/{harness_id}/install', () => control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /builder/sessions', () => control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /builder/sessions/{session_id}/messages', () => control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /builder/sessions/{session_id}', () => control_plane.GET('/builder/sessions/{session_id}', { params: { path: { 'session_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /lab/rules/draft', () => control_plane.GET('/lab/rules/draft').then((r) => r.response)],
  ['control-plane PATCH /lab/rules/draft', () => control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /lab/rules/publish', () => control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /lab/experiments/{experiment_id}/draft', () => control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /automations', () => control_plane.GET('/automations').then((r) => r.response)],
  ['control-plane POST /automations', () => control_plane.POST('/automations', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /automation-templates', () => control_plane.GET('/automation-templates').then((r) => r.response)],
  ['control-plane GET /automations/{automation_id}', () => control_plane.GET('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /automations/{automation_id}', () => control_plane.DELETE('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /automations/{automation_id}', () => control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /automations/{automation_id}/enabled', () => control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /automations/{automation_id}/go-live', () => control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /automations/{automation_id}/runs', () => control_plane.GET('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane POST /automations/{automation_id}/runs', () => control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /connections', () => control_plane.GET('/connections').then((r) => r.response)],
  ['control-plane POST /connections', () => control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /connections/{connection_id}', () => control_plane.GET('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /connections/{connection_id}', () => control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PATCH /connections/{connection_id}', () => control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /projects/{project_id}/bindings', () => control_plane.GET('/projects/{project_id}/bindings', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /projects/{project_id}/bindings', () => control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /projects/{project_id}/agent-access', () => control_plane.GET('/projects/{project_id}/agent-access', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /projects/{project_id}/agent-access', () => control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /models', () => control_plane.GET('/models').then((r) => r.response)],
  ['control-plane POST /models/providers', () => control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /models/routing', () => control_plane.GET('/models/routing', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /models/routing', () => control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /budgets', () => control_plane.GET('/budgets').then((r) => r.response)],
  ['control-plane PUT /budgets', () => control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agent-connections', () => control_plane.GET('/agent-connections').then((r) => r.response)],
  ['control-plane POST /agent-connections', () => control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /agent-connections/{session_id}', () => control_plane.GET('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane DELETE /agent-connections/{session_id}', () => control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /projects/{project_id}/quotas', () => control_plane.GET('/projects/{project_id}/quotas', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /projects/{project_id}/quotas', () => control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /brain/spaces', () => control_plane.GET('/brain/spaces', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /brain/spaces/{space_id}', () => control_plane.GET('/brain/spaces/{space_id}', { params: { path: { 'space_id': 'x' } } as never }).then((r) => r.response)],
  ['control-plane PUT /brain/spaces/{space_id}', () => control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /metrics/kpis', () => control_plane.GET('/metrics/kpis', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /metrics/closed-runs', () => control_plane.GET('/metrics/closed-runs', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /metrics/run-time', () => control_plane.GET('/metrics/run-time', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /metrics/by-source', () => control_plane.GET('/metrics/by-source', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /metrics/chain-vs-swarm', () => control_plane.GET('/metrics/chain-vs-swarm', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)],
  ['control-plane GET /metrics/decisions', () => control_plane.GET('/metrics/decisions', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /artifacts', () => data_plane.GET('/artifacts', { params: { query: { 'project': 'x', 'kind': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /artifacts/{artifact_id}', () => data_plane.GET('/artifacts/{artifact_id}', { params: { path: { 'artifact_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /artifacts/{artifact_id}/content', () => data_plane.GET('/artifacts/{artifact_id}/content', { params: { path: { 'artifact_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /recall', () => data_plane.GET('/recall', { params: { query: { 'project': 'x', 'run': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /board/projects', () => data_plane.GET('/board/projects').then((r) => r.response)],
  ['data-plane GET /runs/{run_id}/board/tasks', () => data_plane.GET('/runs/{run_id}/board/tasks', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /runs/{run_id}/board/tasks/{task_id}', () => data_plane.GET('/runs/{run_id}/board/tasks/{task_id}', { params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane PATCH /runs/{run_id}/board/tasks/{task_id}', () => data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /runs/{run_id}/board/events', () => data_plane.GET('/runs/{run_id}/board/events', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /runs/{run_id}/board/stats', () => data_plane.GET('/runs/{run_id}/board/stats', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane POST /runs/{run_id}/board/tasks/{task_id}/claim', () => data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /runs/{run_id}/activity', () => data_plane.GET('/runs/{run_id}/activity', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /runs/{run_id}/sessions/{session_id}/events', () => data_plane.GET('/runs/{run_id}/sessions/{session_id}/events', { params: { path: { 'run_id': 'x', 'session_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /brain/spaces/{space_id}/documents', () => data_plane.GET('/brain/spaces/{space_id}/documents', { params: { path: { 'space_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /brain/documents/{doc_id}', () => data_plane.GET('/brain/documents/{doc_id}', { params: { path: { 'doc_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane PUT /brain/documents/{doc_id}', () => data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /brain/documents/{doc_id}/versions', () => data_plane.GET('/brain/documents/{doc_id}/versions', { params: { path: { 'doc_id': 'x' }, query: { 'author': 'x' } } as never }).then((r) => r.response)],
  ['data-plane POST /brain/versions/{version_id}/revert', () => data_plane.POST('/brain/versions/{version_id}/revert', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['data-plane POST /brain/sessions/{session_id}/revert', () => data_plane.POST('/brain/sessions/{session_id}/revert', { params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['data-plane POST /brain/versions/{version_id}/revert-request', () => data_plane.POST('/brain/versions/{version_id}/revert-request', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /brain/edits', () => data_plane.GET('/brain/edits', { params: { query: { 'project': 'x', 'author': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /brain/quarantine', () => data_plane.GET('/brain/quarantine', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)],
  ['data-plane POST /brain/quarantine/{item_id}', () => data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /lab/experiments', () => data_plane.GET('/lab/experiments').then((r) => r.response)],
  ['data-plane GET /lab/experiments/{experiment_id}', () => data_plane.GET('/lab/experiments/{experiment_id}', { params: { path: { 'experiment_id': 'x' } } as never }).then((r) => r.response)],
  ['data-plane GET /lab/islands', () => data_plane.GET('/lab/islands').then((r) => r.response)],
  ['data-plane GET /lab/case-sets', () => data_plane.GET('/lab/case-sets').then((r) => r.response)],
  ['data-plane GET /lab/rules', () => data_plane.GET('/lab/rules').then((r) => r.response)],
  ['data-plane GET /lab/health', () => data_plane.GET('/lab/health').then((r) => r.response)],
  ['data-plane GET /lab/finalists', () => data_plane.GET('/lab/finalists').then((r) => r.response)],
  ['data-plane GET /quotas/usage', () => data_plane.GET('/quotas/usage', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)],
  ['data-plane PUT /secrets/{name}', () => data_plane.PUT('/secrets/{name}', { body: {} as never, params: { path: { 'name': 'x' } } as never }).then((r) => r.response)],
  ['data-plane POST /codec/decode', () => data_plane.POST('/codec/decode', { body: {} as never }).then((r) => r.response)],
  ['data-plane POST /codec/encode', () => data_plane.POST('/codec/encode', { body: {} as never }).then((r) => r.response)],
  ['data-plane POST /hooks/{automation_id}', () => data_plane.POST('/hooks/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)],
]

describe('generated MSW coverage', () => {
  it('serves every operation from its example', async () => {
    for (const [name, call] of operations) {
      const response = await call()
      expect(response.status, name).toBeGreaterThanOrEqual(200)
      expect(response.status, name).toBeLessThan(300)
    }
  })
  it('control-plane identity_getMe', async () => {
    const response = await control_plane.GET('/me').then((r) => r.response)
    expect(response.status, 'control-plane identity_getMe').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_getMe').toBeLessThan(300)
  })
  it('control-plane identity_updatePreferences', async () => {
    const response = await control_plane.PATCH('/me/preferences', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane identity_updatePreferences').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_updatePreferences').toBeLessThan(300)
  })
  it('control-plane identity_listPats', async () => {
    const response = await control_plane.GET('/me/pats').then((r) => r.response)
    expect(response.status, 'control-plane identity_listPats').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_listPats').toBeLessThan(300)
  })
  it('control-plane identity_createPat', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane identity_createPat').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_createPat').toBeLessThan(300)
  })
  it('control-plane identity_revokePat', async () => {
    const response = await control_plane.DELETE('/me/pats/{pat_id}', { params: { path: { 'pat_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane identity_revokePat').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_revokePat').toBeLessThan(300)
  })
  it('control-plane identity_startLogin', async () => {
    const response = await control_plane.GET('/auth/login', { redirect: 'manual' }).then((r) => r.response)
    expect(response.status).toBe(302)
    expect(response.headers.get('location')).toBe('https://idp.example/authorize?response_type=code&client_id=synthetic-client&redirect_uri=https%3A%2F%2Fconsole.example%2Fauth%2Fcallback&scope=openid&state=synthetic-state&code_challenge=synthetic-challenge&code_challenge_method=S256')
  })
  it('control-plane identity_completeLogin', async () => {
    const response = await control_plane.GET('/auth/callback', { redirect: 'manual', params: { query: { 'code': 'x', 'state': 'x' } } as never }).then((r) => r.response)
    expect(response.status).toBe(302)
    expect(response.headers.get('location')).toBe('/')
  })
  it('control-plane identity_logoutSession', async () => {
    const response = await control_plane.POST('/auth/logout').then((r) => r.response)
    expect(response.status, 'control-plane identity_logoutSession').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_logoutSession').toBeLessThan(300)
  })
  it('control-plane identity_bootstrapOwner', async () => {
    const response = await control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane identity_bootstrapOwner').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_bootstrapOwner').toBeLessThan(300)
  })
  it('control-plane identity_mintGatewayToken', async () => {
    const response = await control_plane.POST('/gateway-tokens').then((r) => r.response)
    expect(response.status, 'control-plane identity_mintGatewayToken').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane identity_mintGatewayToken').toBeLessThan(300)
  })
  it('control-plane projects_getCompany', async () => {
    const response = await control_plane.GET('/company').then((r) => r.response)
    expect(response.status, 'control-plane projects_getCompany').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_getCompany').toBeLessThan(300)
  })
  it('control-plane projects_updateCompany', async () => {
    const response = await control_plane.PATCH('/company', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_updateCompany').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_updateCompany').toBeLessThan(300)
  })
  it('control-plane projects_listPeople', async () => {
    const response = await control_plane.GET('/people').then((r) => r.response)
    expect(response.status, 'control-plane projects_listPeople').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_listPeople').toBeLessThan(300)
  })
  it('control-plane projects_listProjects', async () => {
    const response = await control_plane.GET('/projects').then((r) => r.response)
    expect(response.status, 'control-plane projects_listProjects').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_listProjects').toBeLessThan(300)
  })
  it('control-plane projects_createProject', async () => {
    const response = await control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_createProject').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_createProject').toBeLessThan(300)
  })
  it('control-plane projects_getProject', async () => {
    const response = await control_plane.GET('/projects/{project_id}', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_getProject').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_getProject').toBeLessThan(300)
  })
  it('control-plane projects_updateProject', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_updateProject').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_updateProject').toBeLessThan(300)
  })
  it('control-plane projects_listMembers', async () => {
    const response = await control_plane.GET('/projects/{project_id}/members', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_listMembers').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_listMembers').toBeLessThan(300)
  })
  it('control-plane projects_inviteMember', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_inviteMember').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_inviteMember').toBeLessThan(300)
  })
  it('control-plane projects_removeMember', async () => {
    const response = await control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_removeMember').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_removeMember').toBeLessThan(300)
  })
  it('control-plane projects_changeMemberRole', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_changeMemberRole').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_changeMemberRole').toBeLessThan(300)
  })
  it('control-plane projects_getDeciders', async () => {
    const response = await control_plane.GET('/projects/{project_id}/deciders', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_getDeciders').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_getDeciders').toBeLessThan(300)
  })
  it('control-plane projects_updateDeciders', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane projects_updateDeciders').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane projects_updateDeciders').toBeLessThan(300)
  })
  it('control-plane capabilities_getCapabilities', async () => {
    const response = await control_plane.GET('/capabilities').then((r) => r.response)
    expect(response.status, 'control-plane capabilities_getCapabilities').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane capabilities_getCapabilities').toBeLessThan(300)
  })
  it('control-plane capabilities_uploadLicense', async () => {
    const response = await control_plane.PUT('/license', { body: {} as never }).then((r) => r.response)
    expect(response.status, 'control-plane capabilities_uploadLicense').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane capabilities_uploadLicense').toBeLessThan(300)
  })
  it('control-plane capabilities_getPlaneHealth', async () => {
    const response = await control_plane.GET('/health/planes').then((r) => r.response)
    expect(response.status, 'control-plane capabilities_getPlaneHealth').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane capabilities_getPlaneHealth').toBeLessThan(300)
  })
  it('control-plane audit_listEntries', async () => {
    const response = await control_plane.GET('/audit').then((r) => r.response)
    expect(response.status, 'control-plane audit_listEntries').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane audit_listEntries').toBeLessThan(300)
  })
  it('control-plane decisions_listDecisions', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_listDecisions').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_listDecisions').toBeLessThan(300)
  })
  it('control-plane decisions_getDecision', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_getDecision').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_getDecision').toBeLessThan(300)
  })
  it('control-plane decisions_answerDecision', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_answerDecision').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_answerDecision').toBeLessThan(300)
  })
  it('control-plane decisions_listProposals', async () => {
    const response = await control_plane.GET('/proposals').then((r) => r.response)
    expect(response.status, 'control-plane decisions_listProposals').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_listProposals').toBeLessThan(300)
  })
  it('control-plane decisions_getProposal', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_getProposal').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_getProposal').toBeLessThan(300)
  })
  it('control-plane decisions_measureProposal', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_measureProposal').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_measureProposal').toBeLessThan(300)
  })
  it('control-plane decisions_applyProposal', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_applyProposal').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_applyProposal').toBeLessThan(300)
  })
  it('control-plane decisions_dismissProposal', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane decisions_dismissProposal').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane decisions_dismissProposal').toBeLessThan(300)
  })
  it('control-plane work_listRuns', async () => {
    const response = await control_plane.GET('/runs').then((r) => r.response)
    expect(response.status, 'control-plane work_listRuns').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_listRuns').toBeLessThan(300)
  })
  it('control-plane work_startRun', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_startRun').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_startRun').toBeLessThan(300)
  })
  it('control-plane work_getRunCounters', async () => {
    const response = await control_plane.GET('/runs/counters').then((r) => r.response)
    expect(response.status, 'control-plane work_getRunCounters').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_getRunCounters').toBeLessThan(300)
  })
  it('control-plane work_getRun', async () => {
    const response = await control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_getRun').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_getRun').toBeLessThan(300)
  })
  it('control-plane work_getRunGraph', async () => {
    const response = await control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_getRunGraph').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_getRunGraph').toBeLessThan(300)
  })
  it('control-plane work_listRunDecisions', async () => {
    const response = await control_plane.GET('/runs/{run_id}/decisions', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_listRunDecisions').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_listRunDecisions').toBeLessThan(300)
  })
  it('control-plane work_steerRun', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_steerRun').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_steerRun').toBeLessThan(300)
  })
  it('control-plane work_cancelRun', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_cancelRun').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_cancelRun').toBeLessThan(300)
  })
  it('control-plane work_pullTask', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_pullTask').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_pullTask').toBeLessThan(300)
  })
  it('control-plane work_pushTask', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_pushTask').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_pushTask').toBeLessThan(300)
  })
  it('control-plane work_releaseTask', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane work_releaseTask').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane work_releaseTask').toBeLessThan(300)
  })
  it('control-plane chat_listThreads', async () => {
    const response = await control_plane.GET('/chat/threads', { params: { query: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_listThreads').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_listThreads').toBeLessThan(300)
  })
  it('control-plane chat_createThread', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_createThread').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_createThread').toBeLessThan(300)
  })
  it('control-plane chat_getThread', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}', { params: { path: { 'thread_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_getThread').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_getThread').toBeLessThan(300)
  })
  it('control-plane chat_updateThread', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_updateThread').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_updateThread').toBeLessThan(300)
  })
  it('control-plane chat_listMessages', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}/messages', { params: { path: { 'thread_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_listMessages').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_listMessages').toBeLessThan(300)
  })
  it('control-plane chat_postMessage', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_postMessage').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_postMessage').toBeLessThan(300)
  })
  it('control-plane chat_confirmCard', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_confirmCard').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_confirmCard').toBeLessThan(300)
  })
  it('control-plane chat_cancelCard', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_cancelCard').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_cancelCard').toBeLessThan(300)
  })
  it('control-plane chat_addParticipant', async () => {
    const response = await control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_addParticipant').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_addParticipant').toBeLessThan(300)
  })
  it('control-plane chat_removeParticipant', async () => {
    const response = await control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane chat_removeParticipant').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane chat_removeParticipant').toBeLessThan(300)
  })
  it('control-plane events_streamHints', async () => {
    const response = await control_plane.GET('/events').then((r) => r.response)
    expect(response.status, 'control-plane events_streamHints').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane events_streamHints').toBeLessThan(300)
  })
  it('control-plane factory_listPipelines', async () => {
    const response = await control_plane.GET('/pipelines').then((r) => r.response)
    expect(response.status, 'control-plane factory_listPipelines').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_listPipelines').toBeLessThan(300)
  })
  it('control-plane factory_createPipeline', async () => {
    const response = await control_plane.POST('/pipelines', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_createPipeline').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_createPipeline').toBeLessThan(300)
  })
  it('control-plane factory_getPipeline', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}', { params: { path: { 'pipeline_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_getPipeline').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getPipeline').toBeLessThan(300)
  })
  it('control-plane factory_getPipelineDraft', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_getPipelineDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getPipelineDraft').toBeLessThan(300)
  })
  it('control-plane factory_discardPipelineDraft', async () => {
    const response = await control_plane.DELETE('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_discardPipelineDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_discardPipelineDraft').toBeLessThan(300)
  })
  it('control-plane factory_updatePipelineDraft', async () => {
    const response = await control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_updatePipelineDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_updatePipelineDraft').toBeLessThan(300)
  })
  it('control-plane factory_measurePipelineDraft', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/draft/measure', { params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_measurePipelineDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_measurePipelineDraft').toBeLessThan(300)
  })
  it('control-plane factory_getMeasurement', async () => {
    const response = await control_plane.GET('/measurements/{run_id}', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_getMeasurement').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getMeasurement').toBeLessThan(300)
  })
  it('control-plane factory_publishPipeline', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_publishPipeline').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_publishPipeline').toBeLessThan(300)
  })
  it('control-plane factory_listPipelineVersions', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/versions', { params: { path: { 'pipeline_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_listPipelineVersions').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_listPipelineVersions').toBeLessThan(300)
  })
  it('control-plane factory_getPipelineVersion', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/versions/{version_id}', { params: { path: { 'pipeline_id': 'x', 'version_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_getPipelineVersion').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getPipelineVersion').toBeLessThan(300)
  })
  it('control-plane factory_setPipelineLive', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_setPipelineLive').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_setPipelineLive').toBeLessThan(300)
  })
  it('control-plane factory_getGraphCatalog', async () => {
    const response = await control_plane.GET('/graphs/catalog').then((r) => r.response)
    expect(response.status, 'control-plane factory_getGraphCatalog').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getGraphCatalog').toBeLessThan(300)
  })
  it('control-plane factory_listShippedGraphs', async () => {
    const response = await control_plane.GET('/graphs/shipped').then((r) => r.response)
    expect(response.status, 'control-plane factory_listShippedGraphs').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_listShippedGraphs').toBeLessThan(300)
  })
  it('control-plane factory_parseGraph', async () => {
    const response = await control_plane.POST('/graphs/parse', { body: {} as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_parseGraph').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_parseGraph').toBeLessThan(300)
  })
  it('control-plane factory_serializeGraph', async () => {
    const response = await control_plane.POST('/graphs/serialize', { body: {} as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_serializeGraph').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_serializeGraph').toBeLessThan(300)
  })
  it('control-plane factory_validateGraph', async () => {
    const response = await control_plane.POST('/graphs/validate', { body: {} as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_validateGraph').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_validateGraph').toBeLessThan(300)
  })
  it('control-plane factory_saveGraph', async () => {
    const response = await control_plane.POST('/graphs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_saveGraph').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_saveGraph').toBeLessThan(300)
  })
  it('control-plane factory_getGraph', async () => {
    const response = await control_plane.GET('/graphs/{sha}', { params: { path: { 'sha': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_getGraph').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getGraph').toBeLessThan(300)
  })
  it('control-plane factory_getCompare', async () => {
    const response = await control_plane.GET('/compare').then((r) => r.response)
    expect(response.status, 'control-plane factory_getCompare').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getCompare').toBeLessThan(300)
  })
  it('control-plane factory_getInterfaces', async () => {
    const response = await control_plane.GET('/interfaces').then((r) => r.response)
    expect(response.status, 'control-plane factory_getInterfaces').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_getInterfaces').toBeLessThan(300)
  })
  it('control-plane factory_startBenchmark', async () => {
    const response = await control_plane.POST('/benchmarks', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_startBenchmark').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_startBenchmark').toBeLessThan(300)
  })
  it('control-plane factory_scoreBenchmark', async () => {
    const response = await control_plane.POST('/benchmarks/{run_id}/score', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane factory_scoreBenchmark').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane factory_scoreBenchmark').toBeLessThan(300)
  })
  it('control-plane agents_listAgents', async () => {
    const response = await control_plane.GET('/agents').then((r) => r.response)
    expect(response.status, 'control-plane agents_listAgents').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_listAgents').toBeLessThan(300)
  })
  it('control-plane agents_createAgent', async () => {
    const response = await control_plane.POST('/agents', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_createAgent').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_createAgent').toBeLessThan(300)
  })
  it('control-plane agents_getAgent', async () => {
    const response = await control_plane.GET('/agents/{agent_id}', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_getAgent').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_getAgent').toBeLessThan(300)
  })
  it('control-plane agents_getAgentConfig', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/config', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_getAgentConfig').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_getAgentConfig').toBeLessThan(300)
  })
  it('control-plane agents_getAgentDraft', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_getAgentDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_getAgentDraft').toBeLessThan(300)
  })
  it('control-plane agents_discardAgentDraft', async () => {
    const response = await control_plane.DELETE('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_discardAgentDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_discardAgentDraft').toBeLessThan(300)
  })
  it('control-plane agents_updateAgentDraft', async () => {
    const response = await control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_updateAgentDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_updateAgentDraft').toBeLessThan(300)
  })
  it('control-plane agents_measureAgentDraft', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/draft/measure', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_measureAgentDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_measureAgentDraft').toBeLessThan(300)
  })
  it('control-plane agents_listAgentVersions', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/versions', { params: { path: { 'agent_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_listAgentVersions').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_listAgentVersions').toBeLessThan(300)
  })
  it('control-plane agents_setAgentLive', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_setAgentLive').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_setAgentLive').toBeLessThan(300)
  })
  it('control-plane agents_publishAgent', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_publishAgent').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_publishAgent').toBeLessThan(300)
  })
  it('control-plane agents_dryRunAgent', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/dry-run', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_dryRunAgent').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_dryRunAgent').toBeLessThan(300)
  })
  it('control-plane agents_listHarnesses', async () => {
    const response = await control_plane.GET('/harnesses').then((r) => r.response)
    expect(response.status, 'control-plane agents_listHarnesses').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_listHarnesses').toBeLessThan(300)
  })
  it('control-plane agents_installHarness', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_installHarness').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_installHarness').toBeLessThan(300)
  })
  it('control-plane agents_startBuilderSession', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_startBuilderSession').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_startBuilderSession').toBeLessThan(300)
  })
  it('control-plane agents_postBuilderMessage', async () => {
    const response = await control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_postBuilderMessage').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_postBuilderMessage').toBeLessThan(300)
  })
  it('control-plane agents_getBuilderSession', async () => {
    const response = await control_plane.GET('/builder/sessions/{session_id}', { params: { path: { 'session_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agents_getBuilderSession').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agents_getBuilderSession').toBeLessThan(300)
  })
  it('control-plane lab_getRulesDraft', async () => {
    const response = await control_plane.GET('/lab/rules/draft').then((r) => r.response)
    expect(response.status, 'control-plane lab_getRulesDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane lab_getRulesDraft').toBeLessThan(300)
  })
  it('control-plane lab_updateRulesDraft', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane lab_updateRulesDraft').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane lab_updateRulesDraft').toBeLessThan(300)
  })
  it('control-plane lab_publishRules', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane lab_publishRules').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane lab_publishRules').toBeLessThan(300)
  })
  it('control-plane lab_createDraftFromExperiment', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane lab_createDraftFromExperiment').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane lab_createDraftFromExperiment').toBeLessThan(300)
  })
  it('control-plane automations_listAutomations', async () => {
    const response = await control_plane.GET('/automations').then((r) => r.response)
    expect(response.status, 'control-plane automations_listAutomations').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_listAutomations').toBeLessThan(300)
  })
  it('control-plane automations_createAutomation', async () => {
    const response = await control_plane.POST('/automations', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_createAutomation').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_createAutomation').toBeLessThan(300)
  })
  it('control-plane automations_listTemplates', async () => {
    const response = await control_plane.GET('/automation-templates').then((r) => r.response)
    expect(response.status, 'control-plane automations_listTemplates').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_listTemplates').toBeLessThan(300)
  })
  it('control-plane automations_getAutomation', async () => {
    const response = await control_plane.GET('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_getAutomation').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_getAutomation').toBeLessThan(300)
  })
  it('control-plane automations_deleteAutomation', async () => {
    const response = await control_plane.DELETE('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_deleteAutomation').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_deleteAutomation').toBeLessThan(300)
  })
  it('control-plane automations_updateAutomation', async () => {
    const response = await control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_updateAutomation').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_updateAutomation').toBeLessThan(300)
  })
  it('control-plane automations_setEnabled', async () => {
    const response = await control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_setEnabled').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_setEnabled').toBeLessThan(300)
  })
  it('control-plane automations_goLive', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_goLive').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_goLive').toBeLessThan(300)
  })
  it('control-plane automations_listAutomationRuns', async () => {
    const response = await control_plane.GET('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_listAutomationRuns').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_listAutomationRuns').toBeLessThan(300)
  })
  it('control-plane automations_runNow', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane automations_runNow').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane automations_runNow').toBeLessThan(300)
  })
  it('control-plane connections_listConnections', async () => {
    const response = await control_plane.GET('/connections').then((r) => r.response)
    expect(response.status, 'control-plane connections_listConnections').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_listConnections').toBeLessThan(300)
  })
  it('control-plane connections_createConnection', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_createConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_createConnection').toBeLessThan(300)
  })
  it('control-plane connections_getConnection', async () => {
    const response = await control_plane.GET('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_getConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_getConnection').toBeLessThan(300)
  })
  it('control-plane connections_deleteConnection', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_deleteConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_deleteConnection').toBeLessThan(300)
  })
  it('control-plane connections_updateConnection', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_updateConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_updateConnection').toBeLessThan(300)
  })
  it('control-plane connections_getBindings', async () => {
    const response = await control_plane.GET('/projects/{project_id}/bindings', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_getBindings').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_getBindings').toBeLessThan(300)
  })
  it('control-plane connections_updateBindings', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_updateBindings').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_updateBindings').toBeLessThan(300)
  })
  it('control-plane connections_getAgentAccess', async () => {
    const response = await control_plane.GET('/projects/{project_id}/agent-access', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_getAgentAccess').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_getAgentAccess').toBeLessThan(300)
  })
  it('control-plane connections_updateAgentAccess', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_updateAgentAccess').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_updateAgentAccess').toBeLessThan(300)
  })
  it('control-plane connections_listModels', async () => {
    const response = await control_plane.GET('/models').then((r) => r.response)
    expect(response.status, 'control-plane connections_listModels').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_listModels').toBeLessThan(300)
  })
  it('control-plane connections_addModelProvider', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_addModelProvider').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_addModelProvider').toBeLessThan(300)
  })
  it('control-plane connections_getRouting', async () => {
    const response = await control_plane.GET('/models/routing', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_getRouting').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_getRouting').toBeLessThan(300)
  })
  it('control-plane connections_updateRouting', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_updateRouting').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_updateRouting').toBeLessThan(300)
  })
  it('control-plane connections_getBudgets', async () => {
    const response = await control_plane.GET('/budgets').then((r) => r.response)
    expect(response.status, 'control-plane connections_getBudgets').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_getBudgets').toBeLessThan(300)
  })
  it('control-plane connections_updateBudgets', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane connections_updateBudgets').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane connections_updateBudgets').toBeLessThan(300)
  })
  it('control-plane agentAccess_listConnections', async () => {
    const response = await control_plane.GET('/agent-connections').then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_listConnections').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_listConnections').toBeLessThan(300)
  })
  it('control-plane agentAccess_createConnection', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_createConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_createConnection').toBeLessThan(300)
  })
  it('control-plane agentAccess_getConnection', async () => {
    const response = await control_plane.GET('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_getConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_getConnection').toBeLessThan(300)
  })
  it('control-plane agentAccess_revokeConnection', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_revokeConnection').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_revokeConnection').toBeLessThan(300)
  })
  it('control-plane agentAccess_getQuotas', async () => {
    const response = await control_plane.GET('/projects/{project_id}/quotas', { params: { path: { 'project_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_getQuotas').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_getQuotas').toBeLessThan(300)
  })
  it('control-plane agentAccess_updateQuotas', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_updateQuotas').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_updateQuotas').toBeLessThan(300)
  })
  it('control-plane agentAccess_listBrainSpaces', async () => {
    const response = await control_plane.GET('/brain/spaces', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_listBrainSpaces').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_listBrainSpaces').toBeLessThan(300)
  })
  it('control-plane agentAccess_getBrainSpace', async () => {
    const response = await control_plane.GET('/brain/spaces/{space_id}', { params: { path: { 'space_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_getBrainSpace').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_getBrainSpace').toBeLessThan(300)
  })
  it('control-plane agentAccess_updateBrainSpace', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane agentAccess_updateBrainSpace').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane agentAccess_updateBrainSpace').toBeLessThan(300)
  })
  it('control-plane metrics_getKpis', async () => {
    const response = await control_plane.GET('/metrics/kpis', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane metrics_getKpis').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane metrics_getKpis').toBeLessThan(300)
  })
  it('control-plane metrics_getClosedRunsPerWeek', async () => {
    const response = await control_plane.GET('/metrics/closed-runs', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane metrics_getClosedRunsPerWeek').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane metrics_getClosedRunsPerWeek').toBeLessThan(300)
  })
  it('control-plane metrics_getRunTime', async () => {
    const response = await control_plane.GET('/metrics/run-time', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane metrics_getRunTime').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane metrics_getRunTime').toBeLessThan(300)
  })
  it('control-plane metrics_getBySource', async () => {
    const response = await control_plane.GET('/metrics/by-source', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane metrics_getBySource').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane metrics_getBySource').toBeLessThan(300)
  })
  it('control-plane metrics_getChainVsSwarm', async () => {
    const response = await control_plane.GET('/metrics/chain-vs-swarm', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane metrics_getChainVsSwarm').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane metrics_getChainVsSwarm').toBeLessThan(300)
  })
  it('control-plane metrics_getDecisionWaits', async () => {
    const response = await control_plane.GET('/metrics/decisions', { params: { query: { 'period': 'x', 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'control-plane metrics_getDecisionWaits').toBeGreaterThanOrEqual(200)
    expect(response.status, 'control-plane metrics_getDecisionWaits').toBeLessThan(300)
  })
  it('data-plane artifacts_listArtifacts', async () => {
    const response = await data_plane.GET('/artifacts', { params: { query: { 'project': 'x', 'kind': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane artifacts_listArtifacts').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane artifacts_listArtifacts').toBeLessThan(300)
  })
  it('data-plane artifacts_getArtifact', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}', { params: { path: { 'artifact_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane artifacts_getArtifact').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane artifacts_getArtifact').toBeLessThan(300)
  })
  it('data-plane artifacts_getArtifactContent', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}/content', { params: { path: { 'artifact_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane artifacts_getArtifactContent').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane artifacts_getArtifactContent').toBeLessThan(300)
  })
  it('data-plane memory_listRecall', async () => {
    const response = await data_plane.GET('/recall', { params: { query: { 'project': 'x', 'run': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane memory_listRecall').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane memory_listRecall').toBeLessThan(300)
  })
  it('data-plane board_listProjects', async () => {
    const response = await data_plane.GET('/board/projects').then((r) => r.response)
    expect(response.status, 'data-plane board_listProjects').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_listProjects').toBeLessThan(300)
  })
  it('data-plane board_listTasks', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/tasks', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane board_listTasks').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_listTasks').toBeLessThan(300)
  })
  it('data-plane board_getTask', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/tasks/{task_id}', { params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane board_getTask').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_getTask').toBeLessThan(300)
  })
  it('data-plane board_updateTaskAsPerson', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane board_updateTaskAsPerson').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_updateTaskAsPerson').toBeLessThan(300)
  })
  it('data-plane board_listEvents', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/events', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane board_listEvents').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_listEvents').toBeLessThan(300)
  })
  it('data-plane board_getStats', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/stats', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane board_getStats').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_getStats').toBeLessThan(300)
  })
  it('data-plane board_claimTaskAsPerson', async () => {
    const response = await data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane board_claimTaskAsPerson').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane board_claimTaskAsPerson').toBeLessThan(300)
  })
  it('data-plane swarm_listActivity', async () => {
    const response = await data_plane.GET('/runs/{run_id}/activity', { params: { path: { 'run_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane swarm_listActivity').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane swarm_listActivity').toBeLessThan(300)
  })
  it('data-plane sessions_streamEvents', async () => {
    const response = await data_plane.GET('/runs/{run_id}/sessions/{session_id}/events', { params: { path: { 'run_id': 'x', 'session_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane sessions_streamEvents').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane sessions_streamEvents').toBeLessThan(300)
  })
  it('data-plane brain_listDocuments', async () => {
    const response = await data_plane.GET('/brain/spaces/{space_id}/documents', { params: { path: { 'space_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_listDocuments').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_listDocuments').toBeLessThan(300)
  })
  it('data-plane brain_getDocument', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}', { params: { path: { 'doc_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_getDocument').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_getDocument').toBeLessThan(300)
  })
  it('data-plane brain_updateDocument', async () => {
    const response = await data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_updateDocument').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_updateDocument').toBeLessThan(300)
  })
  it('data-plane brain_listVersions', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}/versions', { params: { path: { 'doc_id': 'x' }, query: { 'author': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_listVersions').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_listVersions').toBeLessThan(300)
  })
  it('data-plane brain_revertVersion', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_revertVersion').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_revertVersion').toBeLessThan(300)
  })
  it('data-plane brain_revertSession', async () => {
    const response = await data_plane.POST('/brain/sessions/{session_id}/revert', { params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_revertSession').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_revertSession').toBeLessThan(300)
  })
  it('data-plane brain_requestRevert', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert-request', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_requestRevert').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_requestRevert').toBeLessThan(300)
  })
  it('data-plane brain_listRecentEdits', async () => {
    const response = await data_plane.GET('/brain/edits', { params: { query: { 'project': 'x', 'author': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_listRecentEdits').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_listRecentEdits').toBeLessThan(300)
  })
  it('data-plane brain_listQuarantine', async () => {
    const response = await data_plane.GET('/brain/quarantine', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_listQuarantine').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_listQuarantine').toBeLessThan(300)
  })
  it('data-plane brain_decideQuarantine', async () => {
    const response = await data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane brain_decideQuarantine').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane brain_decideQuarantine').toBeLessThan(300)
  })
  it('data-plane lab_listExperiments', async () => {
    const response = await data_plane.GET('/lab/experiments').then((r) => r.response)
    expect(response.status, 'data-plane lab_listExperiments').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_listExperiments').toBeLessThan(300)
  })
  it('data-plane lab_getExperiment', async () => {
    const response = await data_plane.GET('/lab/experiments/{experiment_id}', { params: { path: { 'experiment_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane lab_getExperiment').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_getExperiment').toBeLessThan(300)
  })
  it('data-plane lab_listIslands', async () => {
    const response = await data_plane.GET('/lab/islands').then((r) => r.response)
    expect(response.status, 'data-plane lab_listIslands').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_listIslands').toBeLessThan(300)
  })
  it('data-plane lab_listCaseSets', async () => {
    const response = await data_plane.GET('/lab/case-sets').then((r) => r.response)
    expect(response.status, 'data-plane lab_listCaseSets').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_listCaseSets').toBeLessThan(300)
  })
  it('data-plane lab_getRules', async () => {
    const response = await data_plane.GET('/lab/rules').then((r) => r.response)
    expect(response.status, 'data-plane lab_getRules').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_getRules').toBeLessThan(300)
  })
  it('data-plane lab_getHealth', async () => {
    const response = await data_plane.GET('/lab/health').then((r) => r.response)
    expect(response.status, 'data-plane lab_getHealth').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_getHealth').toBeLessThan(300)
  })
  it('data-plane lab_listFinalists', async () => {
    const response = await data_plane.GET('/lab/finalists').then((r) => r.response)
    expect(response.status, 'data-plane lab_listFinalists').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane lab_listFinalists').toBeLessThan(300)
  })
  it('data-plane quotas_getUsage', async () => {
    const response = await data_plane.GET('/quotas/usage', { params: { query: { 'project': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane quotas_getUsage').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane quotas_getUsage').toBeLessThan(300)
  })
  it('data-plane secrets_setSecret', async () => {
    const response = await data_plane.PUT('/secrets/{name}', { body: {} as never, params: { path: { 'name': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane secrets_setSecret').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane secrets_setSecret').toBeLessThan(300)
  })
  it('data-plane codec_decodePayloads', async () => {
    const response = await data_plane.POST('/codec/decode', { body: {} as never }).then((r) => r.response)
    expect(response.status, 'data-plane codec_decodePayloads').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane codec_decodePayloads').toBeLessThan(300)
  })
  it('data-plane codec_encodePayloads', async () => {
    const response = await data_plane.POST('/codec/encode', { body: {} as never }).then((r) => r.response)
    expect(response.status, 'data-plane codec_encodePayloads').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane codec_encodePayloads').toBeLessThan(300)
  })
  it('data-plane hooks_receiveWebhook', async () => {
    const response = await data_plane.POST('/hooks/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' } } as never }).then((r) => r.response)
    expect(response.status, 'data-plane hooks_receiveWebhook').toBeGreaterThanOrEqual(200)
    expect(response.status, 'data-plane hooks_receiveWebhook').toBeLessThan(300)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/me', { headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects signed-out-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/me', { headers: { 'x-kroker-example': 'signed-out-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/me/preferences', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects 412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/me/preferences', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': '412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/me/preferences', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/me/pats', { headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects 409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects 422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects decision-scope-201 with x-kroker-example', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'decision-scope-201' } }).then((r) => r.response)
    expect(response.status).toBe(201)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/me/pats', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/me/pats/{pat_id}', { params: { path: { 'pat_id': 'x' } } as never, headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects 404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/me/pats/{pat_id}', { params: { path: { 'pat_id': 'x' } } as never, headers: { 'x-kroker-example': '404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/me/pats/{pat_id}', { params: { path: { 'pat_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/me/pats/{pat_id}', { params: { path: { 'pat_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects bad-return-to-400 with x-kroker-example', async () => {
    const response = await control_plane.GET('/auth/login', { headers: { 'x-kroker-example': 'bad-return-to-400' } }).then((r) => r.response)
    expect(response.status).toBe(400)
  })
  it('selects 400 with x-kroker-example', async () => {
    const response = await control_plane.GET('/auth/callback', { params: { query: { 'code': 'x', 'state': 'x' } } as never, headers: { 'x-kroker-example': '400' } }).then((r) => r.response)
    expect(response.status).toBe(400)
  })
  it('selects provider-refused-403 with x-kroker-example', async () => {
    const response = await control_plane.GET('/auth/callback', { params: { query: { 'code': 'x', 'state': 'x' } } as never, headers: { 'x-kroker-example': 'provider-refused-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/auth/logout', { headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/auth/logout', { headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects 403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects 409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects 422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': '422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/bootstrap/owner', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects 401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/gateway-tokens', { headers: { 'x-kroker-example': '401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/gateway-tokens', { headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/gateway-tokens', { headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/company', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/company', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/company', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/company', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/company', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/people', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects missing-name-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'missing-name-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects gate-deadline-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'gate-deadline-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/members', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/members', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects already-member-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'already-member-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-role-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/projects/{project_id}/members', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-role-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects last-owner-409 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never, headers: { 'x-kroker-example': 'last-owner-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/projects/{project_id}/members/{member_id}', { params: { path: { 'project_id': 'x', 'member_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects owner-rule-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'owner-rule-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/projects/{project_id}/members/{member_id}', { body: {} as never, params: { path: { 'project_id': 'x', 'member_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/deciders', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/deciders', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects viewer-mapping-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/deciders', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'viewer-mapping-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects flags-on with x-kroker-example', async () => {
    const response = await control_plane.GET('/capabilities', { headers: { 'x-kroker-example': 'flags-on' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/capabilities', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/license', { body: {} as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/license', { body: {} as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/license', { body: {} as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unverified-file-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/license', { body: {} as never, headers: { 'x-kroker-example': 'unverified-file-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects stale-heartbeat with x-kroker-example', async () => {
    const response = await control_plane.GET('/health/planes', { headers: { 'x-kroker-example': 'stale-heartbeat' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/health/planes', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects read-only with x-kroker-example', async () => {
    const response = await control_plane.GET('/audit', { headers: { 'x-kroker-example': 'read-only' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.GET('/audit', { headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects tech-lead-foreign-project-403 with x-kroker-example', async () => {
    const response = await control_plane.GET('/audit', { headers: { 'x-kroker-example': 'tech-lead-foreign-project-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/audit', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects bad-tab-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never, headers: { 'x-kroker-example': 'bad-tab-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects my-projects with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never, headers: { 'x-kroker-example': 'my-projects' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects project-not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never, headers: { 'x-kroker-example': 'project-not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects remapped with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never, headers: { 'x-kroker-example': 'remapped' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions', { params: { query: { 'tab': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects brain-revert_protected with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'brain-revert_protected' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects budget with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'budget' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects clarify with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'clarify' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects design-review with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'design-review' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects factory-measured with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'factory-measured' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects gate-architecture with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'gate-architecture' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects gate-deploy with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'gate-deploy' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects lab-finalists with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'lab-finalists' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects merge-decided with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'merge-decided' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects needs-permission with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'needs-permission' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects risky-action-denied with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'risky-action-denied' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects swarm-checks_undecided with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'swarm-checks_undecided' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects tests-still-failing with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'tests-still-failing' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects triage-hold with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'triage-hold' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects decision-stale-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'decision-stale-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects late with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'late' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects late-slack with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'late-slack' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects text-required-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'text-required-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects viewer-not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/decisions/{decision_id}/answer', { body: {} as never, params: { path: { 'decision_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'viewer-not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects bad-cursor-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals', { headers: { 'x-kroker-example': 'bad-cursor-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects project-not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals', { headers: { 'x-kroker-example': 'project-not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects second-page with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals', { headers: { 'x-kroker-example': 'second-page' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects applied with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'applied' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects dismissed with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'dismissed' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects measured with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'measured' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects measuring with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'measuring' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/proposals/{proposal_id}', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects proposal-closed-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'proposal-closed-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/measure', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects proposal-closed-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'proposal-closed-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects proposal-not-measured-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'proposal-not-measured-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/apply', { params: { path: { 'proposal_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects proposal-closed-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'proposal-closed-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/proposals/{proposal_id}/dismiss', { params: { path: { 'proposal_id': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects bad-filter-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'bad-filter-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects billing-linear-chain-ok with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'billing-linear-chain-ok' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects needs-you-swarm-ok with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'needs-you-swarm-ok' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects project-not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'project-not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects table-ok with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'table-ok' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects chat-ok with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'chat-ok' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects empty-goal-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'empty-goal-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects project-not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'project-not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects roster-family-uncovered-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'roster-family-uncovered-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects swarm-ok with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'swarm-ok' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/counters', { headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects malformed-project-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/counters', { headers: { 'x-kroker-example': 'malformed-project-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects project-not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/counters', { headers: { 'x-kroker-example': 'project-not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/counters', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects swarm-200 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'swarm-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects malformed-id-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'malformed-id-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects no-graph-200 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'no-graph-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/graph', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects bad-cursor-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/decisions', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'bad-cursor-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/decisions', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/decisions', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unknown-id-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/runs/{run_id}/decisions', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unknown-id-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects queued-200 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'queued-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects run-not-active-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'run-not-active-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/steer', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects run-not-active-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'run-not-active-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/cancel', { params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects task-locked-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'task-locked-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/pull', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects lock-not-held-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'lock-not-held-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/push', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects lock-not-held-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'lock-not-held-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/runs/{run_id}/tasks/{task_id}/release', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads', { params: { query: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads', { params: { query: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads', { params: { query: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}', { params: { path: { 'thread_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}', { params: { path: { 'thread_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}', { params: { path: { 'thread_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/chat/threads/{thread_id}', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}/messages', { params: { path: { 'thread_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}/messages', { params: { path: { 'thread_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/chat/threads/{thread_id}/messages', { params: { path: { 'thread_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/messages', { body: {} as never, params: { path: { 'thread_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects already-confirmed-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'already-confirmed-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/confirm', { params: { path: { 'thread_id': 'x', 'card_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects already-confirmed-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'already-confirmed-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects automation-context-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'automation-context-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/chat/threads/{thread_id}/cards/{card_id}/cancel', { params: { path: { 'thread_id': 'x', 'card_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/chat/threads/{thread_id}/participants/{user_id}', { params: { path: { 'thread_id': 'x', 'user_id': 'x' } } as never, headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects resumed with x-kroker-example', async () => {
    const response = await control_plane.GET('/events', { headers: { 'x-kroker-example': 'resumed' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/events', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/events', { headers: { 'x-kroker-example': 'validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects name-against-rule-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'name-against-rule-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects three-changes with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'three-changes' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/pipelines/{pipeline_id}/draft', { params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects removed-step-needed-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'removed-step-needed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/pipelines/{pipeline_id}/draft', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/draft/measure', { params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/draft/measure', { params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/draft/measure', { params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/draft/measure', { params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/measurements/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/measurements/{run_id}', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects neither-member-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'neither-member-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/pipelines/{pipeline_id}/publish', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/versions', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/versions', { params: { path: { 'pipeline_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/versions/{version_id}', { params: { path: { 'pipeline_id': 'x', 'version_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/pipelines/{pipeline_id}/versions/{version_id}', { params: { path: { 'pipeline_id': 'x', 'version_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects version-not-of-definition-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/pipelines/{pipeline_id}/live', { body: {} as never, params: { path: { 'pipeline_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'version-not-of-definition-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/graphs/catalog', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/graphs/shipped', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs/parse', { body: {} as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs/serialize', { body: {} as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs/validate', { body: {} as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects fails-validation-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'fails-validation-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/graphs', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/graphs/{sha}', { params: { path: { 'sha': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/graphs/{sha}', { params: { path: { 'sha': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/compare', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/interfaces', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects against-rule-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'against-rule-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks/{run_id}/score', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks/{run_id}/score', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks/{run_id}/score', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/benchmarks/{run_id}/score', { body: {} as never, params: { path: { 'run_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects name-against-its-rule-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'name-against-its-rule-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects access-rules-200 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/config', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'access-rules-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/config', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects project-override-200 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/config', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'project-override-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/config', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agents/{agent_id}/draft', { params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects model-family-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'model-family-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/agents/{agent_id}/draft', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/draft/measure', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/draft/measure', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/draft/measure', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/draft/measure', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/versions', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agents/{agent_id}/versions', { params: { path: { 'agent_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects version-not-of-definition-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/agents/{agent_id}/live', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'version-not-of-definition-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects neither-member-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'neither-member-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/publish', { body: {} as never, params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/dry-run', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/dry-run', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/dry-run', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agents/{agent_id}/dry-run', { params: { path: { 'agent_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/harnesses', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/harnesses/{harness_id}/install', { params: { path: { 'harness_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects agent-mode-200 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'agent-mode-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/builder/sessions/{session_id}/messages', { body: {} as never, params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/builder/sessions/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/builder/sessions/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/lab/rules/draft', { headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.GET('/lab/rules/draft', { headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/lab/rules/draft', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/lab/rules/draft', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/rules/publish', { params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/lab/experiments/{experiment_id}/draft', { params: { path: { 'experiment_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/automations', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/automation-templates', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/automations/{automation_id}', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/automations/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/automations/{automation_id}/enabled', { body: {} as never, params: { path: { 'automation_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects missing-binding-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'missing-binding-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/go-live', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects engine-unavailable-503 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'engine-unavailable-503' } }).then((r) => r.response)
    expect(response.status).toBe(503)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/automations/{automation_id}/runs', { params: { path: { 'automation_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/connections', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/connections/{connection_id}', { params: { path: { 'connection_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PATCH('/connections/{connection_id}', { body: {} as never, params: { path: { 'connection_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/bindings', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/bindings', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/bindings', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/agent-access', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/agent-access', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/agent-access', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/models', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/models/providers', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/models/routing', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/models/routing', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects model-family-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'model-family-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/models/routing', { body: {} as never, params: { query: { 'project': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/budgets', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/budgets', { body: {} as never, params: { header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agent-connections', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects cursor-201 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'cursor-201' } }).then((r) => r.response)
    expect(response.status).toBe(201)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.POST('/agent-connections', { body: {} as never, params: { header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.DELETE('/agent-connections/{session_id}', { params: { path: { 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/quotas', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/projects/{project_id}/quotas', { params: { path: { 'project_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/projects/{project_id}/quotas', { body: {} as never, params: { path: { 'project_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/brain/spaces', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/brain/spaces', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/brain/spaces/{space_id}', { params: { path: { 'space_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/brain/spaces/{space_id}', { params: { path: { 'space_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects csrf-rejected-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'csrf-rejected-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects not-in-mapped-role-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-in-mapped-role-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects scope-missing-403 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'scope-missing-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.PUT('/brain/spaces/{space_id}', { body: {} as never, params: { path: { 'space_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects median-wait-200 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/kpis', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'median-wait-200' } }).then((r) => r.response)
    expect(response.status).toBe(200)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/kpis', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/kpis', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/kpis', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/closed-runs', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/closed-runs', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/run-time', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/run-time', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/run-time', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/by-source', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/by-source', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/by-source', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/chain-vs-swarm', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/chain-vs-swarm', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/chain-vs-swarm', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/decisions', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/decisions', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await control_plane.GET('/metrics/decisions', { params: { query: { 'period': 'x', 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts', { params: { query: { 'project': 'x', 'kind': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts', { params: { query: { 'project': 'x', 'kind': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts', { params: { query: { 'project': 'x', 'kind': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects internal-error-500 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}', { params: { path: { 'artifact_id': 'x' } } as never, headers: { 'x-kroker-example': 'internal-error-500' } }).then((r) => r.response)
    expect(response.status).toBe(500)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}', { params: { path: { 'artifact_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}', { params: { path: { 'artifact_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects internal-error-500 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}/content', { params: { path: { 'artifact_id': 'x' } } as never, headers: { 'x-kroker-example': 'internal-error-500' } }).then((r) => r.response)
    expect(response.status).toBe(500)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}/content', { params: { path: { 'artifact_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/artifacts/{artifact_id}/content', { params: { path: { 'artifact_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/recall', { params: { query: { 'project': 'x', 'run': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/recall', { params: { query: { 'project': 'x', 'run': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/recall', { params: { query: { 'project': 'x', 'run': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/board/projects', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/tasks', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/tasks', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/tasks/{task_id}', { params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/tasks/{task_id}', { params: { path: { 'run_id': 'x', 'task_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects verdict-refused-422 with x-kroker-example', async () => {
    const response = await data_plane.PATCH('/runs/{run_id}/board/tasks/{task_id}', { body: {} as never, params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'verdict-refused-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/events', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/events', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/stats', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/board/stats', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects task-locked-409 with x-kroker-example', async () => {
    const response = await data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'task-locked-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/runs/{run_id}/board/tasks/{task_id}/claim', { params: { path: { 'run_id': 'x', 'task_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/activity', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/activity', { params: { path: { 'run_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/sessions/{session_id}/events', { params: { path: { 'run_id': 'x', 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/runs/{run_id}/sessions/{session_id}/events', { params: { path: { 'run_id': 'x', 'session_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/spaces/{space_id}/documents', { params: { path: { 'space_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/spaces/{space_id}/documents', { params: { path: { 'space_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}', { params: { path: { 'doc_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}', { params: { path: { 'doc_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects stale-if-match-412 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'stale-if-match-412' } }).then((r) => r.response)
    expect(response.status).toBe(412)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/brain/documents/{doc_id}', { body: {} as never, params: { path: { 'doc_id': 'x' }, header: { 'If-Match': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}/versions', { params: { path: { 'doc_id': 'x' }, query: { 'author': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}/versions', { params: { path: { 'doc_id': 'x' }, query: { 'author': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/documents/{doc_id}/versions', { params: { path: { 'doc_id': 'x' }, query: { 'author': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/sessions/{session_id}/revert', { params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/sessions/{session_id}/revert', { params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/sessions/{session_id}/revert', { params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/sessions/{session_id}/revert', { params: { path: { 'session_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert-request', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert-request', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert-request', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/versions/{version_id}/revert-request', { params: { path: { 'version_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/edits', { params: { query: { 'project': 'x', 'author': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/edits', { params: { query: { 'project': 'x', 'author': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/edits', { params: { query: { 'project': 'x', 'author': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/quarantine', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/quarantine', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/brain/quarantine', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects idempotency-mismatch-409 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'idempotency-mismatch-409' } }).then((r) => r.response)
    expect(response.status).toBe(409)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.POST('/brain/quarantine/{item_id}', { body: {} as never, params: { path: { 'item_id': 'x' }, header: { 'Idempotency-Key': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/experiments', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/experiments', { headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/experiments/{experiment_id}', { params: { path: { 'experiment_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/experiments/{experiment_id}', { params: { path: { 'experiment_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/islands', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/case-sets', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/rules', { headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/rules', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/health', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/lab/finalists', { headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.GET('/quotas/usage', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.GET('/quotas/usage', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.GET('/quotas/usage', { params: { query: { 'project': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects forbidden-403 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/secrets/{name}', { body: {} as never, params: { path: { 'name': 'x' } } as never, headers: { 'x-kroker-example': 'forbidden-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects not-a-person-403 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/secrets/{name}', { body: {} as never, params: { path: { 'name': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-person-403' } }).then((r) => r.response)
    expect(response.status).toBe(403)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/secrets/{name}', { body: {} as never, params: { path: { 'name': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.PUT('/secrets/{name}', { body: {} as never, params: { path: { 'name': 'x' } } as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/codec/decode', { body: {} as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.POST('/codec/decode', { body: {} as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/codec/encode', { body: {} as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('selects validation-failed-422 with x-kroker-example', async () => {
    const response = await data_plane.POST('/codec/encode', { body: {} as never, headers: { 'x-kroker-example': 'validation-failed-422' } }).then((r) => r.response)
    expect(response.status).toBe(422)
  })
  it('selects not-found-404 with x-kroker-example', async () => {
    const response = await data_plane.POST('/hooks/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-found-404' } }).then((r) => r.response)
    expect(response.status).toBe(404)
  })
  it('selects unauthenticated-401 with x-kroker-example', async () => {
    const response = await data_plane.POST('/hooks/{automation_id}', { body: {} as never, params: { path: { 'automation_id': 'x' } } as never, headers: { 'x-kroker-example': 'unauthenticated-401' } }).then((r) => r.response)
    expect(response.status).toBe(401)
  })
  it('answers an unknown case with 501 and the case list', async () => {
    const { error, response } = await control_plane.GET('/decisions/{decision_id}', { params: { path: { 'decision_id': 'x' } } as never, headers: { 'x-kroker-example': 'not-a-case' } })
    expect(response.status).toBe(501)
    expect(error).toEqual({ case: 'not-a-case', cases: ["brain-revert_protected", "budget", "clarify", "design-review", "engine-unavailable-503", "factory-measured", "gate-architecture", "gate-deploy", "lab-finalists", "malformed-id-422", "merge-decided", "needs-permission", "ok", "risky-action-denied", "swarm-checks_undecided", "tests-still-failing", "triage-hold", "unauthenticated-401", "unknown-id-404"] })
  })
})
