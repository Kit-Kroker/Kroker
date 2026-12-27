// A time as the console writes it: today, yesterday, else the date.
const two = (n: number) => String(n).padStart(2, '0')

export function whenText(iso: string, now: Date): string {
  const at = new Date(iso)
  if (Number.isNaN(at.getTime())) return 'not recorded'
  const clock = `${two(at.getHours())}:${two(at.getMinutes())}`
  if (at.toDateString() === now.toDateString()) return `today ${clock}`
  const yesterday = new Date(now.getFullYear(), now.getMonth(), now.getDate() - 1)
  if (at.toDateString() === yesterday.toDateString()) return `yesterday ${clock}`
  return `${at.toLocaleString('en-US', { month: 'short' })} ${at.getDate()} · ${clock}`
}
