// The mode in words, for the chip and for any surface that writes it as text
// (027 T1702: the Work table draws the mode as a line under the id).

export type RunMode = 'chain' | 'swarm'

/** The mode in words; one the build does not know shows as it came (FR-X-016). */
export function modeLabel(mode: RunMode | string): string {
  if (mode === 'chain') return 'Chain'
  if (mode === 'swarm') return 'Swarm'
  return mode
}
