import type { Body, Scenario } from './index'

// T1909: the You pages' state (v14 §§13.3, 16.4; FR-ID-033, FR-ID-040..043;
// FR-X-014, FR-X-018). The person's two projects and two live tokens — one
// used with the decision flag, one never used.

type Pats = Body<'/me/pats'>

const pats: Pats = {
  items: [
    {
      id: 'pat_cli_01',
      name: 'CI Laptop',
      project_scope: ['prj_billing_01', 'prj_search_01'],
      decision_scope: true,
      expires_at: '2099-04-01T00:00:00Z',
      created_at: '2026-01-01T00:00:00Z',
      revoked_at: null,
      last_used_at: '2026-02-15T08:30:00Z',
    },
    {
      id: 'pat_old_02',
      name: 'Scratch',
      project_scope: ['prj_billing_01'],
      decision_scope: false,
      expires_at: '2099-04-01T00:00:00Z',
      created_at: '2026-01-02T00:00:00Z',
      revoked_at: null,
      last_used_at: null,
    },
  ],
  next_cursor: null,
}

/** T1909 You state: the community edition, the directory, the tokens. */
export const settingsYou: Record<'ok', Scenario> = {
  ok: {
    'GET /me/pats': { status: 200, body: pats },
    'GET /capabilities': {
      status: 200,
      body: {
        edition: 'community',
        features: {},
        limits: { seats: null, projects: null },
        licence: null,
      },
    },
  },
}
