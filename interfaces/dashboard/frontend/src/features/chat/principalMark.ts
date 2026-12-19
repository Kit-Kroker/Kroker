import type { components } from '../../api/generated/control-plane/schema'

type Principal = components['schemas']['Principal']

export type MarkKind = 'person' | 'kroker' | 'agent'

export function markKind(principal: Principal | null): MarkKind {
  if (!principal || principal.kind === 'kroker') return 'kroker'
  return principal.kind === 'agent_session' ? 'agent' : 'person'
}

export function markName(principal: Principal | null): string {
  if (!principal) return 'Kroker'
  return principal.display_name ?? principal.id
}

/** The letters inside a mark: K, two letters of a session id, or first + last initial. */
export function markText(principal: Principal | null): string {
  const kind = markKind(principal)
  if (kind === 'kroker') return 'K'
  const name = markName(principal)
  if (kind === 'agent')
    return (
      name
        .replace(/[^a-z0-9]/gi, '')
        .slice(0, 2)
        .toUpperCase() || '?'
    )
  const parts = name.trim().split(/\s+/)
  if (!parts[0]) return '?'
  if (parts.length >= 2) return `${parts[0][0]}${parts[parts.length - 1][0]}`.toUpperCase()
  return parts[0].slice(0, 2).toUpperCase()
}

/** HH:MM, local, 24-hour. */
export function clock(iso: string): string {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return ''
  const hh = String(at.getHours()).padStart(2, '0')
  const mm = String(at.getMinutes()).padStart(2, '0')
  return `${hh}:${mm}`
}
