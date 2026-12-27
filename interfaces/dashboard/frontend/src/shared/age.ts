// An age the way the v14 lists write it: now, 9m, 2h, 3d (P:2033 and the
// prototype's inbox rows). A date that does not parse shows nothing, so a
// decision without a readable opening time never renders NaN (FR-X-018).

const MINUTE = 60
const HOUR = 60 * MINUTE
const DAY = 24 * HOUR

export function ageSince(iso: string, now: number = Date.now()): string {
  const at = Date.parse(iso)
  if (Number.isNaN(at)) return ''
  const seconds = Math.max(0, Math.floor((now - at) / 1000))
  if (seconds < MINUTE) return 'now'
  if (seconds < HOUR) return `${Math.floor(seconds / MINUTE)}m`
  if (seconds < DAY) return `${Math.floor(seconds / HOUR)}h`
  return `${Math.floor(seconds / DAY)}d`
}
