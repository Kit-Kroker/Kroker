// How long a run has taken, the way the lists write it: 42s, 5m, 1h 30m.
// One copy for every surface that shows an elapsed time.

export function elapsedLabel(seconds: number): string {
  if (seconds < 60) return `${Math.round(seconds)}s`
  const mins = Math.floor(seconds / 60)
  if (mins < 60) return `${mins}m`
  const hours = Math.floor(mins / 60)
  return `${hours}h ${mins % 60}m`
}
