/**
 * The spec's personas, as data. A persona on MSW is the `identity_getMe` case
 * of the scenario that signs them in (rules in tests/qa_track/AGENTS.md).
 * Nothing here is a flow: specs read these records and drive the SPA themselves.
 */

export type Role = 'Owner' | 'Tech lead' | 'Product owner' | 'Developer' | 'Designer' | 'QA' | 'Viewer'

export type ProjectName = 'Billing' | 'Search'

export interface Persona {
  /** The first name the spec uses in its Given/When/Then lines. */
  readonly name: string
  /** The name the console shows for this person, from the identity read. Null when no example carries it. */
  readonly displayName: string | null
  /** Role in Billing or Search; null when the spec does not state one. */
  readonly role: Role | null
  /** Projects the persona is a member of. */
  readonly memberships: readonly ProjectName[]
  /**
   * The `identity_getMe` case that answers this persona's sign-in. Null when no
   * example names this person. MSW's handler then serves its `ok` body, which is
   * Ann's, to any call with no steering header. Never sign a null persona in
   * without going through `identityCaseOf`, which throws for it.
   */
  readonly identityCase: string | null
  /** A conflict or gap between the spec and the contract examples, for the reader of this file. */
  readonly note?: string
}

export const PERSONAS = {
  olga: {
    name: 'Olga',
    displayName: null,
    role: 'Owner',
    memberships: ['Billing'],
    identityCase: null,
  },
  tess: {
    name: 'Tess',
    displayName: null,
    role: 'Tech lead',
    memberships: ['Billing'],
    identityCase: null,
  },
  pat: {
    name: 'Pat',
    displayName: null,
    role: 'Product owner',
    memberships: ['Billing'],
    identityCase: null,
  },
  dana: {
    name: 'Dana',
    displayName: null,
    role: 'Developer',
    memberships: ['Billing'],
    identityCase: null,
  },
  vic: {
    name: 'Vic',
    displayName: null,
    role: 'Viewer',
    memberships: ['Billing'],
    identityCase: null,
  },
  ann: {
    name: 'Ann',
    displayName: 'Ann Martin',
    role: 'Tech lead',
    memberships: ['Billing'],
    identityCase: 'ok',
    note: 'The spec says Billing only; the identity_getMe ok example also lists Search (developer).',
  },
  ben: {
    name: 'Ben',
    displayName: null,
    role: null,
    memberships: ['Search'],
    identityCase: null,
  },
} as const satisfies Record<string, Persona>

export type PersonaKey = keyof typeof PERSONAS

/** The contract's role id for each display role (api/permissions.yaml `roles`). */
export const ROLE_IDS: Readonly<Record<Role, string>> = {
  Owner: 'owner',
  'Tech lead': 'tech_lead',
  'Product owner': 'product_owner',
  Developer: 'developer',
  Designer: 'designer',
  QA: 'qa',
  Viewer: 'viewer',
}

/**
 * The `identity_getMe` case that signs this persona in. Throws for a persona no
 * example covers: serving the default body would sign them in as Ann. The fix
 * is a contract example for them, not a fallback here.
 */
export function identityCaseOf(key: PersonaKey): string {
  const { name, identityCase } = PERSONAS[key]
  if (identityCase === null) {
    throw new Error(
      `${name} has no identity_getMe example, so MSW would sign them in as Ann. ` +
        'Add a contract example for them before steering as them.',
    )
  }
  return identityCase
}
