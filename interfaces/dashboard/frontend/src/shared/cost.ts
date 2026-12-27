// The cost as the screens write it: a run without a price says "unpriced" and
// is never shown as $0.00 (FR-WRK-006). One copy for every surface.

export function costLabel(costUsd: number | null): string {
  return costUsd === null ? 'unpriced' : `$${costUsd.toFixed(2)}`
}
