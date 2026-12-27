import { readFileSync } from 'node:fs'
import { expect, test } from '@playwright/test'
import {
  PERSONAS,
  ROLE_IDS,
  identityCaseOf,
  type PersonaKey,
  type Role,
} from '../../support/personas'

/**
 * The seven personas, against the spec's table (tests/qa_track/AGENTS.md and
 * tasks-qa.md Q301) and the contract's role ids (api/permissions.yaml). A typed
 * Record keeps this table in step: a persona added or renamed in personas.ts
 * stops compiling here until the table is updated.
 */

type Expected = { name: string; role: Role | null; memberships: readonly string[] }

const SPEC: Record<PersonaKey, Expected> = {
  olga: { name: 'Olga', role: 'Owner', memberships: ['Billing'] },
  tess: { name: 'Tess', role: 'Tech lead', memberships: ['Billing'] },
  pat: { name: 'Pat', role: 'Product owner', memberships: ['Billing'] },
  dana: { name: 'Dana', role: 'Developer', memberships: ['Billing'] },
  vic: { name: 'Vic', role: 'Viewer', memberships: ['Billing'] },
  // The spec gives Ann no role. 'Tech lead' is her Billing role in the getMe example.
  ann: { name: 'Ann', role: 'Tech lead', memberships: ['Billing'] },
  ben: { name: 'Ben', role: null, memberships: ['Search'] },
}

const REPO = new URL('../../../../', import.meta.url)
const IDENTITY_OK = new URL('api/examples/control-plane/identity/identity_getMe.ok.yaml', REPO)
const PERMISSIONS = new URL('api/permissions.yaml', REPO)

/** The `name:` of each project in Ann's getMe example, in document order. */
function exampleProjects(text: string): string[] {
  return [...text.matchAll(/^\s+name: (\S+)$/gm)].map((match) => match[1] ?? '')
}

test('the spec names exactly seven personas, each with its role and projects', () => {
  expect(Object.keys(PERSONAS).sort()).toEqual(Object.keys(SPEC).sort())
  expect(Object.keys(PERSONAS)).toHaveLength(7)
  for (const key of Object.keys(SPEC) as PersonaKey[]) {
    expect(PERSONAS[key], key).toMatchObject(SPEC[key])
  }
})

test('every persona role is one of the contract role ids', () => {
  // The roles block: from the top-level `roles:` key to the next top-level key.
  const block = /^roles:\n((?:[ \t]+.*\n|\n)*)/m.exec(readFileSync(PERMISSIONS, 'utf8'))?.[1] ?? ''
  const ids = [...block.matchAll(/^\s+- id: (\w+)$/gm)].map((match) => match[1])
  expect(ids.length, 'the roles block of api/permissions.yaml').toBeGreaterThan(0)
  expect(ids).toEqual(Object.values(ROLE_IDS))
  for (const key of Object.keys(PERSONAS) as PersonaKey[]) {
    const role = PERSONAS[key].role
    if (role !== null) expect(ids, key).toContain(ROLE_IDS[role])
  }
})

test('Ann signs in with the getMe ok example, and her Billing role there is tech_lead', () => {
  const text = readFileSync(IDENTITY_OK, 'utf8')
  const billingRole = /name: Billing[\s\S]*?role: (\w+)/.exec(text)?.[1]
  expect(billingRole).toBe(ROLE_IDS['Tech lead'])
  expect(identityCaseOf('ann')).toBe('ok')
})

// CR-QA-02 (draft, owner-gated): identity_getMe.ok.yaml gives Ann a Search membership
// (developer); AS-ID-02 says Billing only. The persona follows the spec; the two tests below
// skip themselves (test.fixme inside the callback — a top-level fixme would skip the whole
// file) and run for real the day the example or the spec changes.
const annProjects = exampleProjects(readFileSync(IDENTITY_OK, 'utf8'))

test('Ann is in Billing only (AS-ID-02), though the getMe example lists Search (contract defect)', () => {
  test.fixme(
    JSON.stringify(annProjects) !== JSON.stringify(['Billing']),
    'CR-QA-02 gap 2: the getMe ok example contradicts AS-ID-02 (Billing only)',
  )
  expect(annProjects).toEqual(['Billing'])
})

const unsignable = (Object.keys(PERSONAS) as PersonaKey[]).filter(
  (key) => PERSONAS[key].identityCase === null,
)

test('every persona can be signed in on MSW (spec defect: only Ann has an example)', () => {
  // tasks-qa.md says a persona on MSW is its identity_getMe case. The index has one such
  // case (Ann's ok); the other six have none until CR-QA-02 lands.
  test.fixme(
    unsignable.length > 0,
    'CR-QA-02 gap 1: only Ann has an identity_getMe example; the other six personas cannot sign in on MSW',
  )
  expect(unsignable).toEqual([])
})

test('a persona with no identity example is refused, never signed in as Ann', () => {
  expect(() => identityCaseOf('olga')).toThrow(/would sign them in as Ann/)
})
